#!/usr/bin/env python3
"""
DNP monitor for the Topspin PC (bruk800wb): MAS spin rate and pressures from
the Bruker MAS3 controllers, and Lake Shore 336 bearing/drive temperatures,
in one window.

Left side:  one panel per MAS3 controller (both logged all the time), stacked
            in the order of the config file. Each shows the spin rate (largest),
            bearing and drive pressures, bearing sense and frame cooling, the
            spin-rate RMSD over 10 s and 2 min, and a plot: past 24 h (left,
            3/5 of the width) and past 30 min (right, 2/5).
Right side: at the top, the AMC 527 GHz source as the AWG server reports it
            (on/off, mode, frequency, drive; every 1 s) with Stop and a CW tone
            behind its own Control checkbox. Below it, Lake Shore 336 bearing
            (A) and drive (B) temperatures and the heat-exchanger LN2 level
            from the AMI Model 1700, with plots of the past 24 h and 30 min.
            The controls sit in a narrow column at the right edge: setpoint,
            ramp, PID and heater range per output, ALL OFF, and the AMI 1700
            autofill start/stop levels and mode, each instrument behind its
            own Control checkbox (locks after 30 s without edits).
The split between the sides is set at run time (and after a resize) so that
the two MAS plots together are as wide as one Lake Shore plot.

Everything lives under BASE_DIR (default /home/nmrsu/dnp_monitor):
    dnp_monitor.py                 this program
    dnp_monitor.conf               controller IPs and login (read at start-up;
                                   written with defaults if missing)
    mas_logs/<controller>/         MAS CSV files, one folder per controller
    lakeshore336_logs/             Lake Shore CSV files (full and _fast)
    ami1700_logs/                  AMI 1700 LN2 level CSV files
    awg_logs/                      AMC 527 source state, one line per change
    topspin_vt_logs/               TopSpin temperature window, one line per reading
    housekeeping.log               what the log housekeeping compressed/deleted

Housekeeping: log files are gzipped (file.csv -> file.csv.gz) 2 days after
their last write and deleted 365 days after it (COMPRESS_AFTER_DAYS and
DELETE_AFTER_DAYS below). Read a compressed log with zcat, or pandas.read_csv.

MAS3 access is read-only: the spin rate comes from /DeviceStatus.html (no
login) and the pressures from a plain read of the Manual Rotation page with a
login session. When service_user is set for a controller, that login is used
instead, and the main (gas supply) and tank pressures are also read, every
10 s, from the Service > Diagnosis Informations page, which only the Service
user may open. The program only ever submits the login and logout forms; it
never submits any form of those pages.

TopSpin temperature window: read from the record file that TopSpin writes while
recording is on in that window (the newest "Bruker VTU record file" in
/opt/topspin3.6.2/prog/logfiles). Only the file is read; nothing is sent to
TopSpin or the instrument.

AMC 527: the status comes from the AWG server's read-only status port (1235;
awg_dnp_server.m with the status port). The monitor keeps one connection to it
open and asks again only after the previous answer, because the MATLAB server
serves one status client at a time. While the server is running a command it
does not answer; the panel then shows its last report and says the server is
busy. NO CONNECTION is shown only after 5 s without any reading. When the
server reports that the Keysight AWG soft front panel (SFP) is not running
(awg_link "down"), the panel shows NO AWG with the instruction to open it.
Stop and CW are sent to the command port (1234), once each, and read back from
the status. CW is sent at once (Control must be ticked) and is refused while
a DNP run is in progress (dnp_active.json, written by the acquisition scripts)
or while the SFP is down; Stop asks only during a run. A box at the right end
of the panel lists the last 4 commands the server reported (from any sender),
filled from awg_logs when the monitor starts.

One copy per computer logs; starting the monitor again on the same screen
brings the open window to the front instead.

Requires Python >= 3.6 with matplotlib, numpy, and tkinter.

Run:   python3 /home/nmrsu/dnp_monitor/dnp_monitor.py
Stop:  close the window, or Ctrl+C in the terminal.
"""

import argparse
import configparser
import csv
import fcntl
import gzip
import ipaddress
import json
import math
import os
import queue
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import OrderedDict, deque
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from tkinter import messagebox

import numpy as np
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.dates as mdates
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
from matplotlib.gridspec import GridSpec
from dateutil import tz as dateutil_tz   # installed with matplotlib

# Plot x-values are UTC (monotonic through daylight-saving changes); the axis
# labels are converted to local time, with the DST rules applied per tick.
LOCAL_TZ = dateutil_tz.tzlocal()


# ==========================================================================
# Settings
# ==========================================================================

BASE_DIR = "/home/nmrsu/dnp_monitor"
CONFIG_NAME = "dnp_monitor.conf"
MAS_LOG_SUBDIR = "mas_logs"
LS_LOG_SUBDIR = "lakeshore336_logs"
LOCK_NAME = ".dnp_monitor.lock"

LONG_SPAN_S = 24 * 3600        # 24 h plots
SHORT_SPAN_S = 30 * 60         # 30 min plots
MIN_SPAN_S = 5 * 60            # minimum visible span right after starting
LONG_REDRAW_S = 30.0           # the 24 h plots are redrawn this often
SHORT_REDRAW_S = 2.0           # the 30 min plots are redrawn this often
LONG_MAX_POINTS = 3000         # above this, 24 h traces show a min/max envelope
NEW_FILE_EVERY_S = 24 * 3600   # all loggers start a new CSV file this often
TRACE_HIDE_S = 30             # traces unticked under a plot come back by themselves after this
FOLLOW_RESUME_S = 30           # "Follow live" switches itself back on after this
HOLD_DEFAULT_MIN = 60          # "Hold view" (Lake Shore plots) releases itself after this; [LakeShore336] hold_minutes
HOLD_MAX_MIN = 24 * 60
HOLD_BG = "#b26a00"            # banner over the Lake Shore plots while the view is held
COMPRESS_AFTER_DAYS = 2        # log files untouched for this long are gzipped (about 10x smaller)
DELETE_AFTER_DAYS = 365        # log files untouched for this long are deleted
HOUSEKEEPING_FIRST_S = 120     # first housekeeping pass this long after start-up
HOUSEKEEPING_EVERY_S = 6 * 3600
UI_TICK_MS = 250
YLABEL_EDGE_PX = 17            # plot y labels: their axis-side edge this far from the figure's left edge

# --- MAS -------------------------------------------------------------------
MAS_COLORS = ("#5b2a86", "#1b7a3e", "#8a5a00")   # banner/plot colour, in config order
MAS_POLL_INTERVAL_S = 1.0      # spin rate (DeviceStatus.html) is read this often
MAS_PRESSURE_EVERY_S = 2.0     # pressures (Manual Rotation page) are read this often
MAS_SUPPLY_EVERY_S = 10.0      # main/tank pressure (Service > Diagnosis Informations) is read this often
SUPPLY_STALE_AFTER_S = 25.0    # older main/tank readings are shown/logged as missing
MAIN_PRESSURE_MIN_MBAR = 4000  # below this the MAS3 makes a safety stop (Bruker MAS III manual, 6.7)
MAS_REQUEST_TIMEOUT_S = 2.0
MAS_RELOGIN_AFTER_S = 30.0     # minimum time between login attempts
MAS_ERROR_LOG_EVERY_S = 60.0   # an unreachable controller writes one error row per minute
PRESSURE_STALE_AFTER_S = 6.0   # older pressure readings are shown/logged as missing
RMSD_WINDOWS_S = (10, 120)
RMSD_MIN_POINTS = 3
MAS_STALE_AFTER_S = 5.0        # no valid spin reading for this long -> "NO DATA"
MAS_GAP_S = 10.0               # saved readings further apart are not joined
MAS_CSV_COLUMNS = [
    "time_local", "unix_time", "controller", "ip",
    "spin_rate_hz", "signal_level_pct", "signal_note", "gain", "status",
    "bearing_mbar", "bearing_sense_mbar", "drive_mbar",
    "frame_cooling", "frame_cooling_set_mbar", "rotation_state",
    "main_mbar", "tank_mbar",
]

# --- Lake Shore 336 (unchanged from lakeshore336_logger.py) -------------------
LS_HOST = "lakeshore336.example.com"
LS_PORT = 7777
CONTROL_IDLE_SECONDS = 30
DEFAULT_INTERVAL_SECONDS = 3     # Lake Shore fast interval at start-up
MIN_INTERVAL_SECONDS = 2
FULL_REFRESH_SECONDS = 5
QUERY_GAP_SECONDS = 0.05  # Model 336 minimum quiet time after each response/command.
FAST_QUERIES = ("KRDG? A", "KRDG? B",
                "HTR? 1", "SETP? 1", "HTR? 2", "SETP? 2")
MODES = {0: "off", 1: "PID", 2: "zone", 3: "open_loop",
         4: "monitor", 5: "warmup", 6: "mirroring"}
INPUTS = {0: "none", 1: "A", 2: "B", 3: "C", 4: "D"}
# Monitoring queries remain separate from explicitly enabled setting changes.
READ_QUERY = re.compile(
    r"(?:\*IDN\?|(?:KRDG|RDGST|INTYPE)\? [ABCD]|"
    r"(?:OUTMODE|PID|RANGE|SETP)\? [1-4]|(?:HTR|HTRSET|HTRST|RAMP|RAMPST)\? [12]|AOUT\? [34])"
)
CHANNELS = (("A", "bearing", "#0072B2"), ("B", "drive", "#D55E00"))
HEATER_RANGES = ((0, "Off"), (1, "Low"), (2, "Med"), (3, "High"))   # RANGE codes of outputs 1 and 2
HEATER_FAULTS = {1: "OPEN LOAD", 2: "SHORT"}                        # HTRST? codes
LS_FEATURES = {"htrst": True}      # set False (for the whole run) if the 336 does not answer HTRST?

# --- AMI Model 1700 (heat-exchanger LN2 level) ----------------------------------
AMI_LOG_SUBDIR = "ami1700_logs"
AMI_DEFAULTS = {"ip": "192.0.2.30", "http_port": 80, "scpi_port": 7180, "poll_seconds": 60.0, "enabled": True}

# --- AMC 527 GHz source, through the AWG server (awg_dnp_server.m) -------------------
AWG_LOG_SUBDIR = "awg_logs"
AWG_DEFAULTS = {"host": "", "port": 1234, "status_port": 1235, "cw_min_ghz": 525.0, "cw_max_ghz": 530.0,
                "max_amp_v": 0.4, "enabled": True}
AWG_CMD_FILE = "/opt/dnptools/awg_cmd.py"          # its HOST and PORT are used when [AMC527] host is empty
AWG_POWER_CAL = "/opt/dnptools/awg_power_cal.txt"  # drive voltage (mV) -> source power (mW)
AWG_HARD_MAX_V = 0.4                               # full drive; never more, whatever the config says
AWG_POLL_S = 1.0                                   # status is read this often (logged only when it changes)
AWG_STATUS_TIMEOUT_S = 2.0                         # connecting to the status port
AWG_STATUS_WAIT_S = 1.0                            # waiting for one reply before the next poll
AWG_BUSY_GIVE_UP_S = 60.0                          # unanswered this long: reconnect
AWG_DOWN_AFTER_S = 5.0                             # no reply this long: show NO CONNECTION (no flicker on one miss)
AWG_READBACK_S = 60.0                              # a command not reported back by then is flagged
AWG_HISTORY_N = 4                                  # commands shown in the "Recent commands" box
DNP_ACTIVE_PATH = "/opt/nmrdata/dnp_active.json"   # the DNP run in progress (dnp_core.py)
AWG_TOUCHED_PATH = "/opt/nmrdata/dnp_awg_touched"  # written before each command sent from here: a
                                                   # run then re-sends its next cw (dnp_core.py)
DNP_ACTIVE_STALE_S = 600
AWG_CSV_COLUMNS = ["time_local", "unix_time", "host", "reachable", "output", "mode", "freq_ghz", "amp_v",
                   "command", "result", "since", "from", "awg_link", "dnp_run", "event"]

# --- TopSpin temperature window (edte): probe gas / shims channels, gas flow, chiller ---
VT_LOG_SUBDIR = "topspin_vt_logs"
VT_DEFAULTS = {"poll_seconds": 5.0, "record_dir": "", "enabled": True}
VT_ERROR_LOG_EVERY_S = 60.0                        # without readings, one error row per minute
VT_STALE_AFTER_S = 60.0                            # older values are not shown or logged as current
VT_RECORD_DIR = "/opt/topspin3.6.2/prog/logfiles"  # where the temperature window writes its record files
VT_KEYS = ("probe_temp_K", "probe_target_K", "probe_heater_pct", "probe_heater_max_pct", "probe_heater_max_W",
           "shim_temp_K", "shim_target_K", "shim_heater_pct", "shim_heater_max_pct", "shim_heater_max_W",
           "probe_gas_lph", "probe_gas_target_lph", "chiller_mode", "chiller_code")
VT_CSV_COLUMNS = ["time_local", "unix_time"] + list(VT_KEYS) + ["status"]

# --- Look --------------------------------------------------------------------
UI_FONT = "Helvetica"
MUTED = "#526277"
ERROR_RED = "#b42318"
OK_GREEN = "#16714b"
INK = "#26364a"
PANEL_BG = "#f4f7fb"
DISABLED_BG = "#e8edf3"
ALL_OFF_RED = "#e2231a"        # Lake Shore front-panel ALL OFF key
ALL_OFF_PRESSED = "#b0170f"
ALL_OFF_DIM = "#eba6a2"        # while Control is locked
PENDING_BG = "#ffe3a3"         # amber: an edit that has not been applied yet
PENDING_DARK = "#b26a00"
LOCKED_SELECTED = "#7b8794"    # selected heater range while Control is locked
LIVE_GREEN = "#16714b"


# ==========================================================================
# Small helpers
# ==========================================================================

NAN = float("nan")
ISO_RE = re.compile(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d):(\d\d)(?:\.(\d{1,6}))?(Z|[+-]\d\d:?\d\d)?$")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def parse_iso(text):
    """datetime.fromisoformat replacement (that only exists from Python 3.7)."""
    match = ISO_RE.match(text.strip())
    if not match:
        raise ValueError("Not an ISO timestamp: {!r}".format(text))
    year, month, day, hour, minute, second, fraction, zone = match.groups()
    value = datetime(int(year), int(month), int(day), int(hour), int(minute), int(second),
                     int((fraction or "0").ljust(6, "0")))
    if zone is None:
        return value
    if zone == "Z":
        offset = 0
    else:
        digits = zone[1:].replace(":", "")
        offset = (int(digits[:2]) * 60 + int(digits[2:])) * (1 if zone[0] == "+" else -1)
    return value.replace(tzinfo=timezone(timedelta(minutes=offset)))


def number(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"Non-finite reading: {text!r}")
    return value


def number_or_nan(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return NAN
    return result if math.isfinite(result) else NAN


def to_plot_time(epoch):
    return mdates.date2num(datetime.fromtimestamp(epoch, timezone.utc))


def to_plot_times(epochs):
    return mdates.date2num([datetime.fromtimestamp(t, timezone.utc) for t in epochs])


def envelope(x, y, max_points):
    """
    Reduce a long series to per-time-bin min/max pairs, so short excursions
    stay visible. The line is broken (NaN) after a bin that contains a missing
    reading and across empty bins, so gaps are not bridged by a straight line.
    """
    if len(x) <= max_points or x[-1] <= x[0]:
        return x, y
    width = (x[-1] - x[0]) / (max_points // 3)
    bins = np.floor((x - x[0]) / width).astype(int)
    starts = np.flatnonzero(np.r_[True, bins[1:] != bins[:-1]])
    with np.errstate(all="ignore"):
        lows = np.fmin.reduceat(y, starts)
        highs = np.fmax.reduceat(y, starts)
    has_nan = np.add.reduceat(np.isnan(y).astype(int), starts) > 0
    bin_ids = bins[starts]
    xs, ys = [], []
    for j, start in enumerate(starts):
        xs += [x[start], x[start]]
        ys += [lows[j], highs[j]]
        gap_follows = j + 1 < len(starts) and bin_ids[j + 1] > bin_ids[j] + 1
        if has_nan[j] or gap_follows:
            xs.append(x[start])
            ys.append(NAN)
    return np.array(xs), np.array(ys)


def recent_columns(data, since_epoch, width):
    """
    Columns (as float arrays) of the rows of a time-ordered deque with epoch >= since_epoch.
    Walks back from the newest row, so the 30 min plots never touch the rest of the 24 h buffer.
    """
    rows = []
    for row in reversed(data):
        if row[0] < since_epoch:
            break
        rows.append(row)
    rows.reverse()
    table = np.array(rows, dtype=float).reshape(-1, width)
    return [table[:, k] for k in range(width)]


def visible_limits(epochs, now, span_s):
    """
    x-limits (as plot times). The 24 h plots start at the oldest point (at least
    MIN_SPAN_S); shorter plots always show their full span.
    """
    keep = epochs >= now - span_s
    if span_s < LONG_SPAN_S:
        return keep, to_plot_time(now - span_s), to_plot_time(now + 30)
    oldest = epochs[keep][0] if keep.any() else now
    left = max(min(oldest, now - MIN_SPAN_S), now - span_s)
    return keep, to_plot_time(left), to_plot_time(now + 60)


def set_y_limits(ax, values, minimum_pad, floor=None):
    finite = values[np.isfinite(values)]
    if finite.size:
        low, high = float(finite.min()), float(finite.max())
        pad = max(0.1 * (high - low), minimum_pad)
        bottom = low - pad
        if floor is not None and low >= floor:
            # a small margin below the floor keeps a flat trace at the floor visible above the axis line
            bottom = max(bottom, floor - 0.03 * (high + pad - floor))
        ax.set_ylim(bottom, high + pad)


def differs(text, value):
    """True if an edit field's text is not the given live value (unparsable text counts as changed)."""
    try:
        return not math.isclose(float(text), float(value), abs_tol=1e-9)
    except (TypeError, ValueError):
        return True


# ==========================================================================
# Configuration file
# ==========================================================================

AMI_CONFIG_TEXT = """
[AMI1700]
# AMI Model 1700 LN2 level meter on the heat exchanger. Its address is assigned
# by DHCP: if it changes, read the new one on the instrument's network
# configuration screen and update ip here. enabled = no hides it.
ip = 192.0.2.30
poll_seconds = 60
enabled = yes
"""

DEFAULT_CONFIG_TEXT = """\
# DNP monitor configuration.
# Read only when the monitor starts: restart the monitor after editing.
# The addresses below are placeholders (192.0.2.x is reserved for examples):
# replace them with your instruments' addresses.
#
# Each [MAS3-...] section is one MAS3 controller. Panels are stacked in this
# order (first = top). The section name is also the log folder name, so keep
# it unchanged to keep the history.
#   ip              IPv4 address of the controller
#   user, password  login used only to READ the pressures from the Manual
#                   Rotation page (nothing is ever submitted to that page)
#   read_pressures  yes/no; "no" skips the login and shows spin rate only
#   service_user, service_password
#                   optional Service login. When set, it is used instead of
#                   user/password, and the main (gas supply) and tank pressures
#                   are also read from Service > Diagnosis Informations, which
#                   the Administrator login cannot open. Pages are only read.

[MAS3-test-stand]
ip = 192.0.2.10
user = Administrator
password = admin
read_pressures = yes
service_user =
service_password =

[MAS3-above-console]
ip = 192.0.2.20
user = Administrator
password = admin
read_pressures = yes
service_user =
service_password =

[LakeShore336]
# hold_minutes: how long "Hold view" under the plots keeps unticked traces
# hidden before the full view comes back by itself (1-1440, default 60)
host = lakeshore336.example.com
port = 7777
hold_minutes = 60
""" + AMI_CONFIG_TEXT


class ConfigError(Exception):
    pass


def load_config(path):
    """
    Returns (MAS controllers in file order, Lake Shore host/port, AMI 1700 settings,
    whether the file was created, whether the [AMI1700] section was added to it,
    AMC 527 settings from the optional [AMC527] section, TopSpin temperature
    window settings from the optional [TopSpinVT] section).
    """
    path = Path(path)
    created = False
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULT_CONFIG_TEXT)
        os.chmod(str(path), 0o600)
        created = True
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with open(str(path)) as handle:
            parser.read_file(handle)
    except (OSError, configparser.Error) as error:
        raise ConfigError("{}: {}".format(path, error))
    ami_added = False
    if not any(name.lower() == "ami1700" for name in parser.sections()):
        try:                      # a config file from an earlier version: add the new section
            with open(str(path), "a") as handle:
                handle.write(AMI_CONFIG_TEXT)
            ami_added = True
        except OSError:
            pass
        parser.read_string(AMI_CONFIG_TEXT)

    controllers = OrderedDict()
    lakeshore = {"host": LS_HOST, "port": LS_PORT, "hold_minutes": HOLD_DEFAULT_MIN}
    ami = dict(AMI_DEFAULTS)
    awg = dict(AWG_DEFAULTS)
    vt = dict(VT_DEFAULTS)
    for name in parser.sections():
        section = parser[name]

        def fail(message):
            raise ConfigError("{}, section [{}]: {}".format(path, name, message))

        if name.lower() == "amc527":
            awg["host"] = section.get("host", "").strip()
            try:
                awg["port"] = section.getint("port", AWG_DEFAULTS["port"])
                awg["status_port"] = section.getint("status_port", AWG_DEFAULTS["status_port"])
                awg["cw_min_ghz"] = section.getfloat("cw_min_ghz", AWG_DEFAULTS["cw_min_ghz"])
                awg["cw_max_ghz"] = section.getfloat("cw_max_ghz", AWG_DEFAULTS["cw_max_ghz"])
                awg["max_amp_v"] = section.getfloat("max_amp_v", AWG_DEFAULTS["max_amp_v"])
                awg["enabled"] = section.getboolean("enabled", True)
            except ValueError as error:
                fail(str(error))
            if not awg["cw_min_ghz"] < awg["cw_max_ghz"]:
                fail("cw_min_ghz must be below cw_max_ghz")
            if not 0 < awg["max_amp_v"] <= AWG_HARD_MAX_V:
                fail("max_amp_v must be above 0 and at most {:g}".format(AWG_HARD_MAX_V))
            continue

        if name.lower() == "topspinvt":
            try:
                vt["poll_seconds"] = section.getfloat("poll_seconds", VT_DEFAULTS["poll_seconds"])
                vt["record_dir"] = section.get("record_dir", "").strip()
                vt["enabled"] = section.getboolean("enabled", True)
            except ValueError as error:
                fail(str(error))
            if not 2 <= vt["poll_seconds"] <= 3600:
                fail("poll_seconds must be 2-3600")
            continue

        if name.lower() == "lakeshore336":
            lakeshore["host"] = section.get("host", LS_HOST).strip()
            try:
                lakeshore["port"] = section.getint("port", LS_PORT)
            except ValueError:
                fail("port must be a whole number")
            try:
                lakeshore["hold_minutes"] = section.getfloat("hold_minutes", HOLD_DEFAULT_MIN)
            except ValueError:
                fail("hold_minutes must be a number")
            if not 1 <= lakeshore["hold_minutes"] <= HOLD_MAX_MIN:
                fail("hold_minutes must be 1-{}".format(HOLD_MAX_MIN))
            continue
        if name.lower() == "ami1700":
            ami["ip"] = section.get("ip", AMI_DEFAULTS["ip"]).strip()
            try:
                ipaddress.IPv4Address(ami["ip"])
            except ValueError:
                fail("ip = {!r} is not an IPv4 address".format(ami["ip"]))
            try:
                ami["http_port"] = section.getint("http_port", 80)
                ami["scpi_port"] = section.getint("scpi_port", 7180)
                ami["poll_seconds"] = section.getfloat("poll_seconds", 60.0)
                ami["enabled"] = section.getboolean("enabled", True)
            except ValueError as error:
                fail(str(error))
            if not 10 <= ami["poll_seconds"] <= 3600:
                fail("poll_seconds must be 10-3600")
            continue
        if not re.match(r"^[A-Za-z0-9_.-]+$", name):
            fail("the name may contain only letters, digits, '-', '_' and '.'")
        ip = section.get("ip", "").strip()
        try:
            ipaddress.IPv4Address(ip)
        except ValueError:
            fail("ip = {!r} is not an IPv4 address".format(ip))
        try:
            port = section.getint("port", 80)
            read_pressures = section.getboolean("read_pressures", True)
        except ValueError as error:
            fail(str(error))
        if not 1 <= port <= 65535:
            fail("port must be 1-65535")
        controllers[name] = {
            "ip": ip,
            "host": ip if port == 80 else "{}:{}".format(ip, port),
            "user": section.get("user", "Administrator"),
            "password": section.get("password", "admin"),
            "read_pressures": read_pressures,
            "service_user": section.get("service_user", "").strip(),
            "service_password": section.get("service_password", ""),
            "color": MAS_COLORS[len(controllers) % len(MAS_COLORS)],
        }
    if not controllers:
        raise ConfigError("{}: no MAS controller sections".format(path))
    if len(controllers) > 3:
        raise ConfigError("{}: at most 3 MAS controllers fit in the window".format(path))
    return controllers, lakeshore, ami, created, ami_added, awg, vt


# ==========================================================================
# MAS: reading the controller pages, logging, history
# ==========================================================================

TAG_RE = re.compile(r"<[^>]+>")
SPIN_RE = re.compile(r"Spin Rate \(Hz\)\s*(-?[\d.]+)")
SIGNAL_RE = re.compile(r"Signal Level\s*([\d.]+)\s*%(?:\s*-\s*(.*?))?\s*(?=Gain\b|$)")
GAIN_RE = re.compile(r"Gain\s*\([^)]*\)\s*(\d+)")
# Talk to the controllers directly, never through an http_proxy setting.
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def mas_status_url(host):
    return "http://{}/DeviceStatus.html".format(host)


def page_to_text(html):
    text = unescape(TAG_RE.sub(" ", html))
    return re.sub(r"\s+", " ", text).strip()


def parse_mas_status(text):
    """
    Parse the plain text of DeviceStatus.html, e.g.
      "Rotation Running Spin Rate (Hz) 120 Signal Level 7.5% - Critical Gain (0..63) 245"
    """
    match = SPIN_RE.search(text)
    if not match:
        raise ValueError("'Spin Rate (Hz)' not found on the status page")
    result = {"spin_hz": float(match.group(1)), "status": text[:match.start()].strip()[:120],
              "signal_pct": None, "signal_note": "", "gain": None}
    signal_match = SIGNAL_RE.search(text)
    if signal_match:
        result["signal_pct"] = float(signal_match.group(1))
        result["signal_note"] = (signal_match.group(2) or "").strip()
    gain_match = GAIN_RE.search(text)
    if gain_match:
        result["gain"] = int(gain_match.group(1))
    return result


def read_mas_controller(host, timeout):
    with HTTP.open(mas_status_url(host), timeout=timeout) as response:
        html = response.read().decode("utf-8", "replace")
    result = parse_mas_status(page_to_text(html))
    result["status_error"] = 'class="error"' in html     # the controller marks error messages this way
    return result


# --- Manual Rotation page (pressures) -------------------------------------------

MANUAL_ROTATION_PATH = "/ewp/device/main/ManualRotation/"
PRESSURE_IDS = (("bearing_mbar", "BEARING_PRESSURE"),
                ("bearing_sense_mbar", "BEARING_SENSE_PRESSURE"),
                ("drive_mbar", "DRIVE_PRESSURE"))
SESSION_RE = re.compile(r'name="session"\s+value="([0-9a-fA-F]{8,})"')
FRAME_STATE_RE = re.compile(r"Frame cooling is</span>.*?<span>([^<]*)</span>", re.S)
FRAME_SET_RE = re.compile(r'name="FrameCoolingPressure"[^>]*\bvalue="(-?[\d.]+)"')
ROTATION_STATE_RE = re.compile(r"Rotation State</span>.*?<span>([^<]*)</span>", re.S)
PRESSURE_KEYS = ("bearing_mbar", "bearing_sense_mbar", "drive_mbar",
                 "frame_cooling", "frame_cooling_set_mbar", "rotation_state")


class NeedLogin(Exception):
    pass


def parse_manual_rotation(html):
    """Values from the Manual Rotation page; NeedLogin if the page was refused."""
    if "<title>Access Denied" in html or 'id="BEARING_PRESSURE"' not in html:
        raise NeedLogin()
    values = {}
    for key, element in PRESSURE_IDS:
        match = re.search(r'id="{}"[^>]*>\s*(-?[\d.]+)\s*<'.format(element), html)
        values[key] = float(match.group(1)) if match else None
    match = FRAME_STATE_RE.search(html)
    values["frame_cooling"] = match.group(1).strip() if match else ""
    match = FRAME_SET_RE.search(html)
    values["frame_cooling_set_mbar"] = float(match.group(1)) if match else None
    match = ROTATION_STATE_RE.search(html)
    values["rotation_state"] = match.group(1).strip() if match else ""
    return values


DIAGNOSIS_PATH = "/ewp/device/service/DiagnosisInformations/"
SUPPLY_KEYS = ("main_mbar", "tank_mbar")
MAIN_RE = re.compile(r"Main Pressure\s*\(intern\)\s*(-?[\d.]+)\s*mbar", re.I)
TANK_RE = re.compile(r"Tank Pressure\s*\(extern\)\s*(-?[\d.]+)\s*mbar", re.I)


def parse_diagnosis(html):
    """
    Main and tank pressures from the Diagnosis Informations page; NeedLogin if refused.
    Its Pressures table reads e.g. "Main Pressure (intern) 6209 mbar  Tank Pressure (extern) 6033 mbar".
    """
    if "<title>Access Denied" in html or "Main Pressure" not in html:
        raise NeedLogin()
    text = page_to_text(html)
    values = {}
    for key, pattern in (("main_mbar", MAIN_RE), ("tank_mbar", TANK_RE)):
        match = pattern.search(text)
        values[key] = float(match.group(1)) if match else None
    return values


class ManualRotationReader:
    """
    Reads the pressures with a login session. The only requests it ever makes:
      POST /ewp/login (user, password), GET the Manual Rotation page (and, with
      the Service login, the Diagnosis Informations page) with ?session=...,
      and POST /ewp/logout (session) when the program stops.
    """

    def __init__(self, host, user, password, timeout):
        self.host, self.user, self.password, self.timeout = host, user, password, timeout
        self.session = None
        self.last_login_attempt = None
        self.login_error = ""

    def _request(self, path, form=None):
        data = urllib.parse.urlencode(form).encode() if form is not None else None
        request = urllib.request.Request("http://{}{}".format(self.host, path), data=data)
        try:
            with HTTP.open(request, timeout=self.timeout) as response:
                return response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:   # the refused page comes back as HTTP 403
            return error.read().decode("utf-8", "replace")

    def _login_allowed(self):
        return self.last_login_attempt is None or time.monotonic() - self.last_login_attempt >= MAS_RELOGIN_AFTER_S

    def _login(self):
        self.last_login_attempt = time.monotonic()
        self.session = None
        html = self._request("/ewp/login", {"user": self.user, "password": self.password})
        match = SESSION_RE.search(html)
        if not match or "logged in as" not in html:
            self.login_error = "login as {} refused".format(self.user)
            raise PermissionError(self.login_error)
        self.session = match.group(1)
        self.login_error = ""

    def read(self):
        return self._read_page(MANUAL_ROTATION_PATH, parse_manual_rotation, "Manual Rotation")

    def read_supply(self):
        return self._read_page(DIAGNOSIS_PATH, parse_diagnosis, "Diagnosis Informations")

    def _read_page(self, path, parse, title):
        if self.session is None:
            if not self._login_allowed():
                raise PermissionError(self.login_error or "not logged in")
            self._login()
        html = self._request(path + "?session=" + self.session)
        try:
            return parse(html)
        except NeedLogin:
            self.session = None              # session expired or was ended elsewhere
            if not self._login_allowed():
                raise PermissionError("session ended; logging in again shortly")
            self._login()
            html = self._request(path + "?session=" + self.session)
            try:
                return parse(html)
            except NeedLogin:
                self.session = None
                raise PermissionError("logged in as {} but the {} page was refused".format(self.user, title))

    def logout(self):
        if self.session is not None:
            try:
                self._request("/ewp/logout", {"session": self.session, "logoutSubmit": "Log out"})
            except Exception:
                pass
            self.session = None


# --- Logging ------------------------------------------------------------------------

def clean_lines(handle):
    """Lines of a log file without NUL bytes. After a power cut or hard reset the file being written
    can end in a block of NUL bytes (the file system had reserved the space but not written it),
    which the csv module refuses to read."""
    for line in handle:
        yield line.replace("\0", "") if "\0" in line else line


def load_mas_history(folder, name, since_epoch):
    """[(unix_time, spin_hz or NaN)] from this controller's folder; rows naming another controller are skipped and counted."""
    points, foreign = [], 0
    if not folder.is_dir():
        return points, foreign
    for path in sorted(folder.glob(name + "_*.csv")):
        try:
            if path.stat().st_mtime < since_epoch:
                continue
            with open(str(path), "r", newline="", encoding="utf-8", errors="replace") as handle:
                for row in csv.DictReader(clean_lines(handle)):
                    try:
                        if row.get("controller") != name:
                            foreign += 1
                            continue
                        epoch = float(row["unix_time"])
                        if epoch >= since_epoch:
                            value = (row.get("spin_rate_hz") or "").strip()
                            points.append((epoch, float(value) if value else NAN))
                    except (KeyError, TypeError, ValueError):
                        pass
        except (OSError, csv.Error) as error:       # a damaged file costs its own rows only
            print("Could not read {}: {}".format(path, error))
    points.sort(key=lambda item: item[0])
    return points, foreign


class MasCsvLog:
    """One MAS controller's CSV output; a new file every NEW_FILE_EVERY_S."""

    def __init__(self, folder, name, ip):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.name, self.ip = name, ip
        self.handle = self.writer = self.started = self.path = None

    def write(self, reading):
        new_path = None
        if self.handle is None or reading["epoch"] - self.started >= NEW_FILE_EVERY_S:
            self.close()
            stamp = datetime.fromtimestamp(reading["epoch"]).strftime("%Y-%m-%d_%H%M%S")
            self.path = self.folder / "{}_{}.csv".format(self.name, stamp)
            self.handle = open(str(self.path), "a", newline="")
            self.writer = csv.writer(self.handle)
            if self.handle.tell() == 0:
                self.writer.writerow(MAS_CSV_COLUMNS)
            self.started = reading["epoch"]
            new_path = self.path

        def blank(value):
            return "" if value is None else value

        self.writer.writerow([
            datetime.fromtimestamp(reading["epoch"]).isoformat(timespec="milliseconds"),
            "{:.3f}".format(reading["epoch"]), self.name, self.ip,
            blank(reading["spin_hz"]), blank(reading["signal_pct"]), reading["signal_note"],
            blank(reading["gain"]),
            "ERROR: " + reading["error"] if reading["error"] else reading["status"],
        ] + [blank(reading[key]) for key in PRESSURE_KEYS + SUPPLY_KEYS])
        self.handle.flush()
        return new_path

    def close(self):
        if self.handle is not None:
            self.handle.close()
            self.handle = None


class MasPoller(threading.Thread):
    """
    Reads one MAS controller and writes its CSV. Spin rate every
    MAS_POLL_INTERVAL_S; pressures every MAS_PRESSURE_EVERY_S. While the
    controller is unreachable, one error row is written per MAS_ERROR_LOG_EVERY_S.
    """

    def __init__(self, name, cfg, folder, out_queue):
        super().__init__(daemon=True)
        self.controller = name
        self.host = cfg["host"]
        self.out_queue = out_queue
        self.stop_event = threading.Event()
        self.log = MasCsvLog(folder, name, cfg["ip"])
        service = bool(cfg.get("service_user"))
        user, password = ((cfg["service_user"], cfg["service_password"]) if service
                          else (cfg["user"], cfg["password"]))
        self.reader = (ManualRotationReader(cfg["host"], user, password, MAS_REQUEST_TIMEOUT_S)
                       if cfg["read_pressures"] else None)
        self.read_supply = service and self.reader is not None
        self.supply = {}
        self.supply_epoch = None
        self.supply_error = "" if self.read_supply else "no service_user in the config file"
        self.pressures = {}
        self.pressure_epoch = None
        self.pressure_error = "" if self.reader else "pressure reading off in the config file"

    def stop(self):
        self.stop_event.set()

    def run(self):
        next_time = time.monotonic()
        next_pressure = next_time
        next_supply = next_time
        previous_error = False
        last_error_logged = None
        try:
            while not self.stop_event.is_set():
                reading = {"epoch": time.time(), "spin_hz": None, "signal_pct": None,
                           "signal_note": "", "gain": None, "status": "", "error": "", "status_error": False}
                reading.update((key, None) for key in PRESSURE_KEYS + SUPPLY_KEYS)
                try:
                    reading.update(read_mas_controller(self.host, MAS_REQUEST_TIMEOUT_S))
                except Exception as error:  # network, HTTP, or parse error
                    reading["error"] = "{}: {}".format(type(error).__name__, error)

                if not reading["error"] and self.reader is not None and time.monotonic() >= next_pressure:
                    next_pressure = time.monotonic() + MAS_PRESSURE_EVERY_S
                    try:
                        self.pressures = self.reader.read()
                        self.pressure_epoch = time.time()
                        self.pressure_error = ""
                    except Exception as error:
                        self.pressure_error = "{}: {}".format(type(error).__name__, error)
                if (not reading["error"] and self.pressure_epoch is not None
                        and reading["epoch"] - self.pressure_epoch <= PRESSURE_STALE_AFTER_S):
                    reading.update(self.pressures)
                reading["pressure_error"] = self.pressure_error
                if not reading["error"] and self.read_supply and time.monotonic() >= next_supply:
                    next_supply = time.monotonic() + MAS_SUPPLY_EVERY_S
                    try:
                        self.supply = self.reader.read_supply()
                        self.supply_epoch = time.time()
                        self.supply_error = ""
                    except Exception as error:
                        self.supply_error = "{}: {}".format(type(error).__name__, error)
                if (not reading["error"] and self.supply_epoch is not None
                        and reading["epoch"] - self.supply_epoch <= SUPPLY_STALE_AFTER_S):
                    reading.update(self.supply)
                reading["supply_error"] = self.supply_error if self.read_supply else ""
                if self.stop_event.is_set():
                    break

                write_row = True
                if reading["error"]:
                    write_row = (not previous_error or last_error_logged is None
                                 or reading["epoch"] - last_error_logged >= MAS_ERROR_LOG_EVERY_S)
                    if write_row:
                        last_error_logged = reading["epoch"]
                previous_error = bool(reading["error"])
                if write_row:
                    try:
                        new_path = self.log.write(reading)
                        if new_path is not None:
                            self.out_queue.put(("file", self.controller, str(new_path)))
                    except OSError as error:
                        self.out_queue.put(("log_error", self.controller, str(error)))
                self.out_queue.put(("reading", self.controller, reading))

                next_time += MAS_POLL_INTERVAL_S
                delay = next_time - time.monotonic()
                if delay < 0:
                    next_time, delay = time.monotonic(), 0
                self.stop_event.wait(delay)
        finally:
            self.log.close()
            if self.reader is not None:
                self.reader.logout()


def rmsd_about_mean(data, now, window_s):
    """RMSD of the valid readings in the last window_s about their own mean."""
    values = []
    for epoch, _, spin in reversed(data):
        if epoch < now - window_s:
            break
        if not math.isnan(spin):
            values.append(spin)
    if len(values) < RMSD_MIN_POINTS:
        return None, len(values), None
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values)), len(values), mean


# ==========================================================================
# Lake Shore 336: communication and acquisition (from lakeshore336_logger.py;
# only logging paths, file rotation, and Python 3.6 compatibility changed)
# ==========================================================================

def associated(row, channel):
    """Output assigned to an input; prefer a control loop over an off/monitor output."""
    if not row:
        return None
    candidates = [n for n in range(1, 5) if row.get(f"out{n}_control_input") == channel]
    return next((n for n in candidates if row.get(f"out{n}_mode") in ("PID", "zone")),
                candidates[0] if candidates else None)


class Controller:
    def __init__(self, host, port, timeout):
        self.sock = socket.create_connection((host, port), timeout)
        self.sock.settimeout(timeout)
        self.buffer = b""
        self.last_reply = 0.0
        self.responses = {}

    def close(self):
        self.sock.close()

    def query(self, command):
        if not READ_QUERY.fullmatch(command):
            raise ValueError(f"Query is not in the read-only allowlist: {command!r}")
        # Keep requests separate; TCP packets do not define response boundaries.
        time.sleep(max(0.0, QUERY_GAP_SECONDS - (time.monotonic() - self.last_reply)))
        self.sock.sendall((command + "\r\n").encode("ascii"))
        deadline = time.monotonic() + self.sock.gettimeout()
        while b"\n" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Timed out waiting for {command}")
            timeout = self.sock.gettimeout()
            self.sock.settimeout(remaining)
            try:
                chunk = self.sock.recv(4096)
            finally:
                self.sock.settimeout(timeout)
            if not chunk:
                raise ConnectionError(f"Controller disconnected during {command}")
            self.buffer += chunk
            if len(self.buffer) > 8192:
                raise ValueError("Oversized controller response")
        line, self.buffer = self.buffer.split(b"\n", 1)
        self.last_reply = time.monotonic()
        reply = line.decode("ascii").strip()
        if not reply:
            raise ValueError(f"Empty response to {command}")
        self.responses[command] = reply
        return reply

    def apply_control(self, request, controls):
        self.control_write_attempted = False
        self.control_target_K = None
        self.control_active_sp_K = None
        output, channel = request["output"], request["channel"]
        if output not in (1, 2) or channel not in ("A", "B"):
            raise ValueError("Controls support heater outputs 1 and 2 assigned to A/B")
        controls.check(request)
        mode, assigned, _ = map(int, self.query(f"OUTMODE? {output}").split(","))
        if assigned != {"A": 1, "B": 2}[channel]:
            raise ValueError("Output assignment changed; switch Control off/on to reload")
        units = int(self.query(f"INTYPE? {channel}").split(",")[-1])
        if units not in (1, 2) or units != request["units"]:
            raise ValueError("Input units changed or are not temperature units; reload controls")
        wanted = validate_controls(request["values"])
        baseline = request["baseline"]
        change_sp = wanted[0] != baseline[0]
        change_pid = wanted[1:] != baseline[1:]
        actual_sp = number(self.query(f"SETP? {output}"))
        actual_sp_K = actual_sp if units == 1 else actual_sp + 273.15
        actual_pid = tuple(map(number, self.query(f"PID? {output}").split(",")))
        ramp_enabled, ramp_rate = self.query(f"RAMP? {output}").split(",")
        actual_ramp = number(ramp_rate) if int(ramp_enabled) else 0.0
        was_ramping = bool(int(self.query(f"RAMPST? {output}")))
        wanted_ramp = validate_ramp(request.get("ramp_rate", actual_ramp))
        baseline_ramp = request.get("ramp_baseline", actual_ramp)
        change_ramp = not math.isclose(wanted_ramp, baseline_ramp, abs_tol=0.001)
        if change_ramp and not math.isclose(actual_ramp, baseline_ramp, abs_tol=0.001):
            raise ValueError("Ramp setting changed at controller; switch Control off/on to reload")
        wanted_range = request.get("range")
        range_baseline = request.get("range_baseline")
        actual_range = int(self.query(f"RANGE? {output}"))
        change_range = wanted_range is not None and wanted_range != range_baseline
        if change_range:
            if wanted_range not in (0, 1, 2, 3):
                raise ValueError("Heater range must be Off, Low, Med, or High")
            if actual_range not in (range_baseline, wanted_range):
                raise ValueError("Heater range changed at controller; switch Control off/on to reload")
            change_range = actual_range != wanted_range
        # A previous attempt may already have reached the target despite a lost reply.
        change_sp = change_sp and not math.isclose(actual_sp_K, wanted[0], abs_tol=0.001)
        change_pid = change_pid and any(not math.isclose(a, b, abs_tol=0.001)
                                        for a, b in zip(actual_pid, wanted[1:]))
        if change_sp and not was_ramping and not math.isclose(actual_sp_K, baseline[0], abs_tol=0.001):
            raise ValueError("Setpoint changed at controller; switch Control off/on to reload")
        if change_pid and any(not math.isclose(a, b, abs_tol=0.001)
                              for a, b in zip(actual_pid, baseline[1:])):
            raise ValueError("PID changed at controller; switch Control off/on to reload")
        commands = []
        if change_ramp:
            commands.append(f"RAMP {output},{int(wanted_ramp > 0)},{wanted_ramp:g}")
        if change_sp:
            raw_sp = wanted[0] if units == 1 else wanted[0] - 273.15
            commands.append(f"SETP {output},{raw_sp:.6g}")
        if change_pid:
            commands.append(f"PID {output}," + ",".join(f"{v:g}" for v in wanted[1:]))
        if change_range:
            commands.append(f"RANGE {output},{wanted_range}")
        for command in commands:
            controls.check(request)
            time.sleep(max(0.0, QUERY_GAP_SECONDS - (time.monotonic() - self.last_reply)))
            controls.check(request)
            self.control_write_attempted = True
            self.sock.sendall((command + "\r\n").encode("ascii"))
            self.last_reply = time.monotonic()
        # Read back without retrying writes: a lost response never replays a change.
        deadline = time.monotonic() + 2.0
        while True:
            read_sp = number(self.query(f"SETP? {output}"))
            read_sp_K = read_sp if units == 1 else read_sp + 273.15
            self.control_active_sp_K = read_sp_K
            read_pid = tuple(map(number, self.query(f"PID? {output}").split(",")))
            ramp_on, rate = self.query(f"RAMP? {output}").split(",")
            read_rate = number(rate) if int(ramp_on) else 0.0
            ramping = bool(int(self.query(f"RAMPST? {output}")))
            read_range = int(self.query(f"RANGE? {output}"))
            range_ok = not change_range or read_range == wanted_range
            sp_ok = not change_sp or math.isclose(read_sp_K, wanted[0], rel_tol=1e-5, abs_tol=0.001)
            pid_ok = not change_pid or all(math.isclose(a, b, abs_tol=0.051 if n < 2 else 0.51)
                                          for n, (a, b) in enumerate(zip(read_pid, wanted[1:])))
            ramp_ok = not change_ramp or math.isclose(read_rate, wanted_ramp, abs_tol=0.051)
            ramp_progress = (change_sp and ramping and read_rate > 0 and
                             min(actual_sp_K, wanted[0]) - .01 <= read_sp_K <= max(actual_sp_K, wanted[0]) + .01)
            if ramp_progress and pid_ok and ramp_ok and range_ok and not sp_ok:
                self.control_target_K = wanted[0]
                return (f"Target {wanted[0]:g} K sent; ramp active at {read_rate:g} K/min "
                        f"(active setpoint {read_sp_K:g} K)")
            if sp_ok and pid_ok and ramp_ok and range_ok:
                break
            if time.monotonic() >= deadline:
                raise ValueError(f"Setpoint/PID/range readback differs: SP {read_sp_K:g} K, PID {read_pid}, "
                                 f"range {read_range}; requested SP {wanted[0]:g} K, PID {wanted[1:]}, "
                                 f"ramp {wanted_ramp:g} K/min, range {wanted_range}")
            time.sleep(0.1)  # Repeat read queries only, never the write commands.
        return "Applied and read back" if commands else "No changes to apply"

    def all_heaters_off(self, request, controls):
        """RANGE 1,0 and RANGE 2,0 (both heater outputs off), then read back."""
        self.control_write_attempted = False
        self.control_target_K = self.control_active_sp_K = None
        controls.check(request)
        for output in (1, 2):
            time.sleep(max(0.0, QUERY_GAP_SECONDS - (time.monotonic() - self.last_reply)))
            self.control_write_attempted = True
            self.sock.sendall(f"RANGE {output},0\r\n".encode("ascii"))
            self.last_reply = time.monotonic()
        deadline = time.monotonic() + 2.0
        while True:            # read back; never repeat the writes
            ranges = [int(self.query(f"RANGE? {output}")) for output in (1, 2)]
            if ranges == [0, 0]:
                return "ALL OFF: heater outputs 1 and 2 are off (read back)"
            if time.monotonic() >= deadline:
                raise ValueError(f"ALL OFF read-back shows ranges {ranges}")
            time.sleep(0.1)

    def sample(self, identity, responses=None):
        query = self.query if responses is None else responses.__getitem__
        row = {"timestamp_utc": utc_now(), "identity": identity, "error": ""}
        for channel in "ABCD":
            row[f"temp_{channel}_K"] = number(query(f"KRDG? {channel}"))
            row[f"status_{channel}"] = int(query(f"RDGST? {channel}"))
            setup = query(f"INTYPE? {channel}").split(",")
            row[f"units_{channel}"] = {1: "K", 2: "C", 3: "sensor"}[int(setup[-1])]
        for output in range(1, 5):
            prefix = f"out{output}_"
            mode, control_input, powerup = map(int, query(f"OUTMODE? {output}").split(","))
            row[prefix + "mode"] = MODES.get(mode, str(mode))
            row[prefix + "control_input"] = (
                f"output{control_input}" if mode == 6 else INPUTS.get(control_input, str(control_input)))
            row[prefix + "powerup_enable"] = powerup
            p, i, d = map(number, query(f"PID? {output}").split(","))
            row.update({prefix + "P": p, prefix + "I": i, prefix + "D": d})
            row[prefix + "setpoint"] = number(query(f"SETP? {output}"))
            units = row.get(f"units_{row[prefix + 'control_input']}", "unknown")
            row[prefix + "setpoint_units"] = units
            setpoint = row[prefix + "setpoint"]
            row[prefix + "setpoint_K"] = (
                setpoint if units == "K" else setpoint + 273.15 if units == "C" else "")
            row[prefix + "range_code"] = int(query(f"RANGE? {output}"))
            command = "HTR" if output <= 2 else "AOUT"
            row[prefix + "level_percent"] = number(query(f"{command}? {output}"))
            if output <= 2:
                setup = query(f"HTRSET? {output}").split(",")
                if len(setup) != 4:
                    raise ValueError(f"Unexpected heater setup response: {setup!r}")
                row[prefix + "level_basis"] = {1: "current", 2: "power"}[int(setup[3])]
                enabled, rate = query(f"RAMP? {output}").split(",")
                row[prefix + "ramp_enabled"] = int(enabled)
                row[prefix + "ramp_rate_K_per_min"] = number(rate)
                row[prefix + "ramping"] = int(query(f"RAMPST? {output}"))
                status = ""
                if LS_FEATURES["htrst"]:
                    try:
                        status = int(query(f"HTRST? {output}"))
                    except KeyError:            # not in the cached responses
                        pass
                    except (TimeoutError, socket.timeout):    # unanswered: stop asking, keep logging
                        LS_FEATURES["htrst"] = False
                        self.buffer = b""
                        print("Lake Shore: HTRST? not answered; heater fault status disabled", file=sys.stderr)
                row[prefix + "heater_status"] = status
            else:
                row[prefix + "level_basis"] = "analog_full_scale"
        row["sample_end_utc"] = utc_now()
        return row


class DualRateSampler:
    """Fit background reads between the deadlines for the plotted A/B values."""

    def __init__(self, controller, interval):
        self.controller = controller
        self.interval = interval
        self.cache = dict(controller.responses)
        self.fast_queries = self.choose_fast_queries(identity="")
        self.background_queries = tuple(q for q in self.cache if q != "*IDN?" and q not in self.fast_queries)
        self.background = deque(self.background_queries)
        self.fast_due = time.monotonic()
        self.full_due = self.fast_due + FULL_REFRESH_SECONDS
        self.last_fast = None
        self.last_fast_start = None
        self.previous_interval = interval.seconds
        self.full_readback_utc = utc_now()

    def choose_fast_queries(self, identity):
        context = self.controller.sample(identity, self.cache)
        outputs = {associated(context, channel) for channel in ("A", "B")}
        queries = list(FAST_QUERIES[:2])
        for output in sorted(n for n in outputs if n is not None):
            queries += [f"HTR? {output}" if output <= 2 else f"AOUT? {output}", f"SETP? {output}"]
        return tuple(queries)

    def next(self, identity, stop, controls=None):
        self.cache.update(self.controller.responses)  # Includes any explicit Apply readbacks.
        while not stop.is_set():
            if self.interval.seconds >= FULL_REFRESH_SECONDS or (controls is not None and controls.pending.is_set()):
                return None
            now = time.monotonic()
            if self.previous_interval != self.interval.seconds:
                if self.last_fast_start is not None:
                    self.fast_due = self.last_fast_start + self.interval.seconds
                self.previous_interval = self.interval.seconds
            if now >= self.full_due and not self.background and self.last_fast is not None:
                row = self.controller.sample(identity, self.cache)
                row["timestamp_utc"] = self.last_fast["timestamp_utc"]
                row["_fast_mode"] = True
                row["_fast_read_seconds"] = self.last_fast["_fast_read_seconds"]
                self.full_readback_utc = utc_now()
                self.full_due = max(self.full_due + FULL_REFRESH_SECONDS, now + 0.01)
                self.background = deque(self.background_queries)
                return row
            if now >= self.fast_due:
                started = time.monotonic()
                self.last_fast_start = started
                timestamp = utc_now()
                # Resolve the live outputs assigned to A and B from the latest configuration.
                queries = self.choose_fast_queries(identity)
                if queries != self.fast_queries:
                    self.fast_queries = queries
                    self.background_queries = tuple(q for q in self.cache if q != "*IDN?" and q not in queries)
                    self.background = deque(self.background_queries)
                    self.full_due = now + FULL_REFRESH_SECONDS
                for query in queries:
                    self.cache[query] = self.controller.query(query)
                row = self.controller.sample(identity, self.cache)
                row["timestamp_utc"] = timestamp
                row["_fast"] = True
                row["_fast_mode"] = True
                row["_fast_read_seconds"] = time.monotonic() - started
                row["_full_readback_utc"] = self.full_readback_utc
                self.last_fast = row
                self.fast_due = max(self.fast_due + self.interval.seconds,
                                    started + self.interval.seconds)
                return row
            if self.background and now + 0.09 < self.fast_due:
                query = self.background.popleft()
                self.cache[query] = self.controller.query(query)
                continue
            until = self.fast_due - time.monotonic()
            if not self.background:
                until = min(until, self.full_due - time.monotonic())
            stop.wait(min(0.05, max(0.001, until)))
        return None


def fieldnames():
    fields = ["timestamp_utc", "sample_end_utc", "identity", "error"]
    for channel in "ABCD":
        fields += [f"temp_{channel}_K", f"status_{channel}", f"units_{channel}"]
    for output in range(1, 5):
        fields += [f"out{output}_{name}" for name in (
            "mode", "control_input", "powerup_enable", "P", "I", "D",
            "range_code", "level_percent", "level_basis", "setpoint",
            "setpoint_units", "setpoint_K")]
        if output <= 2:
            fields += [f"out{output}_{name}" for name in ("ramp_enabled", "ramp_rate_K_per_min", "ramping",
                                                          "heater_status")]
    return fields


def fast_record(row):
    record = {key: row.get(key, "") for key in ("timestamp_utc", "sample_end_utc", "identity")}
    record["full_readback_utc"] = row.get("_full_readback_utc", "")
    for channel, name in (("A", "bearing"), ("B", "drive")):
        output = associated(row, channel)
        record.update({f"{name}_temperature_K": row.get(f"temp_{channel}_K", ""),
                       f"{name}_status": row.get(f"status_{channel}", ""),
                       f"{name}_output": output if output is not None else "",
                       f"{name}_heater_percent": row.get(f"out{output}_level_percent", ""),
                       f"{name}_setpoint_K": row.get(f"out{output}_setpoint_K", "")})
    return record


def positive_seconds(text):
    value = number(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("Must be greater than zero")
    return value


def validate_controls(values):
    sp, p, i, d = map(number, values)
    if not 0 <= sp <= 999999:
        raise ValueError("Setpoint must be 0–999999 K; controller curve limits also apply")
    if not (0.1 <= p <= 1000 and 0.1 <= i <= 1000 and 0 <= d <= 200):
        raise ValueError("Use P/I 0.1–1000 and D 0–200")
    if any(not math.isclose(v * 10, round(v * 10), abs_tol=1e-6) for v in (p, i)) or not d.is_integer():
        raise ValueError("Use increments of 0.1 for P/I and whole numbers for D")
    return sp, p, i, d


def validate_ramp(value):
    rate = number(value)
    if not 0 <= rate <= 100 or not math.isclose(rate * 10, round(rate * 10), abs_tol=1e-6):
        raise ValueError("Ramp must be 0–100 K/min, in steps of 0.1; 0 turns ramping off")
    return rate


class ControlState:
    def __init__(self):
        self.enabled = False
        self.generation = 0
        self.requests = queue.Queue()
        self.pending = threading.Event()
        self.last_activity = 0.0

    def set_enabled(self, enabled):
        self.generation += 1
        self.enabled = enabled
        self.last_activity = time.monotonic() if enabled else 0.0

    def touch(self):
        if self.enabled:
            self.last_activity = time.monotonic()

    def remaining(self):
        return max(0.0, CONTROL_IDLE_SECONDS - (time.monotonic() - self.last_activity))

    def submit(self, request):
        if not self.enabled or self.remaining() <= 0:
            raise ValueError("Enable Control before applying changes")
        request = dict(request, generation=self.generation)
        self.requests.put(request)
        self.pending.set()

    def check(self, request):
        if not self.enabled or self.remaining() <= 0 or request["generation"] != self.generation:
            raise ValueError("Control disabled; pending change cancelled")


class SamplingInterval:
    """Wake the waiting sampler when an interval edit changes its next deadline."""

    def __init__(self, seconds):
        self.condition = threading.Condition()
        self.seconds = seconds

    def set(self, text):
        seconds = number(text)
        if seconds < MIN_INTERVAL_SECONDS:
            raise ValueError("Use a finite interval of at least {:g} seconds".format(MIN_INTERVAL_SECONDS))
        with self.condition:
            self.seconds = seconds
            self.condition.notify_all()
        return seconds

    def wait(self, started, stop, pending=None):
        with self.condition:
            while not stop.is_set():
                if pending is not None and pending.is_set():
                    break
                remaining = started + self.seconds - time.monotonic()
                if remaining <= 0:
                    break
                self.condition.wait(min(remaining, 0.2))


class LakeShoreLog:
    """Full and fast CSV files in lakeshore336_logs/, rotated every NEW_FILE_EVERY_S."""

    def __init__(self, folder, on_file):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.on_file = on_file
        self.fields = fieldnames()
        self.file = self.writer = self.fast_file = self.fast_writer = None
        self.path = None
        self.started = None

    def _rotate_if_due(self):
        if self.file is not None and time.monotonic() - self.started < NEW_FILE_EVERY_S:
            return
        self.close()
        name = datetime.now(timezone.utc).strftime("lakeshore336_%Y%m%dT%H%M%S_%fZ.csv")
        self.path = self.folder / name
        self.file = self.path.open("a", newline="", encoding="utf-8")
        self.writer = csv.DictWriter(self.file, fieldnames=self.fields)
        self.writer.writeheader()
        self.file.flush()
        self.started = time.monotonic()
        print(f"Lake Shore log: {self.path}", file=sys.stderr)
        self.on_file(str(self.path))

    def write_full(self, row):
        self._rotate_if_due()
        self.writer.writerow({key: row.get(key, "") for key in self.fields})
        self.file.flush()

    def write_fast(self, record):
        self._rotate_if_due()
        if self.fast_file is None:
            fast_path = self.path.with_name(self.path.stem + "_fast.csv")
            self.fast_file = fast_path.open("a", newline="", encoding="utf-8")
            self.fast_writer = csv.DictWriter(self.fast_file, fieldnames=list(record))
            self.fast_writer.writeheader()
        self.fast_writer.writerow(record)
        self.fast_file.flush()

    def close(self):
        for handle in (self.file, self.fast_file):
            if handle is not None:
                handle.close()
        self.file = self.fast_file = None


def acquire(args, stop, on_row, interval, controls, on_notice, on_file):
    """Lake Shore acquisition loop (runs in a worker thread)."""
    log = LakeShoreLog(Path(args.base_dir) / LS_LOG_SUBDIR, on_file)
    controller = None
    sampler = None
    identity = ""
    failed = False
    try:
        while not stop.is_set():
            started = time.monotonic()
            timestamp = utc_now()
            try:
                if controller is None:
                    controller = Controller(args.ls_host, args.ls_port, args.timeout)
                    sampler = None
                    identity = controller.query("*IDN?")
                    parts = identity.split(",")
                    if len(parts) < 2 or parts[1].strip().upper() != "MODEL336":
                        raise ValueError(f"Expected MODEL336, received {identity!r}")
                    print(f"Connected: {identity}", file=sys.stderr)
                controls.pending.clear()
                while not controls.requests.empty():
                    request = controls.requests.get_nowait()
                    try:
                        if request.get("all_off"):
                            message = controller.all_heaters_off(request, controls)
                        else:
                            message = controller.apply_control(request, controls)
                    except (OSError, ValueError) as exc:
                        outcome = ("Change sent; readback not confirmed" if
                                   getattr(controller, "control_write_attempted", False)
                                   else "No change sent")
                        message = f"{outcome}: {exc}. Check live values before retrying."
                        print(f"{request['channel']}: {message}", file=sys.stderr)
                        on_notice({"channel": request["channel"], "error": True, "message": message,
                                   "channels": request.get("channels", ())})
                        # Always discard the failed request; transport failures reconnect.
                        if isinstance(exc, OSError):
                            raise
                    else:
                        on_notice({"channel": request["channel"], "error": False, "message": message,
                                   "target_K": getattr(controller, "control_target_K", None),
                                   "active_sp_K": getattr(controller, "control_active_sp_K", None),
                                   "desired_K": request.get("values", (None,))[0],
                                   "output": request.get("output"), "channels": request.get("channels", ())})
                if interval.seconds < FULL_REFRESH_SECONDS and hasattr(controller, "responses"):
                    if sampler is None:
                        row = controller.sample(identity)  # One complete startup snapshot.
                        row["_fast_mode"] = True
                        sampler = DualRateSampler(controller, interval)
                    else:
                        row = sampler.next(identity, stop, controls)
                        if row is None:
                            continue
                else:
                    sampler = None
                    row = controller.sample(identity)
            except (OSError, ValueError, KeyError) as exc:
                failed = True
                controls.set_enabled(False)
                while not controls.requests.empty():
                    cancelled = controls.requests.get_nowait()
                    on_notice({"channel": cancelled["channel"], "error": True,
                               "message": "Disconnected; queued change cancelled",
                               "channels": cancelled.get("channels", ())})
                controls.pending.clear()
                on_notice({"channel": None, "error": True, "message": "Disconnected; Control switched off"})
                row = {"timestamp_utc": timestamp, "sample_end_utc": utc_now(),
                       "identity": identity, "error": f"{type(exc).__name__}: {exc}"}
                print(row["error"], file=sys.stderr)
                if controller is not None:
                    controller.close()
                    controller = None
                identity = ""
                sampler = None
            if row.get("_fast"):
                log.write_fast(fast_record(row))
                on_row(row)
                continue
            log.write_full(row)
            on_row(row)
            if sampler is None:
                interval.wait(started, stop, controls.pending)
    finally:
        if controller is not None:
            controller.close()
        log.close()
    return 1 if failed else 0


def reading_status(row, channel):
    """RDGST code of an input (0 = valid reading); missing counts as 0, as in the original plot."""
    value = number_or_nan(row.get(f"status_{channel}"))
    return int(value) if math.isfinite(value) else 0


def temperature_point(row, epoch):
    """(epoch, T_A, T_B, heater_A %, heater_B %, setpoint_A K, setpoint_B K); NaN where unavailable."""
    if row.get("error"):
        return (epoch, NAN, NAN, NAN, NAN, NAN, NAN)
    temps, heaters, setpoints = [], [], []
    for channel, _, _ in CHANNELS:
        status = number_or_nan(row.get(f"status_{channel}"))
        temps.append(number_or_nan(row.get(f"temp_{channel}_K")) if status == 0 else NAN)
        output = associated(row, channel)
        heaters.append(number_or_nan(row.get(f"out{output}_level_percent")) if output else NAN)
        setpoints.append(number_or_nan(row.get(f"out{output}_setpoint_K")) if output else NAN)
    return tuple([epoch] + temps + heaters + setpoints)


def load_lakeshore_history(folder, since_epoch):
    """Temperature points from the full (not _fast) CSV files in folder."""
    points = []
    if not folder.is_dir():
        return points
    for path in sorted(folder.glob("lakeshore336_*.csv")):
        if path.name.endswith("_fast.csv"):
            continue
        try:
            if path.stat().st_mtime < since_epoch:
                continue
            with path.open(newline="", encoding="utf-8", errors="replace") as handle:
                for row in csv.DictReader(clean_lines(handle)):
                    try:
                        epoch = parse_iso(row["timestamp_utc"]).timestamp()
                    except (KeyError, TypeError, ValueError, AttributeError):
                        continue
                    if epoch >= since_epoch:
                        points.append(temperature_point(row, epoch))
        except (OSError, csv.Error) as error:       # a damaged file costs its own rows only
            print("Could not read {}: {}".format(path, error))
    points.sort(key=lambda item: item[0])
    return points


# ==========================================================================
# AMI Model 1700 nitrogen level meter (heat exchanger)
# ==========================================================================
#
# Reading: GET http://<ip>/get_json.cgi, the same JSON the instrument's own
# web page polls (no login). Writing (fill start/stop only): the documented
# SCPI interface on TCP port 7180 ("CONF:FILL:B <start>", "CONF:FILL:A <stop>"),
# followed by a read-back through get_json.cgi.

AMI_ERRORS = {-1: "LO setpoint out of range", -2: "fill B (start) out of range",
              -3: "fill A (stop) out of range", -4: "HI setpoint out of range",
              -5: "length set in percent mode", -6: "calibration value out of range",
              -7: "interval out of range", -8: "unrecognized command", -9: "invalid argument",
              -10: "calibration factor out of range", -11: "SCPI buffer overflow"}
AMI_FILL_STATES = {0: "AUTOFILL idle", 1: "FILLING", 2: "FILL TIMEOUT", 3: "autofill off"}
# Mode buttons (Off / Fill / Auto). The instrument's remote commands cannot change its fill mode
# (AUTOFILL, M-OPEN, M-CLOSED are front-panel/web only), so the modes are made with the documented
# fill-level commands while the instrument stays in AUTOFILL:
#   Off  = fill start 0.0 % (the manual: "If the START value is set to 0.0% the autofill function
#          will be disabled"); a fill under way is stopped by briefly lowering the stop level.
#   Fill = fill start raised just above the present level: the instrument opens the valve, closes it
#          at its own fill-stop level, and its fill timeout still applies. When the valve has closed
#          again the monitor puts the start level back (to the saved one, or to 0 if it was Off).
#   Auto = the saved fill start.
# The saved start level and the mode live in AMI_MODE_FILE, so a restart of the monitor finishes the job.
AMI_MODE_FILE = "ami1700_mode.json"
AMI_MODES = (("off", "Off"), ("fill", "Fill"), ("auto", "Auto"))
AMI_FILL_MARGIN = 1.0          # Fill: start level = present level + this (percent)
AMI_FILL_MIN_ROOM = 2.0        # Fill needs the level at least this far below the fill stop
AMI_FILL_START_WAIT_S = 180    # Fill: give up if the valve has not opened by then
AMI_FILL_POLL_S = 10           # poll this often while a Fill is under way
AMI_FILL_MODES = {1: "MANUAL valve open", 2: "MANUAL valve closed"}
AMI_SENSOR_ERRORS = {"LOS": "LOSS OF SENSOR", "SHORT": "SENSOR SHORTED", "UNCAL": "UNCALIBRATED"}
AMI_CSV_COLUMNS = [
    "time_local", "unix_time", "ip", "ln2_level", "ln2_level_display", "unit_code",
    "autofill_start", "autofill_stop", "autofill_timeout", "autofill_mode", "autofill_state",
    "valve_open", "alarm", "level_alarm", "timeout_alarm",
    "alarm1_setpoint", "alarm1_active", "alarm2_setpoint", "alarm2_active",
    "instrument_time", "status", "event",
]


def _ami_number(doc, key):
    try:
        value = float(doc.get(key))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _ami_int(doc, key):
    value = _ami_number(doc, key)
    return None if value is None else int(value)


def read_ami(cfg, timeout=5.0):
    """One reading of the AMI 1700 as a flat dict."""
    host = cfg["ip"] if cfg["http_port"] == 80 else "{}:{}".format(cfg["ip"], cfg["http_port"])
    with HTTP.open("http://{}/get_json.cgi".format(host), timeout=timeout) as response:
        doc = json.loads(response.read().decode("utf-8", "replace"))
    reading = {
        "ln2_level": _ami_number(doc, "LN2_Level"),
        "ln2_level_display": str(doc.get("LN2_Level_display", "")).strip(),
        "unit_code": _ami_int(doc, "LN2_Level_display_unit"),
        "ln2_enabled": _ami_int(doc, "LN2_Enabled"),
        "fill_channel": _ami_int(doc, "AutoFillDewar"),
        "autofill_start": _ami_number(doc, "AutoFillStart"),
        "autofill_stop": _ami_number(doc, "AutoFillStop"),
        "autofill_timeout": _ami_number(doc, "AutoFillTimeout"),
        "autofill_mode": _ami_int(doc, "AutoFillMode"),
        "autofill_state": _ami_int(doc, "AutoFillAnnunciator"),
        "valve_open": _ami_int(doc, "hw_Valve_open"),
        "alarm": _ami_int(doc, "AlarmAnnunciator"),
        "level_alarm": _ami_int(doc, "LN2_Level_Annunciator"),
        "timeout_alarm": _ami_int(doc, "LN2_Timeout_Annunciator"),
        "instrument_time": str(doc.get("SysDateTime", "")).strip(),
    }
    for n in (1, 2):
        reading["alarm{}_setpoint".format(n)] = _ami_number(doc, "LN2_Level_SetPoint{}_display".format(n))
        reading["alarm{}_active".format(n)] = _ami_int(doc, "LN2_Level_SetPoint{}_Annunciator".format(n))
        reading["alarm{}_sense".format(n)] = _ami_int(doc, "AlarmRelay{}ComparisonSense".format(n))
    if reading["ln2_level"] is None and reading["ln2_level_display"] not in AMI_SENSOR_ERRORS:
        raise ValueError("no LN2_Level in the instrument's reply")
    return reading


class AmiScpi:
    """One SCPI session on the AMI 1700's TCP port (used only to change the fill setpoints)."""

    def __init__(self, host, port, timeout=3.0):
        self.sock = socket.create_connection((host, port), timeout)
        self.buffer = b""
        self.sock.settimeout(0.5)
        try:                                   # discard a greeting, if the instrument sends one
            while self.sock.recv(4096):
                pass
        except socket.timeout:
            pass
        self.sock.settimeout(timeout)

    def command(self, text):
        """Send one command; return the reply line, or None if the instrument does not reply."""
        self.sock.sendall((text + "\n").encode("ascii"))
        deadline = time.monotonic() + 2.0
        while b"\n" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            self.sock.settimeout(remaining)
            try:
                chunk = self.sock.recv(4096)
            except socket.timeout:
                return None
            if not chunk:
                raise ConnectionError("AMI 1700 closed the connection")
            self.buffer += chunk
        line, self.buffer = self.buffer.split(b"\n", 1)
        reply = line.decode("ascii", "replace").strip()
        if re.match(r"^-\d+$", reply):
            code = int(reply)
            raise ValueError("instrument error {} ({}) for '{}'".format(code, AMI_ERRORS.get(code, "?"), text))
        return reply

    def close(self):
        self.sock.close()


def validate_fill(start_text, stop_text):
    try:
        start, stop = number(start_text), number(stop_text)
    except ValueError:
        raise ValueError("Enter numbers for both fill levels")
    if not 0 <= start < stop <= 100:
        raise ValueError("Use 0 <= fill start < fill stop <= 100 %")
    if any(not math.isclose(v * 10, round(v * 10), abs_tol=1e-6) for v in (start, stop)):
        raise ValueError("Use steps of 0.1 % for the fill levels")
    return start, stop


class AmiLog:
    """AMI 1700 CSV output; a new file every NEW_FILE_EVERY_S."""

    def __init__(self, folder, ip):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.ip = ip
        self.handle = self.writer = self.started = None

    def write(self, epoch, reading, status, event=""):
        if self.handle is None or epoch - self.started >= NEW_FILE_EVERY_S:
            self.close()
            path = self.folder / "ami1700_{}.csv".format(datetime.fromtimestamp(epoch).strftime("%Y-%m-%d_%H%M%S"))
            self.handle = open(str(path), "a", newline="")
            self.writer = csv.writer(self.handle)
            if self.handle.tell() == 0:
                self.writer.writerow(AMI_CSV_COLUMNS)
            self.started = epoch
        values = [datetime.fromtimestamp(epoch).isoformat(timespec="seconds"), "{:.3f}".format(epoch), self.ip]
        for key in AMI_CSV_COLUMNS[3:-2]:
            value = reading.get(key)
            values.append("" if value is None else value)
        self.writer.writerow(values + [status, event])
        self.handle.flush()

    def close(self):
        if self.handle is not None:
            self.handle.close()
            self.handle = None


class AmiPoller(threading.Thread):
    """Reads the AMI 1700 every poll_seconds (and on request) and carries out queued fill-setpoint changes."""

    def __init__(self, cfg, folder, out_queue, controls):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.out_queue = out_queue
        self.controls = controls
        self.wake = threading.Event()
        self.stop_event = threading.Event()
        self.log = AmiLog(folder, cfg["ip"])
        self.write_attempted = False
        self.mode_path = Path(folder).parent / AMI_MODE_FILE
        self.mode_state = self._load_mode()

    def stop(self):
        self.stop_event.set()
        self.wake.set()

    def poll(self, event=""):
        epoch = time.time()
        try:
            reading, status = read_ami(self.cfg), "ok"
        except Exception as error:
            reading, status = {}, "ERROR: {}: {}".format(type(error).__name__, error)
        if reading:
            note = self.supervise(reading)
            if note:
                event = (event + "; " if event else "") + note
                try:                       # show and log the levels as they are after the change
                    reading = read_ami(self.cfg)
                except Exception:
                    pass
        try:
            self.log.write(epoch, reading, status, event)
        except OSError as error:
            status = "LOG FILE WRITE FAILED: {}".format(error)
        self.out_queue.put(("reading", dict(reading, epoch=epoch, error="" if status == "ok" else status,
                                            mode_state=dict(self.mode_state))))

    # ---- Off / Fill / Auto --------------------------------------------------------------

    def _load_mode(self):
        try:
            state = json.loads(self.mode_path.read_text())
            return state if isinstance(state, dict) and state.get("mode") in ("off", "fill") else {}
        except (OSError, ValueError):
            return {}

    def _save_mode(self, state):
        self.mode_state = state
        try:
            if not state:
                if self.mode_path.exists():
                    self.mode_path.unlink()
                return
            partial = self.mode_path.with_name(self.mode_path.name + ".part")
            partial.write_text(json.dumps(state, indent=1))
            os.replace(str(partial), str(self.mode_path))
        except OSError as error:
            print("AMI 1700: could not save {}: {}".format(self.mode_path, error), file=sys.stderr)

    def _send(self, commands, request=None):
        session = AmiScpi(self.cfg["ip"], self.cfg["scpi_port"])
        try:
            for command in commands:
                if request is not None:
                    self.controls.check(request)
                self.write_attempted = True
                session.command(command)
        finally:
            session.close()

    def _read_back(self, test, what, seconds=8.0):
        deadline = time.monotonic() + seconds
        while True:
            time.sleep(1.0)
            check = read_ami(self.cfg)
            if test(check):
                return check
            if time.monotonic() >= deadline:
                raise ValueError("read-back does not show {} (fill start {:g} %, stop {:g} %, valve {})".format(
                    what, check["autofill_start"], check["autofill_stop"], "open" if check["valve_open"] else "closed"))

    @staticmethod
    def _ready(current):
        if current["unit_code"] != 0:
            raise ValueError("the instrument is not set to percent units")
        if current["fill_channel"] != 1:
            raise ValueError("autofill is not assigned to the nitrogen channel")
        if current["autofill_mode"] in AMI_FILL_MODES:
            raise ValueError("the instrument is in {}; select AUTOFILL on its front panel first".format(
                AMI_FILL_MODES[current["autofill_mode"]]))
        if current["autofill_start"] is None or current["autofill_stop"] is None:
            raise ValueError("the instrument did not report its fill levels")

    def set_mode(self, request):
        self.write_attempted = False
        self.controls.check(request)
        current = read_ami(self.cfg)
        self._ready(current)
        target = request["mode"]
        mode = self.mode_state.get("mode", "auto")
        start, stop, level = current["autofill_start"], current["autofill_stop"], current["ln2_level"]
        normal = self.mode_state.get("saved_start") if mode in ("off", "fill") else start

        if target == "auto":
            if mode == "auto" and start > 0:
                return "Already in Auto"
            if not normal or normal <= 0:
                raise ValueError("no earlier fill start level to return to; enter the fill levels and Apply")
            if normal >= stop:
                raise ValueError("the saved fill start ({:g} %) is not below the fill stop ({:g} %)".format(normal, stop))
            self._send(["CONF:FILL:B {:.1f}".format(normal)], request)
            self._save_mode({})
            self._read_back(lambda c: math.isclose(c["autofill_start"], normal, abs_tol=0.05), "the fill start back")
            return "Auto: fill start back to {:g} % (stop {:g} %)".format(normal, stop)

        if target == "off":
            if mode == "off" and start == 0:
                return "Already off"
            if not normal or normal <= 0:
                normal = None              # it was already 0 at the instrument; Auto will need levels entered
            self._save_mode({"mode": "off", "saved_start": normal, "since": time.time()})   # saved before sending
            self._send(["CONF:FILL:B 0.0"], request)
            check = self._read_back(lambda c: c["autofill_start"] == 0, "fill start 0 %")
            if check["valve_open"]:
                self._stop_running_fill(check)
            return "Off: autofill disabled (fill start 0 %){}".format(
                "; Auto returns to {:g} %".format(normal) if normal else "")

        if target == "fill":
            if mode == "fill":
                return "A fill is already under way"
            if current["autofill_state"] == 2 or current["timeout_alarm"]:
                raise ValueError("the fill-timeout alarm is active; clear it on the instrument first")
            if level is None or current["ln2_level_display"] in AMI_SENSOR_ERRORS:
                raise ValueError("no valid level reading")
            if level > stop - AMI_FILL_MIN_ROOM:
                raise ValueError("the level ({:.1f} %) is already within {:g} % of the fill stop ({:g} %)".format(
                    level, AMI_FILL_MIN_ROOM, stop))
            raised = math.floor((level + AMI_FILL_MARGIN) * 10) / 10
            self._save_mode({"mode": "fill", "saved_start": normal, "raised_start": raised, "since": time.time(),
                             "valve_seen_open": bool(current["valve_open"]), "return_to": mode})
            self._send(["CONF:FILL:B {:.1f}".format(raised)], request)
            self._read_back(lambda c: math.isclose(c["autofill_start"], raised, abs_tol=0.05), "the raised fill start")
            return "Fill: filling to {:g} %; the fill start returns to {} afterwards".format(
                stop, "{:g} %".format(normal) if mode == "auto" else "0 % (Off)")
        raise ValueError("unknown mode {!r}".format(target))

    def _stop_running_fill(self, current):
        """Off while the valve is open: lower the stop level below the present level until the valve closes."""
        stop, level = current["autofill_stop"], current["ln2_level"]
        lowered = math.floor((level - 0.5) * 10) / 10
        if lowered <= 0.1 or lowered >= stop:
            raise ValueError("fill start is 0 % but the valve is still open; close it at the instrument")
        self._send(["CONF:FILL:A {:.1f}".format(lowered)])
        try:
            self._read_back(lambda c: not c["valve_open"], "the valve closed", seconds=15.0)
        finally:
            self._send(["CONF:FILL:A {:.1f}".format(stop)])
        check = self._read_back(lambda c: math.isclose(c["autofill_stop"], stop, abs_tol=0.05), "the fill stop back")
        if check["valve_open"]:
            self._send(["CONF:FILL:A {:.1f}".format(lowered)])
            raise ValueError("the valve reopened; fill stop left at {:g} % to keep it closed".format(lowered))

    def supervise(self, reading):
        """Runs on every reading: finishes a Fill, and notices changes made at the instrument."""
        state = self.mode_state
        mode = state.get("mode")
        if mode is None or reading.get("autofill_start") is None:
            return ""
        start = reading["autofill_start"]
        if mode == "off":
            if start != 0:
                self._save_mode({})
                return "MODE: fill start changed at the instrument ({:g} %); now Auto".format(start)
            return ""
        # mode == "fill"
        if not math.isclose(start, state["raised_start"], abs_tol=0.05):
            self._save_mode({})
            return "MODE: fill start changed at the instrument ({:g} %); Fill abandoned".format(start)
        if reading["valve_open"] and not state.get("valve_seen_open"):
            state["valve_seen_open"] = True
            self._save_mode(state)
            return "MODE: Fill under way (valve open)"
        reason = None
        if state.get("valve_seen_open") and not reading["valve_open"]:
            reason = "Fill finished at {:.1f} %".format(reading["ln2_level"] or float("nan"))
        elif not state.get("valve_seen_open") and time.time() - state["since"] > AMI_FILL_START_WAIT_S:
            reason = "Fill: the valve did not open within {} s".format(AMI_FILL_START_WAIT_S)
        elif reading["autofill_mode"] in AMI_FILL_MODES:
            reason = "Fill: the instrument was switched to {}".format(AMI_FILL_MODES[reading["autofill_mode"]])
        elif reading["autofill_state"] == 2 or reading["timeout_alarm"]:
            reason = "Fill stopped by the instrument's FILL TIMEOUT"
        if reason is None:
            return ""
        back_to_off = state.get("return_to") == "off" or not state.get("saved_start")
        target = 0.0 if back_to_off else state["saved_start"]
        try:          # idempotent (sets a level), so it is simply tried again at the next reading if it fails
            self._send(["CONF:FILL:B {:.1f}".format(target)])
            self._read_back(lambda c: math.isclose(c["autofill_start"], target, abs_tol=0.05), "the fill start restored")
        except Exception as error:
            message = "{}; restoring the fill start to {:g} % failed ({}); trying again".format(reason, target, error)
            self.out_queue.put(("notice", {"error": True, "message": message}))
            return "MODE: " + message
        self._save_mode({"mode": "off", "saved_start": state.get("saved_start"), "since": time.time()}
                        if back_to_off else {})
        message = "{}; fill start back to {:g} % ({})".format(reason, target, "Off" if back_to_off else "Auto")
        self.out_queue.put(("notice", {"error": "TIMEOUT" in reason or "did not" in reason, "message": message,
                                       "mode_done": True}))
        print("AMI 1700: " + message, file=sys.stderr)
        return "MODE: " + message

    def apply(self, request):
        self.write_attempted = False
        self.controls.check(request)
        if self.mode_state.get("mode"):
            raise ValueError("switch the Mode to Auto before changing the fill levels")
        current = read_ami(self.cfg)
        if current["unit_code"] != 0:
            raise ValueError("the instrument is not set to percent units")
        if current["fill_channel"] != 1:
            raise ValueError("autofill is not assigned to the nitrogen channel")
        old_start, old_stop = current["autofill_start"], current["autofill_stop"]
        base_start, base_stop = request["baseline"]
        if not (math.isclose(old_start, base_start, abs_tol=0.005) and math.isclose(old_stop, base_stop, abs_tol=0.005)):
            raise ValueError("fill levels changed at the instrument; switch Control off/on to reload")
        start, stop = request["values"]
        # Keep start < stop after every single command
        steps = [("CONF:FILL:A {:.1f}".format(stop), not math.isclose(stop, old_stop, abs_tol=0.005)),
                 ("CONF:FILL:B {:.1f}".format(start), not math.isclose(start, old_start, abs_tol=0.005))]
        if stop < old_stop:
            steps.reverse()
        commands = [command for command, needed in steps if needed]
        if not commands:
            return "No changes to apply"
        session = AmiScpi(self.cfg["ip"], self.cfg["scpi_port"])
        try:
            for command in commands:
                self.controls.check(request)
                self.write_attempted = True
                session.command(command)
        finally:
            session.close()
        deadline = time.monotonic() + 8.0
        while True:            # read back; never repeat the commands
            time.sleep(1.0)
            check = read_ami(self.cfg)
            if (math.isclose(check["autofill_start"], start, abs_tol=0.05)
                    and math.isclose(check["autofill_stop"], stop, abs_tol=0.05)):
                return "Applied and read back: fill start {:g} %, stop {:g} %".format(start, stop)
            if time.monotonic() >= deadline:
                raise ValueError("read-back shows start {:g} %, stop {:g} % (requested {:g}, {:g})".format(
                    check["autofill_start"], check["autofill_stop"], start, stop))

    def run(self):
        next_poll = time.monotonic()
        try:
            while not self.stop_event.is_set():
                event = ""
                while not self.controls.requests.empty():
                    request = self.controls.requests.get_nowait()
                    is_mode = request.get("kind") == "mode"
                    try:
                        message, error = (self.set_mode(request) if is_mode else self.apply(request)), False
                    except Exception as exc:
                        outcome = "Change sent; read-back not confirmed" if self.write_attempted else "No change sent"
                        message, error = "{}: {}. Check the instrument before retrying.".format(outcome, exc), True
                    print("AMI 1700: " + message, file=sys.stderr)
                    event = ("MODE {}: {}".format(request["mode"], message) if is_mode else
                             "SET fill {} -> {}: {}".format(request["baseline"], request["values"], message))
                    self.out_queue.put(("notice", {"error": error, "message": message}))
                    next_poll = 0      # read back the result now
                self.controls.pending.clear()
                if time.monotonic() >= next_poll or self.wake.is_set():
                    self.wake.clear()
                    self.poll(event)
                    every = AMI_FILL_POLL_S if self.mode_state.get("mode") == "fill" else self.cfg["poll_seconds"]
                    next_poll = time.monotonic() + min(every, self.cfg["poll_seconds"])
                self.wake.wait(max(0.05, min(1.0, next_poll - time.monotonic())))
        finally:
            self.log.close()


# ==========================================================================
# AMC 527 GHz source: status and commands through the AWG server
# (rspalani/awg-dnp-server). Commands go to its command port (1234), exactly as
# awg_cmd.py sends them; the status comes from its read-only status port (1235),
# which answers the line "status" with one line of JSON. Status is read every
# AWG_POLL_S s and logged (awg_logs/) only when it changes.
# ==========================================================================

def awg_address_from_cmd_file(path=AWG_CMD_FILE):
    """(HOST, PORT) set in awg_cmd.py, or (None, None)."""
    try:
        text = Path(path).read_text()
    except OSError:
        return None, None
    host = re.search(r"""^HOST\s*=\s*['"]([^'"]+)['"]""", text, re.M)
    port = re.search(r"^PORT\s*=\s*(\d+)", text, re.M)
    return (host.group(1) if host else None), (int(port.group(1)) if port else None)


class AwgStatusClient:
    """One connection to the status port, kept open: "status" is sent again only after the
    previous reply, so the server (a MATLAB tcpserver, one client at a time) is not asked to
    take a new client every second. A connection that broke is reopened at the next read."""

    def __init__(self, host, port):
        self.host, self.port = host, port
        self.sock = None
        self.buf = b""
        self.asked = None              # time.monotonic() of the request not answered yet

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock, self.buf, self.asked = None, b"", None

    def waited(self):
        return 0.0 if self.asked is None else time.monotonic() - self.asked

    def read(self, wait=AWG_STATUS_WAIT_S):
        """The status as a dict, or None while the request is unanswered (server busy with a
        command). Raises OSError / ValueError, after closing, if the connection is broken."""
        try:
            if self.sock is None:
                self.sock = socket.create_connection((self.host, self.port), AWG_STATUS_TIMEOUT_S)
            if self.asked is None:
                self.sock.sendall(b"status\n")
                self.asked = time.monotonic()
            deadline = time.monotonic() + wait
            while b"\n" not in self.buf:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self.sock.settimeout(remaining)
                try:
                    chunk = self.sock.recv(4096)
                except socket.timeout:
                    return None
                if not chunk:
                    raise ConnectionError("the server closed the connection")
                self.buf += chunk
                if len(self.buf) > 65536:
                    raise ValueError("unexpected reply")
            line, self.buf = self.buf.split(b"\n", 1)
            self.asked = None
            status = json.loads(line.decode("utf-8", "replace").strip())
            if not isinstance(status, dict):
                raise ValueError("unexpected reply")
            return status
        except (OSError, ValueError):
            self.close()
            raise


def send_awg_command(host, port, command, timeout=10.0):
    """Sends one command line to the AWG server's command port (as awg_cmd.py does)."""
    with socket.create_connection((host, port), timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall((command + "\n").encode("ascii"))


def dnp_active_run():
    """The DNP run in progress (written by dnp_core.py, with a heartbeat), or None."""
    try:
        if time.time() - os.path.getmtime(DNP_ACTIVE_PATH) > DNP_ACTIVE_STALE_S:
            return None
        with open(DNP_ACTIVE_PATH) as handle:
            run = json.load(handle)
        return run if isinstance(run, dict) and run.get("run_id") else None
    except (OSError, ValueError):
        return None


def load_awg_power_cal(path=AWG_POWER_CAL):
    """[(drive V, power mW)] from awg_power_cal.txt, sorted; [] if not readable."""
    points = []
    try:
        for line in Path(path).read_text().splitlines():
            parts = line.split("#")[0].replace(",", " ").split()
            if len(parts) >= 2:
                try:
                    points.append((float(parts[0]) / 1000.0, float(parts[1])))
                except ValueError:
                    pass
    except OSError:
        return []
    return sorted(points)


def awg_power_mw(cal, volts):
    """Source power (mW) at drive volts, interpolated linearly in the calibration; None outside it."""
    if not cal or volts is None:
        return None
    for (v0, p0), (v1, p1) in zip(cal, cal[1:]):
        if v0 <= volts <= v1 and v1 > v0:
            return p0 + (p1 - p0) * (volts - v0) / (v1 - v0)
    return cal[-1][1] if abs(volts - cal[-1][0]) < 1e-9 else None


def awg_number(value):
    """A number from the status (lists, e.g. two frequencies, give their first); None if none."""
    if isinstance(value, list):
        value = value[0] if value else None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(value) else value


def awg_error_text(error):
    text = "{}: {}".format(type(error).__name__, error)
    for pattern, short in (("timed out", "no answer when connecting"),
                           ("refused", "connection refused"),
                           ("No route", "no route to the AWG PC"), ("unreachable", "network unreachable"),
                           ("closed the connection", "the server closed the connection"),
                           ("reset by peer", "the server reset the connection"),
                           ("Expecting", "unexpected reply"), ("JSON", "unexpected reply")):
        if pattern in text:
            return short
    return text[-60:]


class AwgLog:
    """awg_logs/awg_<date>.csv: one row per change of the status, and one per command sent
    from the monitor; a new file every NEW_FILE_EVERY_S."""

    def __init__(self, folder, host):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.host = host
        self.handle = self.writer = self.started = None

    def write(self, epoch, status, reachable, run, event=""):
        if self.handle is None or epoch - self.started >= NEW_FILE_EVERY_S:
            self.close()
            path = self.folder / "awg_{}.csv".format(datetime.fromtimestamp(epoch).strftime("%Y-%m-%d_%H%M%S"))
            self.handle = open(str(path), "a", newline="")
            self.writer = csv.writer(self.handle)
            if self.handle.tell() == 0:
                self.writer.writerow(AWG_CSV_COLUMNS)
            self.started = epoch
        status = status or {}

        def num(key):
            value = status.get(key)
            if isinstance(value, list):
                return " ".join("{:g}".format(v) for v in value if isinstance(v, (int, float)))
            return "" if value is None else value
        self.writer.writerow([datetime.fromtimestamp(epoch).isoformat(timespec="seconds"), "{:.3f}".format(epoch),
                              self.host, "yes" if reachable else "no", status.get("output", ""),
                              status.get("mode", ""), num("freq_ghz"), num("amp_v"), status.get("command", ""),
                              status.get("result", ""), status.get("since", ""), status.get("from", ""),
                              status.get("awg_link", ""),
                              run or "", event])
        self.handle.flush()

    def close(self):
        if self.handle is not None:
            self.handle.close()
            self.handle = None


def mark_awg_touched(command, who):
    """Tell a DNP run that the AWG was commanded from outside it: a run skips a cw identical to
    its last one only if this file is older than that cw (dnp_core.py)."""
    try:
        with open(AWG_TOUCHED_PATH, "w") as handle:
            handle.write("{} {} {}\n".format(datetime.now().isoformat(timespec="seconds"), who, command))
    except OSError as exc:
        print("AMC 527: could not write {} ({}); a DNP run may not re-send its cw after this '{}'".format(
            AWG_TOUCHED_PATH, exc, command), file=sys.stderr)


class AwgPoller(threading.Thread):
    """Reads the AWG server's status every AWG_POLL_S s, logs changes, and sends the commands
    queued by the panel (only while its Control is on; never retried)."""

    def __init__(self, cfg, folder, out_queue, controls):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.out_queue = out_queue
        self.controls = controls
        self.wake = threading.Event()
        self.stop_event = threading.Event()
        self.log = AwgLog(folder, "{}:{}".format(cfg["host"], cfg["status_port"]))
        self.client = AwgStatusClient(cfg["host"], cfg["status_port"])
        self.last_key = None
        self.last_ok = None            # time.time() of the last reply
        self.down_since = None         # time.time() of the first failure after the last reply

    def stop(self):
        self.stop_event.set()
        self.wake.set()

    def poll(self):
        """One reading: ("reading", {epoch, status (None if none this time), error, busy_s,
        down_since, run}). A change is logged; a failure only once it has lasted
        AWG_DOWN_AFTER_S, so one missed reply neither flickers nor fills the log."""
        epoch = time.time()
        run = dnp_active_run()
        run_text = "{} {}".format(run.get("kind", "?"), run.get("label", "?")) if run else ""
        status, error, busy = None, "", 0.0
        try:
            status = self.client.read()
            if status is None:
                busy = self.client.waited()
                if busy > AWG_BUSY_GIVE_UP_S:
                    self.client.close()
                    error = "no reply for {:.0f} s".format(busy)
        except (OSError, ValueError) as exc:
            error = awg_error_text(exc)
        if status is not None:
            self.last_ok, self.down_since = epoch, None
        elif error and self.down_since is None:
            self.down_since = epoch
        if status is not None:
            key = ("ok",) + tuple(json.dumps(status.get(k), sort_keys=True)
                                  for k in ("output", "mode", "freq_ghz", "amp_v", "command", "result", "since",
                                            "awg_link"))
        elif error and (self.last_ok is None or epoch - self.last_ok > AWG_DOWN_AFTER_S):
            key = ("error", error)
        else:
            key = self.last_key[:-1] if self.last_key else ("starting",)    # busy, or a single miss
        key += (run_text,)
        if key != self.last_key:
            try:
                self.log.write(epoch, status, key[0] != "error", run_text,
                               "status not readable: " + error if key[0] == "error" else "")
            except OSError as exc:
                print("AMC 527: could not write the log: {}".format(exc), file=sys.stderr)
            self.last_key = key
        self.out_queue.put(("reading", {"epoch": epoch, "status": status, "error": error, "busy_s": busy,
                                        "down_since": self.down_since, "run": run}))

    def send(self, request):
        epoch = time.time()
        try:
            self.controls.check(request)
            mark_awg_touched(request["command"], request.get("who", "?"))
            send_awg_command(self.cfg["host"], self.cfg["port"], request["command"])
            ok, message = True, "sent '{}'; waiting for the AWG server to report it".format(request["command"])
        except (OSError, ValueError) as exc:
            ok, message = False, "'{}' NOT sent: {}".format(request["command"], awg_error_text(exc)
                                                           if isinstance(exc, OSError) else exc)
        try:
            self.log.write(epoch, None, True, "", "monitor {} '{}' ({}){}".format(
                "sent" if ok else "could not send", request["command"], request.get("who", "?"),
                "" if ok else ": " + message))
        except OSError:
            pass
        self.out_queue.put(("sent", {"ok": ok, "message": message, "command": request["command"],
                                     "epoch": epoch}))

    def run(self):
        next_poll = 0.0
        try:
            while not self.stop_event.is_set():
                while True:
                    try:
                        request = self.controls.requests.get_nowait()
                    except queue.Empty:
                        break
                    self.send(request)
                    next_poll = 0.0
                self.controls.pending.clear()
                if time.monotonic() >= next_poll or self.wake.is_set():
                    self.wake.clear()
                    self.poll()
                    next_poll = time.monotonic() + AWG_POLL_S
                self.wake.wait(max(0.05, min(AWG_POLL_S, next_poll - time.monotonic())))
        finally:
            self.client.close()
            self.log.close()


# ==========================================================================
# Log housekeeping: gzip closed CSV files after COMPRESS_AFTER_DAYS, delete
# CSV files (plain or gzipped) older than DELETE_AFTER_DAYS. Age is the time
# of the file's last write. Only files that match the monitor's own log-name
# patterns, inside its own log folders, are ever touched.
# ==========================================================================

# ==========================================================================
# TopSpin temperature window (probe gas and shims channels, gas flow, chiller)
# ==========================================================================
#
# Read from the record file that TopSpin itself writes while recording is switched on in its
# temperature window: a CSV file in VT_RECORD_DIR, one line per interval. The header lines name
# the columns by TopSpin's parameter names (VTC_...), which the operator chooses in that window:
#     # Bruker VTU record file                                    #
#     #VTC_REG_TEMP_CH1,VTC_TARG_TEMP_CH1,VTC_ACT_POW_CH1,VTC_MEASURED_GASFLOW
#     #FORMAT,K,K,%,lph
#     26.Aug.2026 13:42:31,276.997,277.000,6.7,799
# Only the file is read. Nothing is sent to TopSpin or to the instrument, so nothing here can
# change a set point, a flow, or the chiller.

VT_RECORD_MARK = b"# Bruker VTU record file"
VT_CHUNK = 1 << 18
VT_RESTART_GAP_S = 120                     # no line for this long: recording was stopped and started again
VT_SCAN_RE = re.compile(rb"^(?:#(VTC_[^\r\n]*)|(\d{1,2}\.[A-Z][a-z]{2}\.\d{4} \d\d):(\d\d):(\d\d),)", re.M)
VT_PARAMETERS = {                          # channel 1 is the probe gas, channel 2 the shims
    "VTC_REG_TEMP_CH1": "probe_temp_K", "VTC_TARG_TEMP_CH1": "probe_target_K",
    "VTC_ACT_POW_CH1": "probe_heater_pct", "VTC_MAX_POW_CH1": "probe_heater_max_pct",
    "VTC_FULL_POW_CH1": "probe_heater_max_W",
    "VTC_REG_TEMP_CH2": "shim_temp_K", "VTC_TARG_TEMP_CH2": "shim_target_K",
    "VTC_ACT_POW_CH2": "shim_heater_pct", "VTC_MAX_POW_CH2": "shim_heater_max_pct",
    "VTC_FULL_POW_CH2": "shim_heater_max_W",
    "VTC_MEASURED_GASFLOW": "probe_gas_lph", "VTC_OPERATE_GASFLOW": "probe_gas_target_lph",
    "VTC_CHILL_ACT_STRENGTH": "chiller_code",
}
VT_CHILLER_MODES = {0: "Off", 1: "Weak", 2: "Medium", 3: "Strong"}
VT_MONTHS = {name: index + 1 for index, name in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}
VT_TIME_RE = re.compile(r"^(\d{1,2})\.([A-Z][a-z]{2})\.(\d{4}) (\d\d):(\d\d):(\d\d)$")


def vt_epoch(text):
    match = VT_TIME_RE.match(text)
    if not match or match.group(2) not in VT_MONTHS:
        raise ValueError("unexpected line in the record file: {!r}".format(text[:60]))
    day, month, year, hour, minute, second = match.groups()
    return time.mktime((int(year), VT_MONTHS[month], int(day), int(hour), int(minute), int(second), 0, 0, -1))


def vt_row(names, line):
    """One line of a record file as a reading; ValueError if it is not a complete data line."""
    fields = [field.strip() for field in line.split(",")]
    epoch = vt_epoch(fields[0])
    if len(fields) != len(names) + 1:
        raise ValueError("a line of the record file has {} values for {} columns".format(
            len(fields) - 1, len(names)))
    reading = {"epoch": epoch}
    for name, field in zip(names, fields[1:]):
        key = VT_PARAMETERS.get(name)
        if key is None:
            continue
        value = number_or_nan(field)
        if not math.isfinite(value) or (key.endswith("_temp_K") and value <= 0):
            value = None                   # 0.000 K: the sensor is not connected
        if value is not None and key.endswith("_pct") and not 0 <= value <= 100:
            raise ValueError("the record file's columns do not match its header ({} = {:g} %)".format(name, value))
        reading[key] = value
    code = reading.get("chiller_code")
    if code is not None:
        reading["chiller_code"] = int(code)
        reading["chiller_mode"] = VT_CHILLER_MODES.get(int(code), "code {}".format(int(code)))
    return reading


class VtRecordReader:
    """The newest line of the newest record file in the folder."""

    def __init__(self, folder):
        self.folder = folder
        self.is_record = {}          # (path, inode) -> whether the file starts like a record file
        self.path = self.inode = None     # the file followed
        self.scanned = 0             # how much of it was scanned, and what was found:
        self.names = None            # its columns
        self.restarted = None        # time of a restart of the recording after the header
        self.previous = self.hour = self.hour_epoch = None
        self.clock_back = False

    def newest(self):
        found = []
        with os.scandir(self.folder) as entries:
            for entry in entries:
                if entry.is_file():
                    stat = entry.stat()
                    found.append((stat.st_mtime, entry.path, stat.st_ino, stat.st_size))
        for _, path, inode, size in sorted(found, reverse=True):
            key = (path, inode)
            if key not in self.is_record:
                with open(path, "rb") as handle:
                    head = handle.read(4096)
                if len(head) < 512 and VT_RECORD_MARK not in head:
                    continue               # just created: look again next time
                self.is_record[key] = VT_RECORD_MARK in head
            if self.is_record[key]:
                return path, inode, size
        raise ValueError("no record file in {}".format(self.folder))

    def scan(self, handle, end):
        """Read what was added to the file: the column names, and whether the recording was
        interrupted after them. In small pieces with pauses, for files of 100 MB and more."""
        while self.scanned < end:
            handle.seek(self.scanned)
            block = handle.read(min(VT_CHUNK, end - self.scanned))
            block = block[:block.rfind(b"\n") + 1]
            if not block:
                raise ValueError("unexpected contents in {}".format(self.path))
            for match in VT_SCAN_RE.finditer(block):
                if match.group(1):
                    names = match.group(1).decode("ascii", "replace")
                    self.names = [name.strip() for name in names.split(",")]
                    self.restarted = self.previous = None
                    self.clock_back = False
                    continue
                hour, minute, second = match.group(2), int(match.group(3)), int(match.group(4))
                if hour != self.hour:
                    self.hour = hour
                    self.hour_epoch = vt_epoch(hour.decode("ascii") + ":00:00")
                epoch = self.hour_epoch + 60 * minute + second
                if self.previous is not None:
                    gap = epoch - self.previous
                    if gap < -3000:                   # end of daylight-saving time
                        self.clock_back = True
                    elif gap > VT_RESTART_GAP_S:
                        if self.clock_back and abs(gap - 3600) < VT_RESTART_GAP_S:
                            self.clock_back = False
                        else:
                            self.restarted = epoch
                self.previous = epoch
            self.scanned += len(block)
            if self.scanned < end:
                time.sleep(0.01)

    def read(self):
        path, inode, size = self.newest()
        if (path, inode) != (self.path, self.inode) or size < self.scanned:
            self.path, self.inode, self.scanned = path, inode, 0
            self.names = self.restarted = self.previous = self.hour = None
            self.clock_back = False
        with open(path, "rb") as handle:
            handle.seek(max(0, size - 8192))
            tail = handle.read(min(size, 8192))
            tail = tail[:tail.rfind(b"\n") + 1]       # without a half-written last line
            self.scan(handle, max(0, size - 8192) + len(tail))
        lines = tail.decode("ascii", "replace").splitlines()
        name = os.path.basename(path)
        if not self.names:
            raise ValueError("no column names in {}".format(name))
        if not lines or lines[-1].startswith("#"):
            raise ValueError("the record file {} has no values yet".format(name))
        reading = vt_row(self.names, lines[-1])
        if self.restarted is not None and time.time() - reading["epoch"] <= VT_STALE_AFTER_S:
            # TopSpin appends without writing the columns again, and they may have been changed
            raise ValueError("recording was restarted in {} ({}), so its columns are uncertain; record into a "
                             "new file".format(name, datetime.fromtimestamp(self.restarted).strftime("%d %b %H:%M")))
        return dict(reading, file=path)


class VtLog:
    """topspin_vt_logs/topspin_vt_<date>.csv; a new file every NEW_FILE_EVERY_S."""

    def __init__(self, folder):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.handle = self.writer = self.started = None

    def write(self, epoch, reading, status):
        if self.handle is None or epoch - self.started >= NEW_FILE_EVERY_S:
            self.close()
            path = self.folder / "topspin_vt_{}.csv".format(
                datetime.fromtimestamp(epoch).strftime("%Y-%m-%d_%H%M%S"))
            self.handle = open(str(path), "a", newline="")
            self.writer = csv.writer(self.handle)
            if self.handle.tell() == 0:
                self.writer.writerow(VT_CSV_COLUMNS)
            self.started = epoch
        values = ["" if reading.get(key) is None else reading[key] for key in VT_KEYS]
        self.writer.writerow([datetime.fromtimestamp(epoch).isoformat(timespec="seconds"),
                              "{:.3f}".format(epoch)] + values + [status])
        self.handle.flush()

    def close(self):
        if self.handle is not None:
            self.handle.close()
            self.handle = None


class VtPoller(threading.Thread):
    """Reads the temperature window's values every poll_seconds and logs each new reading once.
    Runs apart from the MAS and Lake Shore loggers, so a slow or missing source cannot delay them."""

    def __init__(self, cfg, folder, out_queue, read=None):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.out_queue = out_queue
        self.read = read or VtRecordReader(cfg["record_dir"] or VT_RECORD_DIR).read
        self.log = VtLog(folder)
        self.stop_event = threading.Event()
        self.last_epoch = None
        self.last_error_logged = None

    def stop(self):
        self.stop_event.set()

    def poll(self):
        now = time.time()
        reading, error = {}, ""
        try:
            reading = self.read()
            if now - reading["epoch"] > VT_STALE_AFTER_S:
                error = "TopSpin is not recording (last value {}); start the recording in its temperature " \
                        "window".format(datetime.fromtimestamp(reading["epoch"]).strftime("%Y-%m-%d %H:%M"))
        except Exception as exc:              # a missing file, network, or parse error
            error = "{}: {}".format(type(exc).__name__, exc)
        log_error = ""
        try:
            if error:
                if self.last_error_logged is None or now - self.last_error_logged >= VT_ERROR_LOG_EVERY_S:
                    self.log.write(now, {}, "ERROR: " + error)
                    self.last_error_logged = now
            else:
                self.last_error_logged = None
                if reading["epoch"] != self.last_epoch:
                    self.log.write(reading["epoch"], reading, "ok")
                    self.last_epoch = reading["epoch"]
        except OSError as exc:
            log_error = str(exc)
        self.out_queue.put(dict(reading, error=error, log_error=log_error))

    def run(self):
        try:
            while not self.stop_event.is_set():
                self.poll()
                self.stop_event.wait(self.cfg["poll_seconds"])
        finally:
            self.log.close()


LOG_FILE_PATTERNS = (
    (MAS_LOG_SUBDIR + "/*", re.compile(r"^[A-Za-z0-9_.-]+_\d{4}-\d\d-\d\d_\d{6}\.csv(\.gz)?$")),
    (LS_LOG_SUBDIR, re.compile(r"^lakeshore336_\d{8}T\d{6}_\d{6}Z(_fast)?\.csv(\.gz)?$")),
    (AMI_LOG_SUBDIR, re.compile(r"^ami1700_\d{4}-\d\d-\d\d_\d{6}\.csv(\.gz)?$")),
    (AWG_LOG_SUBDIR, re.compile(r"^awg_\d{4}-\d\d-\d\d_\d{6}\.csv(\.gz)?$")),
    (VT_LOG_SUBDIR, re.compile(r"^topspin_vt_\d{4}-\d\d-\d\d_\d{6}\.csv(\.gz)?$")),
)


def log_files(base_dir):
    base = Path(base_dir)
    for folder_glob, pattern in LOG_FILE_PATTERNS:
        for folder in base.glob(folder_glob):
            if not folder.is_dir() or folder.is_symlink():
                continue
            for path in folder.iterdir():
                if pattern.match(path.name) and path.is_file() and not path.is_symlink():
                    yield path


def gzip_file(path):
    """Compress path to path.gz, verify the copy byte for byte (CRC and length), keep its time stamp, remove path."""
    target = path.with_name(path.name + ".gz")
    partial = path.with_name(path.name + ".gz.part")
    if target.exists():
        return 0
    stat = path.stat()
    crc, size = 0, 0
    with open(str(path), "rb") as source, gzip.open(str(partial), "wb", compresslevel=6) as sink:
        for block in iter(lambda: source.read(1 << 20), b""):
            crc, size = zlib.crc32(block, crc), size + len(block)
            sink.write(block)
    check_crc, check_size = 0, 0
    with gzip.open(str(partial), "rb") as check:
        for block in iter(lambda: check.read(1 << 20), b""):
            check_crc, check_size = zlib.crc32(block, check_crc), check_size + len(block)
    if (check_crc, check_size) != (crc, size) or path.stat().st_mtime != stat.st_mtime:
        partial.unlink()           # changed while compressing, or a bad copy: leave the original alone
        raise OSError("verification failed for {}".format(path))
    os.utime(str(partial), (stat.st_atime, stat.st_mtime))
    os.replace(str(partial), str(target))
    path.unlink()
    return stat.st_size - target.stat().st_size


def housekeeping(base_dir, now=None):
    """One pass. Returns a dict of counts (and prints problems; never raises)."""
    now = time.time() if now is None else now
    summary = {"compressed": 0, "deleted": 0, "freed_bytes": 0, "errors": 0}
    for leftover in Path(base_dir).glob("*/**/*.gz.part"):    # interrupted earlier runs
        try:
            if now - leftover.stat().st_mtime > 86400:
                leftover.unlink()
        except OSError:
            pass
    for path in sorted(log_files(base_dir)):
        try:
            age_days = (now - path.stat().st_mtime) / 86400
            if age_days > DELETE_AFTER_DAYS:
                size = path.stat().st_size
                path.unlink()
                summary["deleted"] += 1
                summary["freed_bytes"] += size
            elif path.suffix == ".csv" and age_days > COMPRESS_AFTER_DAYS:
                summary["freed_bytes"] += gzip_file(path)
                summary["compressed"] += 1
        except OSError as error:
            summary["errors"] += 1
            print("Housekeeping: {}: {}".format(path, error), file=sys.stderr)
    return summary


class Housekeeper(threading.Thread):
    """Runs housekeeping() HOUSEKEEPING_FIRST_S after start-up and then every HOUSEKEEPING_EVERY_S."""

    def __init__(self, base_dir):
        super().__init__(daemon=True)
        self.base_dir = base_dir
        self.stop_event = threading.Event()

    def stop(self):
        self.stop_event.set()

    def run(self):
        delay = HOUSEKEEPING_FIRST_S
        while not self.stop_event.wait(delay):
            delay = HOUSEKEEPING_EVERY_S
            started = time.time()
            summary = housekeeping(self.base_dir)
            line = "{} housekeeping: {} compressed, {} deleted (older than {} days), {:.1f} MB freed, {} errors, {:.1f} s".format(
                datetime.now().isoformat(timespec="seconds"), summary["compressed"], summary["deleted"],
                DELETE_AFTER_DAYS, summary["freed_bytes"] / 1e6, summary["errors"], time.time() - started)
            print(line, file=sys.stderr)
            if summary["compressed"] or summary["deleted"] or summary["errors"]:
                try:
                    with open(str(Path(self.base_dir) / "housekeeping.log"), "a") as handle:
                        handle.write(line + "\n")
                except OSError:
                    pass


# ==========================================================================
# Tk widgets
# ==========================================================================

# ==========================================================================
# Dark mode (the same code is in dnp_monitor.py and dnp_logviewer.py)
#
# Colours stay written as the light-mode values everywhere else. In dark
# mode every Tk colour option is translated on its way to Tk (one hook in
# tkinter's option handling), with separate tables for backgrounds and
# for text, so a colour used as a banner background and as text colour
# (INK) gets a suitable dark-mode value in each role. Switching walks the
# existing widgets once; matplotlib figures are recoloured the same way.
# The choice is remembered in THEME_FILE, shared by both programs.
# ==========================================================================

THEME_FILE = Path.home() / ".dnp_monitor_theme"
THEME = {"dark": False}

_DARK_BG = {          # light background -> dark background
    "#f4f7fb": "#1b222c",   # panels
    "#ffffff": "#0f141a",   # white boxes, plot areas, entries
    "white": "#0f141a",
    "#e8edf3": "#2a323d",   # disabled fields and buttons
    "#d9d9d9": "#2b333e",   # Tk default
    "#ececec": "#3a4552",   # Tk default active
    "#e4ebf4": "#36414e",
    "#dcecf8": "#1f3a52",   # Apply, when there is something to apply
    "#ffe3a3": "#5a4512",   # edited, not yet applied
    "#fff4d6": "#4a3d1a",   # "Loading" box
    "#26364a": "#0b1118",   # dark banners and bars
    "#7b8794": "#55606d",   # selected while locked
}
_DARK_FG = {          # light-mode text colour -> dark-mode text colour
    "#000000": "#d6dde6",
    "black": "#d6dde6",
    "#26364a": "#dfe6ee",   # INK
    "#526277": "#9aabbd",   # MUTED
    "#b42318": "#ff7b72",   # errors
    "#16714b": "#4cc38a",   # OK
    "#a3adb8": "#5d6773",   # disabled
    "#a3a3a3": "#5e6874",   # Tk default disabled
    "#a3aab3": "#5f6975",
    "#b26a00": "#f0a93b",
    "#5b2a86": "#b88cf0",   # MAS controller colours
    "#1b7a3e": "#4cc77f",
    "#8a5a00": "#e0a63a",
    "#0f7f8c": "#33c1d1",   # LN2
    "#0072b2": "#4aa8ff",   # bearing
    "#d55e00": "#ff8c42",   # drive
    "#a0356f": "#f07ab8",   # TopSpin temperature
}
_DARK_PLOT = {        # matplotlib colours
    "#ffffff": "#0f141a",
    "#000000": "#c9d1d9",
    "#b0b0b0": "#6e7681",   # grid
    "#cccccc": "#444c56",   # legend frame
    "#26364a": "#dfe6ee",
    "#526277": "#9aabbd",
    "#b42318": "#ff7b72",
    "#5b2a86": "#b88cf0",
    "#1b7a3e": "#4cc77f",
    "#8a5a00": "#e0a63a",
    "#0f7f8c": "#33c1d1",
    "#0072b2": "#4aa8ff",
    "#d55e00": "#ff8c42",
    "#a0356f": "#f07ab8",
    "#56b4e9": "#8fd0ff",   # viewer: bearing sense
    "#6b7480": "#9aa4b0",   # viewer: greys and olives
    "#a3aab3": "#6c7580",
    "#7d7a1c": "#c2be5a",
    "#b5b15a": "#8a8640",
}
_DARK_SELECT = {      # 'selectcolor': the fill of a selected segment button (INK in light mode)
    "#26364a": "#3a6ea5",
    "#7b8794": "#55606d",
    "#ffffff": "#0f141a",
    "#f4f7fb": "#1b222c",   # image check boxes (no indicator) take the panel colour
    "#d9d9d9": "#2b333e",
}
_LIGHT_SELECT = {dark: light for light, dark in _DARK_SELECT.items()}
_LIGHT_BG = {dark: light for light, dark in _DARK_BG.items() if light != "white"}
_LIGHT_FG = {dark: light for light, dark in _DARK_FG.items() if light != "black"}
_LIGHT_PLOT = {dark: light for light, dark in _DARK_PLOT.items()}
_BG_OPTIONS = ("background", "bg", "activebackground", "highlightbackground", "selectcolor",
               "disabledbackground", "readonlybackground", "troughcolor", "selectbackground")
_FG_OPTIONS = ("foreground", "fg", "activeforeground", "disabledforeground", "insertbackground",
               "highlightcolor", "selectforeground")
_BG_SET, _FG_SET = set(_BG_OPTIONS), set(_FG_OPTIONS)


def _brightness(hex_color):
    try:
        r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    except (ValueError, IndexError):
        return None
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def _dark_value(name, hex_color, widget_class=""):
    """Dark-mode value of one colour option: from the tables, or else, for colours the program never
    sets itself (the desktop's own defaults, e.g. KDE's #232627 text on #eff0f1), by brightness."""
    if name == "selectcolor":
        new = _DARK_SELECT.get(hex_color)
    elif name in _BG_SET:
        new = _DARK_BG.get(hex_color)
    else:
        new = _DARK_FG.get(hex_color)
    if new is not None:
        return new
    level = _brightness(hex_color)
    if level is None:
        return None
    if widget_class == "Scrollbar" and name in ("background", "activebackground") and level > 0.6:
        return "#4a5563" if name == "background" else "#5c6878"
    if name == "troughcolor" and level > 0.6:
        return "#161c24"
    if name == "selectcolor" and level > 0.75:
        return "#0f141a"
    if name in _BG_SET and level > 0.75:
        return "#2b333e"
    if name == "disabledforeground" and level < 0.3:
        return "#6b7480"
    if name in _FG_SET and name != "disabledforeground" and level < 0.35:
        return "#d6dde6"
    return None


def _translate(widget, options):
    if not isinstance(options, dict):
        return options
    out = {}
    for key, value in options.items():
        name = key.rstrip("_")
        if name == "bg":
            name = "background"
        elif name == "fg":
            name = "foreground"
        if isinstance(value, str) and value and (name in _BG_SET or name in _FG_SET):
            new = _dark_value(name, _hex(widget, value))
            if new is not None:
                value = new
        out[key] = value
    return out


_tk_options = tk.Misc._options


def _themed_options(self, cnf, kw=None):
    if THEME["dark"]:
        root = self._root()
        cnf, kw = _translate(root, cnf), _translate(root, kw)
    return _tk_options(self, cnf, kw)


tk.Misc._options = _themed_options


def theme_color(color, role="fg"):
    """A light-mode colour as it should be shown now (role: 'fg', 'bg' or 'plot')."""
    if not THEME["dark"]:
        return color
    table = {"fg": _DARK_FG, "bg": _DARK_BG, "plot": _DARK_PLOT}[role]
    return table.get(color.lower(), color)


def _hex(widget, value):
    value = str(value).strip().lower()
    if not value or value.startswith("#") and len(value) == 7:
        return value
    try:
        r, g, b = widget.winfo_rgb(value)
    except tk.TclError:
        return value
    return "#{:02x}{:02x}{:02x}".format(r >> 8, g >> 8, b >> 8)


_ORIGINAL_COLORS = {}   # (widget path, option) -> (light-mode value, the dark value put in its place)


def recolor_widgets(root, dark):
    """Translate the colour options of every existing widget (bypassing the hook). Going back to
    light restores the values saved on the way to dark. Toolbar icons: recolor_toolbar()."""
    bg_table, fg_table = _LIGHT_BG, _LIGHT_FG
    select_table = _LIGHT_SELECT
    stack = [root]
    while stack:
        widget = stack.pop()
        stack.extend(widget.winfo_children())
        try:
            available = widget.configure()
        except tk.TclError:
            continue
        if not available:
            continue
        for name in _BG_OPTIONS + _FG_OPTIONS:
            if name not in available or name in ("bg", "fg"):
                continue
            try:
                value = _hex(widget, widget.cget(name))
            except tk.TclError:
                continue
            key = (widget._w, name)
            if dark:
                new = _dark_value(name, value, widget.winfo_class())
                if new is not None:
                    _ORIGINAL_COLORS[key] = (value, new)
            else:
                original, applied = _ORIGINAL_COLORS.pop(key, (None, None))
                if original is not None and value == applied:
                    new = original
                else:          # set while dark through the hook: undo the table translation
                    table = select_table if name == "selectcolor" else bg_table if name in _BG_SET else fg_table
                    new = table.get(value)
            if new is not None:
                try:
                    widget.tk.call(widget._w, "configure", "-" + name, new)
                except tk.TclError:
                    pass


_TOOLBAR_ICONS = {}     # toolbar button -> (light image, light select image, light-on-dark image, dimmed one)


def recolor_toolbar(toolbar, dark):
    """Light toolbar icons on the dark toolbar, made from matplotlib's own PNG icons. Tk draws a
    disabled icon with a light checkerboard, so in dark mode Back/Forward are never disabled: with
    nothing to go back or forward to they show a dimmed icon instead (and a click does nothing)."""
    import base64
    import io
    import matplotlib
    import matplotlib.image as mimage
    names = {item[0]: item[2] for item in toolbar.toolitems if item[0] is not None and item[2]}
    names = {text: os.path.splitext(os.path.basename(str(name)))[0] for text, name in names.items()}
    folder = os.path.join(matplotlib.get_data_path(), "images")
    surface = np.array([0x2b, 0x33, 0x3e]) / 255.0            # the dark toolbar colour
    for text, button in getattr(toolbar, "_buttons", {}).items():
        key = str(button)
        if key not in _TOOLBAR_ICONS:
            try:
                light = str(button.cget("image"))
                light_select = str(button.cget("selectimage")) if "selectimage" in button.configure() else ""
                width = int(button.tk.call("image", "width", light))
                pixels = None
                for suffix in ("", "_large"):     # the smallest icon file at least as large as the button image
                    path = os.path.join(folder, names[text] + suffix + ".png")
                    if os.path.exists(path):
                        pixels = mimage.imread(path)
                        if pixels.shape[1] >= width:
                            break
                rows = (np.arange(width) * pixels.shape[0] / width).astype(int)
                cols = (np.arange(width) * pixels.shape[1] / width).astype(int)
                pixels = np.array(pixels[rows][:, cols], dtype=float)
                alpha = pixels[..., 3:4] if pixels.shape[2] == 4 else np.ones(pixels.shape[:2] + (1,))
                made = []
                for brightness in (0.85, 0.3):                           # normal, dimmed
                    ink = brightness * (1 - pixels[..., :3]) + 0.1       # black -> light grey
                    flat = ink * alpha + surface * (1 - alpha)
                    buffer = io.BytesIO()
                    mimage.imsave(buffer, np.clip(flat, 0, 1), format="png")
                    made.append(tk.PhotoImage(master=toolbar, format="png",
                                              data=base64.b64encode(buffer.getvalue()).decode("ascii")))
            except Exception:
                continue
            _TOOLBAR_ICONS[key] = (light, light_select, made[0], made[1])
        light, light_select, dark_image, _dim = _TOOLBAR_ICONS[key]
        try:
            if dark:
                button.configure(image=dark_image)
                if light_select:
                    button.configure(selectimage=dark_image)
            else:
                button.configure(image=light)
                if light_select:
                    button.configure(selectimage=light_select)
        except tk.TclError:
            pass
    if not hasattr(toolbar, "_theme_history"):
        original = toolbar.set_history_buttons

        def set_history_buttons():
            original()
            if not THEME["dark"]:
                return
            for text in ("Back", "Forward"):
                button = getattr(toolbar, "_buttons", {}).get(text)
                icons = _TOOLBAR_ICONS.get(str(button))
                if button is None or icons is None:
                    continue
                usable = str(button.cget("state")) != "disabled"
                button.configure(state="normal", image=icons[2] if usable else icons[3])
                button._theme_usable = usable
        toolbar._theme_history = original
        toolbar.set_history_buttons = set_history_buttons
    if dark:
        toolbar.set_history_buttons()
    else:
        toolbar._theme_history()


def recolor_figure(figure, dark):
    """Translate the colours of every artist in a matplotlib figure; also sets the colours of future ticks."""
    from matplotlib.colors import to_hex, to_rgba
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.text import Text
    table = _DARK_PLOT if dark else _LIGHT_PLOT

    def mapped(color):
        try:
            rgba = to_rgba(color)
        except (TypeError, ValueError):
            return color
        new = table.get(to_hex(rgba, keep_alpha=False))
        return color if new is None else to_rgba(new, rgba[3])

    figure.set_facecolor(mapped(figure.get_facecolor()))
    for artist in figure.findobj():
        if isinstance(artist, Text):
            artist.set_color(mapped(artist.get_color()))
        elif isinstance(artist, Line2D):
            artist.set_color(mapped(artist.get_color()))
            artist.set_markerfacecolor(mapped(artist.get_markerfacecolor()))
            artist.set_markeredgecolor(mapped(artist.get_markeredgecolor()))
        elif isinstance(artist, Patch):
            artist.set_facecolor(mapped(artist.get_facecolor()))
            artist.set_edgecolor(mapped(artist.get_edgecolor()))
    ink = "#c9d1d9" if dark else "#000000"
    for ax in figure.axes:
        ax.tick_params(axis="both", which="both", colors=ink, grid_color="#6e7681" if dark else "#b0b0b0")


def load_theme():
    try:
        return THEME_FILE.read_text().strip() == "dark"
    except OSError:
        return False


def save_theme(dark):
    try:
        THEME_FILE.write_text("dark\n" if dark else "light\n")
    except OSError:
        pass


CHECKBOX_IMAGES = []


def paint_checkbox_images(empty, ticked, size=24):
    border = "#c9d4e2" if THEME["dark"] else INK
    for image, fill in ((empty, "#0f141a" if THEME["dark"] else "white"), (ticked, OK_GREEN)):
        image.put(border, to=(0, 0, size, size))
        image.put(fill, to=(2, 2, size - 2, size - 2))
    # Tick mark: two thick strokes
    for (x0, y0), (x1, y1) in (((5, 12), (10, 17)), ((10, 17), (19, 6))):
        steps = 40
        for k in range(steps + 1):
            x = round(x0 + (x1 - x0) * k / steps)
            y = round(y0 + (y1 - y0) * k / steps)
            ticked.put("white", to=(x - 1, y - 1, x + 2, y + 2))


def make_checkbox_images(master, size=24):
    """A clear square check box (empty / ticked), drawn as images so it looks the same everywhere."""
    empty = tk.PhotoImage(master=master, width=size, height=size)
    ticked = tk.PhotoImage(master=master, width=size, height=size)
    paint_checkbox_images(empty, ticked, size)
    CHECKBOX_IMAGES.append((empty, ticked, size))
    return empty, ticked


class Field:
    """A Tk entry with the small interface the Lake Shore control code expects."""

    def __init__(self, parent, width, on_activity, on_change=None, on_submit=None):
        self.value = tk.StringVar(master=parent)
        self.entry = tk.Entry(parent, textvariable=self.value, width=width, font=(UI_FONT, 12),
                              relief="solid", borderwidth=1, justify="right",
                              disabledbackground=DISABLED_BG, disabledforeground=MUTED)
        self.active = True
        if on_change is not None:
            self.value.trace_add("write", lambda *a: on_change(self.text))
        self.entry.bind("<KeyPress>", lambda event: on_activity())
        self.entry.bind("<Button-1>", lambda event: on_activity())
        self.entry.bind("<Control-a>", self._select_all)
        if on_submit is not None:
            self.entry.bind("<Return>", lambda event: on_submit(self.text))

    @property
    def text(self):
        return self.value.get()

    def _select_all(self, event):
        self.entry.select_range(0, "end")
        self.entry.icursor("end")
        return "break"

    def set_val(self, value):
        value = str(value)
        if self.text != value:
            self.value.set(value)

    def set_active(self, active):
        if self.active != active:
            self.active = active
            self.entry.configure(state="normal" if active else "disabled",
                                 background="white" if active else DISABLED_BG)

    def set_changed(self, changed):
        """Amber background while the field holds an edit that has not been applied."""
        if self.active:
            background = PENDING_BG if changed else "white"
            if self.entry.cget("background") != background:
                self.entry.configure(background=background)


# ==========================================================================
# Plot area with toolbar and "Follow live"
# ==========================================================================

class PlotCanvas:
    """
    A matplotlib figure in a Tk frame, with the zoom/pan toolbar and a
    "Follow live" switch. Turning it off (or zooming/panning with the toolbar)
    freezes the axis limits; it switches itself back on FOLLOW_RESUME_S after
    the last such action.
    """

    def __init__(self, app, parent, nrows, ncols, margins, width_ratios=None, figsize=(8, 3)):
        self.app = app
        self.nrows, self.ncols = nrows, ncols
        self.margins = margins          # pixels: left, right, top, bottom, gap_x, gap_y
        self.frame = tk.Frame(parent, bg="white")
        self.figure = Figure(figsize=figsize, dpi=100, facecolor="white")
        self.grid = GridSpec(nrows, ncols, figure=self.figure, width_ratios=width_ratios)
        self.axes = [self.figure.add_subplot(self.grid[r, c]) for r in range(nrows) for c in range(ncols)]
        for ax in self.axes:
            ax.grid(True, alpha=0.3)
            ax.tick_params(labelsize=8)
            locator = mdates.AutoDateLocator(minticks=3, maxticks=6, tz=LOCAL_TZ)
            ax.xaxis.set_major_locator(locator)
            ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(
                locator, tz=LOCAL_TZ, zero_formats=["", "%Y", "%b", "%d %b", "%H:%M", "%H:%M"],
                offset_formats=["", "%Y", "%b %Y", "%d %b %Y", "%d %b %Y", "%d %b %Y"]))
            ax.xaxis.get_offset_text().set_x(0.5)          # date centred under the plot,
            ax.xaxis.get_offset_text().set_horizontalalignment("center")   # not under the last tick
            ax.ticklabel_format(axis="y", useOffset=False, style="plain")
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.frame)

        bar = tk.Frame(self.frame, bg=PANEL_BG)
        bar.pack(side="bottom", fill="x")
        self.bar = bar
        self.trace_vars = OrderedDict()
        self.trace_names = {}
        self.traces_back_at = None
        self.hold_var = None            # "Hold view" checkbox (only where add_trace_toggles asks for it)
        self.hold_until = None
        self.hold_banner = None
        # Pack the right-hand items first so the toolbar's coordinate readout cannot squeeze them
        self.follow = tk.BooleanVar(master=self.frame, value=True)
        tk.Checkbutton(bar, text="Follow live", variable=self.follow, command=self._follow_clicked,
                       bg=PANEL_BG, font=(UI_FONT, 10, "bold")).pack(side="right", padx=(4, 8))
        self.resume_label = tk.Label(bar, text="", fg=ERROR_RED, bg=PANEL_BG, font=(UI_FONT, 9))
        self.resume_label.pack(side="right")
        self.resume_at = None
        try:
            self.toolbar = NavigationToolbar2Tk(self.canvas, bar, pack_toolbar=False)
        except TypeError:  # matplotlib < 3.3
            self.toolbar = NavigationToolbar2Tk(self.canvas, bar)
        self.toolbar.update()
        self.toolbar.pack(side="left", fill="x", expand=True)

        self.canvas.get_tk_widget().pack(side="top", fill="both", expand=True)
        self.canvas.mpl_connect("resize_event", self._apply_margins)
        self.canvas.mpl_connect("button_press_event", self._pressed)
        self._apply_margins()

    @property
    def follow_live(self):
        return bool(self.follow.get())

    def pause(self):
        self.follow.set(False)
        self.resume_at = time.monotonic() + FOLLOW_RESUME_S

    def _follow_clicked(self):
        if self.follow.get():
            self.resume_at = None
            self.resume_label.configure(text="")
            self.app.request_redraw()
        else:
            self.pause()

    def _pressed(self, event):
        mode = getattr(self.toolbar, "mode", "")
        if getattr(mode, "value", mode):      # zoom or pan tool active
            self.pause()

    def add_trace_toggles(self, items, hold_minutes=None):
        """
        Checkboxes on the toolbar row that hide traces; after TRACE_HIDE_S they all come back by themselves.
        With hold_minutes, a "Hold view" checkbox keeps the choice for that long instead, with a banner
        over the plots (time left, Release) so nobody at the screen misses that traces are hidden.
        """
        box = tk.Frame(self.bar, bg=PANEL_BG)
        box.pack(side="right", padx=(0, 8), before=self.toolbar)
        self.trace_label = tk.Label(box, text="Show:", width=13, anchor="e", fg=MUTED, bg=PANEL_BG, font=(UI_FONT, 9))
        self.trace_label.pack(side="left", padx=(0, 2))
        for key, text, color in items:
            var = tk.BooleanVar(master=box, value=True)
            tk.Checkbutton(box, text=text, variable=var, command=self._traces_changed, fg=color, activeforeground=color,
                           bg=PANEL_BG, activebackground=PANEL_BG, font=(UI_FONT, 9, "bold"), padx=0, pady=0,
                           highlightthickness=0, cursor="hand2").pack(side="left")
            self.trace_vars[key] = var
            self.trace_names[key] = text
        if hold_minutes:
            self.hold_s = hold_minutes * 60.0
            self.hold_var = tk.BooleanVar(master=box, value=False)
            tk.Checkbutton(box, text="Hold view", variable=self.hold_var, command=self._hold_clicked,
                           fg=PENDING_DARK, activeforeground=PENDING_DARK, bg=PANEL_BG, activebackground=PANEL_BG,
                           font=(UI_FONT, 9, "bold"), padx=0, pady=0, highlightthickness=0,
                           cursor="hand2").pack(side="left", padx=(12, 0))
            # The banner is laid over the top margin of the plots (their small titles), so showing it
            # moves nothing. It is a later sibling of the canvas, so it stays on top of it.
            banner = tk.Frame(self.frame, bg=HOLD_BG, padx=8)
            self.hold_text = tk.Label(banner, text="", anchor="w", fg="white", bg=HOLD_BG, font=(UI_FONT, 10, "bold"))
            self.hold_text.pack(side="left", fill="x", expand=True)
            tk.Button(banner, text="Release", command=self.release_hold, font=(UI_FONT, 9, "bold"), fg=INK,
                      bg="white", activebackground="white", padx=8, pady=0, highlightthickness=0,
                      cursor="hand2").pack(side="right", pady=2)
            self.hold_banner = banner

    @property
    def held(self):
        return self.hold_until is not None

    def trace_shown(self, key):
        var = self.trace_vars.get(key)
        return True if var is None else bool(var.get())

    def _traces_changed(self):
        hidden = any(not var.get() for var in self.trace_vars.values())
        if self.held:
            self.traces_back_at = None          # the hold decides when they come back
            self._update_hold_banner()
        else:
            self.traces_back_at = time.monotonic() + TRACE_HIDE_S if hidden else None
        if not hidden or self.held:
            self.trace_label.configure(text="Show:", fg=MUTED)
        self.app.request_redraw()

    def _hold_clicked(self):
        if self.hold_var.get():
            self.hold_until = time.monotonic() + self.hold_s
            self.traces_back_at = None
            self.trace_label.configure(text="Show:", fg=MUTED)
            self._update_hold_banner()
            self.hold_banner.place(in_=self.canvas.get_tk_widget(), x=0, y=0, relwidth=1.0, height=26)
        else:
            self.release_hold()

    def release_hold(self):
        """End the hold (Release button, unticking Hold view, or the time is up): all traces come back."""
        self.hold_until = None
        if self.hold_var is not None:
            self.hold_var.set(False)
        if self.hold_banner is not None:
            self.hold_banner.place_forget()
        self.traces_back_at = None
        for var in self.trace_vars.values():
            var.set(True)
        self.trace_label.configure(text="Show:", fg=MUTED)
        self.app.request_redraw()

    def _update_hold_banner(self):
        left = max(0.0, self.hold_until - time.monotonic())
        when = "{} min left".format(int(math.ceil(left / 60))) if left >= 60 else "{} s left".format(int(math.ceil(left)))
        hidden = [self.trace_names[key] for key, var in self.trace_vars.items() if not var.get()]
        what = "hidden: " + ", ".join(hidden) if hidden else "all traces shown"
        text = "VIEW HELD   {}   ({})".format(when, what)
        if self.hold_text.cget("text") != text:
            self.hold_text.configure(text=text)

    def tick(self):
        if self.hold_until is not None:
            if time.monotonic() >= self.hold_until:
                self.release_hold()
            else:
                self._update_hold_banner()
        if self.traces_back_at is not None:
            left = self.traces_back_at - time.monotonic()
            if left <= 0:
                self.traces_back_at = None
                for var in self.trace_vars.values():
                    var.set(True)
                self.trace_label.configure(text="Show:", fg=MUTED)
                self.app.request_redraw()
            else:
                self.trace_label.configure(text="back in {} s".format(int(math.ceil(left))), fg=ERROR_RED)
        if self.resume_at is None:
            return
        remaining = self.resume_at - time.monotonic()
        if remaining <= 0:
            self.resume_at = None
            self.follow.set(True)
            self.resume_label.configure(text="")
            self.app.request_redraw()
        else:
            self.resume_label.configure(text="Live view resumes in {} s".format(int(math.ceil(remaining))))

    def _apply_margins(self, event=None):
        width, height = self.figure.get_size_inches() * self.figure.dpi
        left, right, top, bottom, gap_x, gap_y = self.margins
        axes_width = (width - left - right - gap_x * (self.ncols - 1)) / self.ncols
        axes_height = (height - top - bottom - gap_y * (self.nrows - 1)) / self.nrows
        if axes_width < 50 or axes_height < 40:
            return
        self.figure.subplots_adjust(left=left / width, right=1 - right / width,
                                    top=1 - top / height, bottom=bottom / height,
                                    wspace=gap_x / axes_width, hspace=gap_y / axes_height)
        # The y label of the left-hand plots sits at a fixed distance from the window edge, so wide
        # tick labels (spin rates of 100000 Hz) cannot push it out of the window.
        for index, ax in enumerate(self.axes):
            if index % self.ncols == 0:
                ax_width = ax.get_position().width * width       # in pixels (the columns may differ in width)
                ax.yaxis.set_label_coords(-(ax.get_position().x0 * width - YLABEL_EDGE_PX) / ax_width, 0.5)


# ==========================================================================
# MAS panel (one per controller)
# ==========================================================================

class MasPanel:

    def __init__(self, app, parent, name, cfg):
        self.app = app
        self.name = name
        self.cfg = cfg
        self.color = cfg["color"]
        self.folder = Path(app.args.base_dir) / MAS_LOG_SUBDIR / name
        self.queue = queue.Queue()
        self.data = deque()
        self.latest = None
        self.last_valid_epoch = None
        self.log_error = ""

        self.frame = tk.Frame(parent, relief="groove", borderwidth=2, bg=PANEL_BG)

        # Every label has a fixed size (characters/lines) so nothing moves when values change.
        # Labels whose text can grow get width=1 and stretch to the panel width (long text is clipped).
        banner = tk.Frame(self.frame, bg=self.color, padx=10, pady=4)
        banner.pack(fill="x")
        tk.Label(banner, text="MAS:  " + name, font=(UI_FONT, 15, "bold"), fg="white",
                 bg=self.color).pack(side="left")
        # The address is a link to the controller's own Bruker web page (opens in the web browser)
        link = tk.Label(banner, text=cfg["ip"], font=(UI_FONT, 10, "underline"), fg="white", bg=self.color,
                        cursor="hand2")
        link.pack(side="left", padx=(14, 0))
        link.bind("<Button-1>", lambda event: open_in_browser("http://{}/".format(self.cfg["ip"])))
        self.banner_detail = tk.Label(banner, font=(UI_FONT, 9), fg="white", bg=self.color, anchor="e", width=1,
                                      text="log folder: {}".format(self.folder))
        self.banner_detail.pack(side="right", fill="x", expand=True, padx=(12, 0))

        readout = tk.Frame(self.frame, padx=8, pady=4, bg=PANEL_BG)
        readout.pack(fill="x")

        # The frame's highlight ring turns red on a controller fault (always 3 px, so nothing moves)
        box = tk.Frame(readout, relief="groove", borderwidth=2, padx=8, bg="white",
                       highlightthickness=3, highlightbackground="white", highlightcolor="white")
        box.pack(side="left", fill="y")
        self.spin_box = box
        tk.Label(box, text="Spin rate", font=(UI_FONT, 11), bg="white").pack(anchor="e")
        self.spin_label = tk.Label(box, text="---", width=10, anchor="e", bg="white", fg=self.color,
                                   font=(UI_FONT, 33, "bold"))
        self.spin_label.pack()
        # Spin-rate RMSD about the mean over each window in RMSD_WINDOWS_S, in one short line
        self.rmsd_label = tk.Label(box, text="RMSD ---", anchor="e", bg="white", fg=MUTED,
                                   font=(UI_FONT, 11), width=1)
        self.rmsd_label.pack(fill="x")
        self.fault_label = tk.Label(box, text="", anchor="e", bg="white", fg=ERROR_RED,
                                    font=(UI_FONT, 11, "bold"), width=1)
        self.fault_label.pack(fill="x")

        pressures = tk.Frame(readout, relief="groove", borderwidth=2, padx=8, bg="white")
        pressures.pack(side="left", fill="y", padx=(6, 0))
        self.pressure_labels = {}
        layout = ((0, "bearing_mbar", "Bearing (mbar)", (UI_FONT, 10), (UI_FONT, 22, "bold"), 6),
                  (1, "drive_mbar", "Drive (mbar)", (UI_FONT, 10), (UI_FONT, 22, "bold"), 6),
                  (0, "bearing_sense_mbar", "Bearing sense (mbar)", (UI_FONT, 9), (UI_FONT, 12, "bold"), 6),
                  (1, "frame_cooling", "Frame cooling (mbar)", (UI_FONT, 9), (UI_FONT, 12, "bold"), 14))
        for index, (column, key, title, title_font, value_font, width) in enumerate(layout):
            row = 2 * (index // 2)
            pad = (0, 0) if column == 0 else (16, 0)
            tk.Label(pressures, text=title, font=title_font, fg=INK if row == 0 else MUTED, bg="white",
                     anchor="e").grid(row=row, column=column, sticky="ew", padx=pad, pady=(2 if row else 0, 0))
            value = tk.Label(pressures, text="---", width=width, anchor="e", bg="white", fg=INK, font=value_font)
            value.grid(row=row + 1, column=column, sticky="ew", padx=pad)
            self.pressure_labels[key] = value
        for column in (0, 1):
            pressures.columnconfigure(column, uniform="pressure", minsize=120)
        # Gas supply: main and tank pressure (Service > Diagnosis Informations; needs service_user)
        supply = tk.Frame(readout, relief="groove", borderwidth=2, padx=8, bg="white")
        supply.pack(side="left", fill="y", padx=(6, 0))
        for row, key, title, title_font, value_font in (
                (0, "main_mbar", "Main (mbar)", (UI_FONT, 10), (UI_FONT, 22, "bold")),
                (2, "tank_mbar", "Tank (mbar)", (UI_FONT, 9), (UI_FONT, 12, "bold"))):
            tk.Label(supply, text=title, font=title_font, fg=INK if row == 0 else MUTED, bg="white",
                     anchor="e").grid(row=row, column=0, sticky="ew", pady=(2 if row else 0, 0))
            value = tk.Label(supply, text="---", width=6, anchor="e", bg="white", fg=INK, font=value_font)
            value.grid(row=row + 1, column=0, sticky="ew")
            self.pressure_labels[key] = value
        supply.columnconfigure(0, minsize=100)

        self.status_label = tk.Label(self.frame, text="Waiting for the first reading ...", anchor="w",
                                     font=(UI_FONT, 10), padx=8, bg=PANEL_BG, width=1)
        self.status_label.pack(fill="x")

        self.plot = PlotCanvas(app, self.frame, 1, 2, margins=(80, 26, 22, 38, 68, 0),
                               width_ratios=[3, 2], figsize=(8, 2.6))
        self.plot.frame.pack(fill="both", expand=True)
        self.ax_long, self.ax_short = self.plot.axes
        self.line_long, = self.ax_long.plot([], [], color=self.color, linewidth=1)
        self.line_short, = self.ax_short.plot([], [], color=self.color, linewidth=1)
        self.ax_long.set_title("Spin rate, past 24 h", fontsize=10, fontweight="bold", color=self.color, loc="left")
        self.ax_short.set_title("Past 30 min", fontsize=10, fontweight="bold", color=self.color, loc="left")
        self.ax_long.set_ylabel("Spin rate (Hz)", fontsize=9)

        history, foreign = load_mas_history(self.folder, name, time.time() - LONG_SPAN_S)
        if history:
            times = to_plot_times([t for t, _ in history])
            previous = None
            for (epoch, spin), plot_time in zip(history, times):
                if previous is not None and epoch - previous > MAS_GAP_S:
                    self.data.append((previous + 0.001, to_plot_time(previous + 0.001), NAN))
                self.data.append((epoch, plot_time, spin))
                previous = epoch
            # Break the line between the saved history and this run
            self.data.append((previous + 0.001, to_plot_time(previous + 0.001), NAN))
        n_valid = sum(1 for _, s in history if not math.isnan(s))
        self.history_note = ("24 h history at start-up: {} readings".format(n_valid) if n_valid
                             else "no 24 h history at start-up")
        if foreign:
            self.history_note += " (WARNING: skipped {} rows of another controller)".format(foreign)
        self.banner_detail.configure(text=self.history_note)

        self.poller = MasPoller(name, cfg, self.folder, self.queue)
        self.poller.start()
        print("MAS: logging {} ({}) into {}{}".format(
            name, cfg["host"], self.folder, "" if cfg["read_pressures"] else " (pressures off)"), file=sys.stderr)

    def stop(self):
        self.poller.stop()

    # ---- periodic -------------------------------------------------------------

    def tick(self):
        got_new = False
        while True:
            try:
                kind, _, payload = self.queue.get_nowait()
            except queue.Empty:
                break
            if kind == "reading":
                self._add(payload)
                got_new = True
            elif kind == "file":
                self.log_error = ""
                log_name = Path(payload).name
                if log_name.startswith(self.name + "_"):
                    log_name = log_name[len(self.name) + 1:]
                self.banner_detail.configure(text="log: {}    {}".format(log_name, self.history_note))
            elif kind == "log_error":
                self.log_error = payload
        self._update_readout()
        return got_new

    def _add(self, reading):
        spin = reading["spin_hz"] if reading["spin_hz"] is not None else NAN
        epoch = reading["epoch"]
        self.data.append((epoch, to_plot_time(epoch), spin))
        while self.data and self.data[0][0] < epoch - LONG_SPAN_S:
            self.data.popleft()
        if reading["error"] and (self.latest is None or not self.latest["error"]):
            print("MAS {} {}: {}".format(self.name, datetime.fromtimestamp(epoch).isoformat(timespec="seconds"),
                                         reading["error"]), file=sys.stderr)
        self.latest = reading
        if not reading["error"]:
            self.last_valid_epoch = epoch

    def _update_readout(self):
        now = time.time()
        latest = self.latest
        fresh = self.last_valid_epoch is not None and now - self.last_valid_epoch <= MAS_STALE_AFTER_S
        fault = ""
        if fresh and latest is not None and not latest["error"]:
            # Only the controller's own error message counts as a fault. The Manual Rotation
            # "Rotation state" reads Error/Pending during normal manual-mode spinning, so it is ignored.
            if latest.get("status_error"):
                fault = latest["status"] or "controller error"
            self.spin_label.configure(text="{:,.0f} Hz".format(latest["spin_hz"]),
                                      fg="#9aa5b1" if fault else self.color)
        elif latest is None:
            self.spin_label.configure(text="---", fg="#888888")
        else:
            self.spin_label.configure(text="NO DATA", fg="#888888")
            fault = "not reachable"
        if self.fault_label.cget("text") != fault:
            self.fault_label.configure(text=fault)
            self.spin_box.configure(highlightbackground=ERROR_RED if fault else "white",
                                    highlightcolor=ERROR_RED if fault else "white")

        current = latest if (fresh and latest is not None) else {}
        for key in ("bearing_mbar", "drive_mbar", "bearing_sense_mbar"):
            value = current.get(key)
            self.pressure_labels[key].configure(text="---" if value is None else "{:.0f}".format(value))
        frame_state, frame_set = current.get("frame_cooling"), current.get("frame_cooling_set_mbar")
        if frame_state:
            frame = frame_state + ("" if frame_set is None else " \u00b7 set {:.0f}".format(frame_set))
        else:
            frame = "---"
        self.pressure_labels["frame_cooling"].configure(text=frame)
        for key in SUPPLY_KEYS:
            value = current.get(key)
            low = key == "main_mbar" and value is not None and value < MAIN_PRESSURE_MIN_MBAR
            self.pressure_labels[key].configure(text="---" if value is None else "{:.0f}".format(value),
                                                fg=ERROR_RED if low else INK)
        pressure_error = (latest or {}).get("pressure_error", "") if fresh else ""
        supply_error = (latest or {}).get("supply_error", "") if fresh else ""

        parts = []
        for window in RMSD_WINDOWS_S:
            rmsd, n, mean = rmsd_about_mean(self.data, now, window)
            title = "{} s".format(window) if window < 60 else "{:g} min".format(window / 60)
            parts.append("{} {}".format(title, "---" if rmsd is None else "{:.1f}".format(rmsd)))
        self.rmsd_label.configure(text="RMSD  " + "  \u00b7  ".join(parts) + " Hz")

        if self.log_error:
            self.status_label.configure(text="MAS LOG FILE WRITE FAILED: " + self.log_error, fg=ERROR_RED)
            return
        if latest is None:
            return
        stamp = datetime.fromtimestamp(latest["epoch"]).strftime("%H:%M:%S")
        if latest["error"]:
            self.status_label.configure(fg=ERROR_RED, text="{}  Controller not reachable: {}".format(
                stamp, latest["error"][:110]))
            return
        if pressure_error:
            self.status_label.configure(fg=ERROR_RED, text="{}  Pressures unavailable: {}".format(
                stamp, pressure_error[:110]))
            return
        if supply_error:
            self.status_label.configure(fg=ERROR_RED, text="{}  Main/tank pressure unavailable: {}".format(
                stamp, supply_error[:100]))
            return
        main = latest.get("main_mbar")
        if main is not None and main < MAIN_PRESSURE_MIN_MBAR:
            self.status_label.configure(fg=ERROR_RED, text="{}  Main (supply) pressure {:.0f} mbar is below {} mbar:"
                                        " the MAS3 stops below this. Check the wall air supply.".format(
                                            stamp, main, MAIN_PRESSURE_MIN_MBAR))
            return
        parts = ["{}  {}".format(stamp, latest["status"] or "(no status text)")]
        if latest["signal_pct"] is not None:
            note = " - " + latest["signal_note"] if latest["signal_note"] else ""
            parts.append("Signal {:g}%{}".format(latest["signal_pct"], note))
        if latest["gain"] is not None:
            parts.append("Gain {}".format(latest["gain"]))
        self.status_label.configure(fg="black", text="   |   ".join(parts))

    def update_plots(self, long, short, now):
        follow = self.plot.follow_live
        for do, ax, line, span, max_points in ((long, self.ax_long, self.line_long, LONG_SPAN_S, LONG_MAX_POINTS),
                                               (short, self.ax_short, self.line_short, SHORT_SPAN_S, None)):
            if not do:
                continue
            epochs, xs, ys = recent_columns(self.data, now - span, 3)
            keep, left, right = visible_limits(epochs, now, span)
            x, y = xs[keep], ys[keep]
            if max_points:
                x, y = envelope(x, y, max_points)
            line.set_data(x, y)
            if follow:
                ax.set_xlim(left, right)
                set_y_limits(ax, y, 2.0, floor=0.0)


# ==========================================================================
# AMI 1700 panel (readout box beside the Lake Shore temperatures, and a
# small control row for the autofill start/stop levels)
# ==========================================================================

AMI_COLOR = "#0f7f8c"


LINK_BLUE = "#1d5fbf"


def open_in_browser(url):
    """webbrowser.open can wait for the browser on some systems: start it from a thread."""
    import webbrowser
    threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()


class AmiPanel:

    def __init__(self, app, readouts, column, control_parent):
        self.app = app
        self.cfg = app.args.ami
        self.controls = ControlState()
        self.queue = queue.Queue()
        self.latest = None
        self.baseline = None
        self.awaiting = False
        self.refill = True
        self.syncing = False
        self._editable = None
        self._can_apply = None
        self.mode_awaiting = None
        self._mode_styles = {}
        self.stale_after = 2.5 * self.cfg["poll_seconds"]

        # Readout box (same row as the bearing and drive temperatures)
        box = tk.Frame(readouts, relief="groove", borderwidth=2, padx=8, pady=1, bg="white")
        box.grid(row=0, column=column, sticky="nsew", padx=(10, 0))
        tk.Label(box, text="LN2 level, every {:g} s".format(self.cfg["poll_seconds"]),
                 font=(UI_FONT, 11), bg="white").pack(anchor="e")
        self.big = tk.Label(box, text="---", anchor="e", font=(UI_FONT, 24, "bold"), fg=AMI_COLOR, bg="white", width=8)
        self.big.pack(fill="x")
        self.lines = []
        for _ in range(3):
            label = tk.Label(box, text="", anchor="e", font=(UI_FONT, 9), fg=MUTED, bg="white", width=1)
            label.pack(fill="x")
            self.lines.append(label)

        # Controls, in the Lake Shore panel's side column
        frame = tk.LabelFrame(control_parent, text=" LN2 autofill (AMI 1700) ", font=(UI_FONT, 10, "bold"),
                              fg=INK, bg=PANEL_BG, padx=6, pady=2)
        frame.pack(fill="x")
        # The address is a link to the AMI web page: M-AUTOFILL / M-OPEN/CLOSE can only be switched there.
        line = tk.Frame(frame, bg=PANEL_BG)
        line.pack(fill="x")
        link = tk.Label(line, text=self.cfg["ip"], font=(UI_FONT, 9, "underline"), fg=LINK_BLUE,
                        bg=PANEL_BG, cursor="hand2")
        link.pack(side="left")
        link.bind("<Button-1>", lambda event: self.open_web_page())
        tk.Label(line, text=" web page: autofill mode", font=(UI_FONT, 9), fg=MUTED, bg=PANEL_BG).pack(side="left")
        row = tk.Frame(frame, bg=PANEL_BG)
        row.pack(fill="x", pady=(2, 0))
        self.box_images = make_checkbox_images(frame)
        self.control_var = tk.BooleanVar(master=frame, value=False)
        self.control_toggle = tk.Checkbutton(
            row, text="  Control", variable=self.control_var, command=self.toggle_control,
            image=self.box_images[0], selectimage=self.box_images[1], compound="left", indicatoron=False,
            font=(UI_FONT, 12, "bold"), fg=INK, bg=PANEL_BG, activebackground=PANEL_BG, activeforeground=INK,
            selectcolor=PANEL_BG, relief="flat", offrelief="flat", overrelief="flat", borderwidth=0,
            highlightthickness=0, cursor="hand2")
        self.control_toggle.pack(side="left")
        self.lock_label = tk.Label(row, text="Locked", font=(UI_FONT, 10), fg=MUTED, bg=PANEL_BG, width=12, anchor="w")
        self.lock_label.pack(side="left", padx=(8, 0))
        row = tk.Frame(frame, bg=PANEL_BG)
        row.pack(fill="x", pady=(4, 1))
        self.fields = {}
        for index, (key, title) in enumerate((("start", "Fill start %"), ("stop", "stop %"))):
            tk.Label(row, text=title, font=(UI_FONT, 9), fg=MUTED, bg=PANEL_BG).pack(
                side="left", padx=(0 if index == 0 else 8, 3))
            field = Field(row, 5, on_activity=self.field_activity, on_change=lambda text: self.field_activity())
            field.set_active(False)
            field.entry.pack(side="left")
            self.fields[key] = field
        self.apply_button = tk.Button(row, text="Apply", font=(UI_FONT, 10, "bold"), width=5, state="disabled",
                                      bg=DISABLED_BG, command=self.apply)
        self.apply_button.pack(side="right")
        row = tk.Frame(frame, bg=PANEL_BG)
        row.pack(fill="x", pady=(1, 0))
        tk.Label(row, text="Mode", font=(UI_FONT, 9), fg=MUTED, bg=PANEL_BG).pack(side="left", padx=(0, 4))
        segment = tk.Frame(row, bg=PANEL_BG)
        segment.pack(side="left")
        self.mode_var = tk.StringVar(master=frame, value="")
        self.mode_buttons = []
        for key, text in AMI_MODES:
            radio = tk.Radiobutton(segment, text=text, variable=self.mode_var, value=key, indicatoron=False, width=4,
                                   font=(UI_FONT, 9, "bold"), fg=ERROR_RED if key == "off" else INK,
                                   selectcolor=LOCKED_SELECTED, bg=DISABLED_BG, state="disabled",
                                   highlightthickness=2, highlightbackground=PANEL_BG, highlightcolor=INK,
                                   command=self.mode_clicked, cursor="hand2")
            radio.pack(side="left", padx=(0, 1))
            self.mode_buttons.append((key, radio))
        self.note = tk.Label(frame, text="Control off · values update every {:g} s · locks after {} s without edits".format(
            self.cfg["poll_seconds"], CONTROL_IDLE_SECONDS), anchor="nw", font=(UI_FONT, 9), fg=MUTED, bg=PANEL_BG,
            width=1, wraplength=290, justify="left", height=3)
        self.note.pack(fill="x", pady=(2, 0))

        self.poller = AmiPoller(self.cfg, Path(app.args.base_dir) / AMI_LOG_SUBDIR, self.queue, self.controls)
        self.poller.start()
        print("AMI 1700: logging {} every {:g} s into {}".format(
            self.cfg["ip"], self.cfg["poll_seconds"], Path(app.args.base_dir) / AMI_LOG_SUBDIR), file=sys.stderr)

    def stop(self):
        self.controls.set_enabled(False)
        self.poller.stop()

    # ---- periodic -------------------------------------------------------------------

    def tick(self):
        while True:
            try:
                kind, payload = self.queue.get_nowait()
            except queue.Empty:
                break
            if kind == "reading":
                self.latest = payload
            elif kind == "notice":
                if payload.get("mode_done"):          # the end of a Fill, reported by the poller
                    self.message(payload["message"], payload["error"])
                    continue
                self.awaiting = False
                self.mode_awaiting = None
                self.refill = True
                self.message(payload["message"], payload["error"])
        self.expire()
        self.refresh_controls()
        self.update_readout()

    def fresh(self):
        latest = self.latest
        return latest is not None and not latest["error"] and time.time() - latest["epoch"] <= self.stale_after

    def update_readout(self):
        latest = self.latest
        if latest is None:
            self.big.configure(text="---", fg="#888888")
            texts = ("connecting to {}".format(self.cfg["ip"]), "", "")
            colors = (MUTED, MUTED, MUTED)
        elif not self.fresh():
            self.big.configure(text="NO DATA", fg="#888888")
            error = latest["error"]          # full text is in the CSV; show a short reason
            for pattern, short in (("timed out", "timed out"), ("refused", "connection refused"),
                                   ("No route", "no route to host"), ("unreachable", "network unreachable"),
                                   ("JSON", "unexpected reply"), ("Expecting", "unexpected reply")):
                if pattern in error:
                    error = short
                    break
            else:
                error = error[-32:] if error else "no reading for {:.0f} s".format(time.time() - latest["epoch"])
            texts = ("not reachable", error, "")
            colors = (ERROR_RED, ERROR_RED, MUTED)
        else:
            unit = "%" if latest["unit_code"] == 0 else ""
            shown = latest["ln2_level_display"]
            if shown in AMI_SENSOR_ERRORS:
                self.big.configure(text=shown, fg=ERROR_RED)
                level_text = AMI_SENSOR_ERRORS[shown]
            elif shown[:1] in "<>" and shown:
                self.big.configure(text="{} {}".format(shown, unit), fg=AMI_COLOR)
                level_text = "reading {:.1f} {}".format(latest["ln2_level"], unit)
            else:
                self.big.configure(text="{:.1f} {}".format(latest["ln2_level"], unit), fg=AMI_COLOR)
                level_text = ""
            fill = "fill {:g} to {:g} {}".format(latest["autofill_start"], latest["autofill_stop"], unit) \
                if latest["autofill_start"] is not None else "fill levels ?"
            mode, _why = self.shown_mode()
            saved = (latest.get("mode_state") or {}).get("saved_start")
            if mode == "off":
                fill = "autofill OFF" + (" (Auto: {:g} to {:g} {})".format(saved, latest["autofill_stop"], unit)
                                         if saved else "")
            elif mode == "fill":
                then_off = (latest.get("mode_state") or {}).get("return_to") == "off" or not saved
                fill = "FILL to {:g} {}, then {}".format(
                    latest["autofill_stop"], unit, "Off" if then_off else "Auto ({:g} {})".format(saved, unit))
            state = AMI_FILL_MODES.get(latest["autofill_mode"]) or AMI_FILL_STATES.get(latest["autofill_state"], "?")
            valve = "valve open" if latest["valve_open"] else "valve closed"
            alarms = []
            for n in (1, 2):
                if latest.get("alarm{}_active".format(n)):
                    sign = ">=" if latest.get("alarm{}_sense".format(n)) else "<="
                    alarms.append("ALARM level {} {:g} {}".format(sign, latest["alarm{}_setpoint".format(n)], unit))
            if latest["timeout_alarm"]:
                alarms.append("FILL TIMEOUT")
            stamp = datetime.fromtimestamp(latest["epoch"]).strftime("%H:%M:%S")
            texts = ("   ".join(t for t in (level_text, fill) if t), "{} · {}".format(state, valve),
                     " · ".join(alarms) if alarms else "updated " + stamp)
            colors = (MUTED, ERROR_RED if latest["autofill_state"] == 2 else MUTED, ERROR_RED if alarms else MUTED)
            if latest["unit_code"] != 0:
                texts = (texts[0], texts[1], "instrument not in % units; control off")
                colors = (MUTED, colors[1], ERROR_RED)
        for label, text, color in zip(self.lines, texts, colors):
            label.configure(text=text, fg=color)

    # ---- control ---------------------------------------------------------------------

    def message(self, text, error=False):
        self.note.configure(text=text, fg=ERROR_RED if error else MUTED)

    def field_activity(self):
        if not self.syncing:
            self.controls.touch()

    def open_web_page(self):
        url = "http://{}/".format(self.cfg["ip"])
        open_in_browser(url)
        self.message("opening {} in the web browser (autofill mode M-AUTOFILL / M-OPEN/CLOSE is set there)".format(url))

    def toggle_control(self):
        enabled = bool(self.control_var.get())
        self.controls.set_enabled(enabled)
        self.refill = True
        if enabled:
            self.poller.wake.set()       # fresh values before editing
        self.refresh_controls()
        self.message("Control on · edit the fill levels and Apply, or click a Mode (acts at once)" if enabled
                     else "Control off · unapplied edits discarded")

    def expire(self):
        if self.controls.enabled and self.controls.remaining() <= 0:
            self.controls.set_enabled(False)
            self.control_var.set(False)
            self.refill = True
            self.message("Control locked after {} seconds without edits".format(CONTROL_IDLE_SECONDS))
        label = "Locks in {} s".format(math.ceil(self.controls.remaining())) if self.controls.enabled else "Locked"
        if self.lock_label.cget("text") != label:
            self.lock_label.configure(text=label)

    def shown_mode(self):
        """(mode key or None, reason when None) as it stands at the instrument and in the monitor's mode file."""
        latest = self.latest
        if not self.fresh():
            return None, "no fresh reading"
        if latest["autofill_mode"] in AMI_FILL_MODES:
            return None, "instrument in {}; Mode needs AUTOFILL on its front panel".format(
                AMI_FILL_MODES[latest["autofill_mode"]])
        if latest["autofill_start"] is None:
            return None, "fill levels not reported"
        state = latest.get("mode_state") or {}
        if state.get("mode") == "fill":
            return "fill", ""
        if state.get("mode") == "off" or latest["autofill_start"] == 0:
            return "off", ""
        return "auto", ""

    def mode_clicked(self):
        target = self.mode_var.get()
        mode, why = self.shown_mode()
        try:
            if not self.controls.enabled or self.awaiting or self.mode_awaiting:
                raise ValueError("Enable Control and wait for any pending change")
            if mode is None:
                raise ValueError(why)
            if target == mode:
                return
            self.controls.touch()
            self.controls.submit({"kind": "mode", "mode": target})
            self.mode_awaiting = target
            self.poller.wake.set()
            self.message("{}: sending and reading back ...".format(dict(AMI_MODES)[target]))
        except ValueError as exc:
            self.message(str(exc), error=True)
        self.refresh_controls()

    def style_mode_buttons(self, mode, editable):
        """Live mode: solid fill (grey while locked); a mode being sent: amber."""
        selected = self.mode_awaiting or mode
        if self.mode_var.get() != (selected or ""):
            self.mode_var.set(selected or "")
        for key, radio in self.mode_buttons:
            is_selected = key == selected
            fill = PENDING_DARK if self.mode_awaiting else (INK if editable else LOCKED_SELECTED)
            style = {
                "state": "normal" if editable else "disabled",
                "selectcolor": fill,
                "fg": "white" if is_selected else (ERROR_RED if key == "off" else INK),
                "activeforeground": "white" if is_selected else (ERROR_RED if key == "off" else INK),
                "disabledforeground": "#f2f4f7" if is_selected else "#a3adb8",
                "highlightbackground": INK if key == mode else PANEL_BG,
                "bg": "white" if editable else DISABLED_BG,
            }
            if self._mode_styles.get(radio) != style:
                self._mode_styles[radio] = style
                radio.configure(**style)

    def refresh_controls(self):
        latest = self.latest
        mode, _why = self.shown_mode()
        self.style_mode_buttons(mode, bool(mode and self.controls.enabled and not self.awaiting
                                           and not self.mode_awaiting))
        valid = (self.fresh() and latest["unit_code"] == 0 and latest["fill_channel"] == 1
                 and latest["autofill_start"] is not None and latest["autofill_stop"] is not None
                 and mode == "auto" and not self.mode_awaiting)    # fill levels are edited in Auto only
        if mode in ("off", "fill"):          # show the normal levels (the instrument's start is 0 or raised)
            saved = (latest.get("mode_state") or {}).get("saved_start")
            shown = ("{:g}".format(saved) if saved else "", "{:g}".format(latest["autofill_stop"]))
            if shown != getattr(self, "_shown_saved", None):
                self._shown_saved = shown
                self.syncing = True
                try:
                    self.fields["start"].set_val(shown[0])
                    self.fields["stop"].set_val(shown[1])
                finally:
                    self.syncing = False
                self.refill = True
        else:
            self._shown_saved = None
        if valid and (not self.controls.enabled or self.refill or self.baseline is None):
            self.baseline = (latest["autofill_start"], latest["autofill_stop"])
            self.syncing = True
            try:
                self.fields["start"].set_val("{:g}".format(self.baseline[0]))
                self.fields["stop"].set_val("{:g}".format(self.baseline[1]))
            finally:
                self.syncing = False
            self.refill = False
        editable = bool(valid and self.controls.enabled and not self.awaiting)
        if editable != self._editable:
            self._editable = editable
            for field in self.fields.values():
                field.set_active(editable)
        changed = False
        if editable and self.baseline is not None:
            for key, live in zip(("start", "stop"), self.baseline):
                field_changed = differs(self.fields[key].text, live)
                self.fields[key].set_changed(field_changed)
                changed = changed or field_changed
        can_apply = editable and changed
        if can_apply != self._can_apply:
            self._can_apply = can_apply
            self.apply_button.configure(state="normal" if can_apply else "disabled",
                                        bg="#dcecf8" if can_apply else DISABLED_BG)

    def apply(self):
        try:
            if not self.controls.enabled or self.awaiting:
                raise ValueError("Enable Control and wait for any pending Apply")
            if not self.fresh() or self.baseline is None:
                raise ValueError("Wait for a fresh reading from the instrument")
            values = validate_fill(self.fields["start"].text, self.fields["stop"].text)
            self.controls.submit({"values": values, "baseline": self.baseline})
            self.awaiting = True
            self.refresh_controls()
            self.poller.wake.set()
            self.message("Apply queued; sending and reading back ...")
        except (ValueError, KeyError) as exc:
            self.message(str(exc), error=True)


# ==========================================================================
# AMC 527 GHz source panel (above the Lake Shore panel)
# ==========================================================================

AWG_ON_COLOR = "#c2410c"        # microwaves on
AWG_UNKNOWN_COLOR = "#b26a00"


def awg_clock(value):
    """'11:16:17' for today, else '2026-12-08 11:16:17'; value: epoch or the server's
    'yyyy-mm-dd HH:MM:SS' text."""
    try:
        when = datetime.fromtimestamp(value) if isinstance(value, (int, float)) else \
            datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")
    except (ValueError, OSError, OverflowError):
        return str(value)
    return when.strftime("%H:%M:%S" if when.date() == datetime.now().date() else "%Y-%m-%d %H:%M:%S")


def awg_describe(status, cal):
    """(badge, badge colour, detail, detail colour, sub, sub colour) for one status report."""
    output = status.get("output", "unknown")
    mode = str(status.get("mode", "") or "")
    command = str(status.get("command", "") or "")
    result = str(status.get("result", "") or "")
    since = awg_clock(status.get("since", "?"))
    sender = " from {}".format(status["from"]) if status.get("from") not in (None, "", "?") else ""
    failed = bool(command) and result != "done"
    if status.get("awg_link") == "down":
        return ("NO AWG", ERROR_RED,
                "The Keysight AWG SFP is not running (since {})".format(
                    awg_clock(status.get("awg_link_since") or since)), ERROR_RED,
                "On the AWG PC, open the Keysight AWG SFP (soft front panel) from the taskbar. Commands "
                "fail until it has started.", ERROR_RED)
    if output == "on":
        parts = [mode.upper()]
        freqs = status.get("freq_ghz")
        if isinstance(freqs, list) and len(freqs) > 1:
            parts.append(" / ".join("{:.3f}".format(f) for f in freqs) + " GHz")
        elif awg_number(freqs) is not None:
            parts.append("{:.3f} GHz".format(awg_number(freqs)))
        amp = awg_number(status.get("amp_v"))
        if amp is not None:
            power = awg_power_mw(cal, amp)
            parts.append("{:.3f} V".format(amp) + (" (~{:.0f} mW)".format(power) if power is not None else ""))
        return ("MW ON", AWG_ON_COLOR, "  ·  ".join(parts), AWG_ON_COLOR,
                "On since {}: '{}'{}".format(since, command, sender), MUTED)
    if output == "off":
        if failed:
            return ("MW OFF", OK_GREEN, "Muted after '{}' failed".format(command), INK,
                    "{} ({}{})".format(result, since, sender), ERROR_RED)
        return ("MW OFF", OK_GREEN, "Muted by '{}' at {}{}".format(command or "stop", since, sender), INK,
                "The AWG output is off.", MUTED)
    if not command:
        return ("MW ?", AWG_UNKNOWN_COLOR,
                "Not known: the AWG server restarted at {} and has had no command since".format(since), INK,
                "The AWG keeps playing whatever it played before the restart. To be sure it is off: "
                "tick Control, press STOP.", AWG_UNKNOWN_COLOR)
    return ("MW ?", AWG_UNKNOWN_COLOR, "Not known: '{}' failed and so did the mute".format(command), INK,
            "Press STOP to try again; see the server window on the AWG PC. {} ({}{})".format(
                result, since, sender), ERROR_RED)


def awg_history_time(value):
    """'13:37:12' for today, '12-08 13:37' for an earlier day; value: the server's
    'yyyy-mm-dd HH:MM:SS' text."""
    try:
        when = datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return str(value)[:11]
    return when.strftime("%H:%M:%S" if when.date() == datetime.now().date() else "%m-%d %H:%M")


def load_awg_history(folder, count=AWG_HISTORY_N):
    """The last `count` commands in the newest awg_logs files, as [(since, command, result)],
    oldest first, so the box is filled right after a restart of the monitor."""
    entries = OrderedDict()
    try:
        files = sorted(Path(folder).glob("awg_*.csv"))[-2:]
    except OSError:
        return []
    for path in files:
        try:
            with open(str(path), newline="") as handle:
                for row in csv.DictReader(handle):
                    command = (row.get("command") or "").strip()
                    if command:
                        key = (row.get("since") or "", command)
                        entries.pop(key, None)
                        entries[key] = row.get("result") or ""
        except (OSError, csv.Error, UnicodeDecodeError):
            continue
    return [(since, command, result) for (since, command), result in entries.items()][-count:]


class AwgPanel:
    """Status of the 527 GHz source as the AWG server reports it, every AWG_POLL_S s, the last
    AWG_HISTORY_N commands the server reported, and two actions behind the Control switch (locks
    after CONTROL_IDLE_SECONDS without edits): CW at a frequency and drive voltage (sent at once;
    not while a DNP run is in progress), and Stop (a confirmation only while a DNP run is in
    progress). Each command is sent once and read back from the server's status."""

    def __init__(self, app, parent):
        self.app = app
        self.cfg = dict(app.args.awg)
        self.controls = ControlState()
        self.queue = queue.Queue()
        self.latest = None
        self.good = None                 # (last status the server sent, time.time() it came)
        self.awaiting = None             # command sent, not yet reported back by the server
        self._editable = None
        self.history = deque(load_awg_history(Path(app.args.base_dir) / AWG_LOG_SUBDIR), maxlen=AWG_HISTORY_N)
        self._history_shown = None
        self.cal = load_awg_power_cal()
        self.address_note = ""
        if not self.cfg["host"]:
            host, port = awg_address_from_cmd_file()
            if host:
                self.cfg["host"] = host
                if port:
                    self.cfg["port"] = port
                self.address_note = "address from {}".format(AWG_CMD_FILE)

        self.frame = tk.Frame(parent, relief="groove", borderwidth=2, bg=PANEL_BG)
        banner = tk.Frame(self.frame, bg=INK, padx=10, pady=3)
        banner.pack(fill="x")
        tk.Label(banner, text="AMC 527 GHz SOURCE", font=(UI_FONT, 15, "bold"), fg="white", bg=INK).pack(side="left")
        tk.Label(banner, text="  AWG server {}:{} (status :{}){}".format(
            self.cfg["host"] or "?", self.cfg["port"], self.cfg["status_port"],
            "  · " + self.address_note if self.address_note else ""),
            font=(UI_FONT, 9), fg="#c9d4e2", bg=INK).pack(side="left", pady=(3, 0))

        body = tk.Frame(self.frame, bg=PANEL_BG)
        body.pack(fill="x")
        # Recent commands (as the server reported them), at the right end of the panel
        hist = tk.Frame(body, relief="groove", borderwidth=2, bg="white", padx=6, pady=1)
        hist.pack(side="right", fill="y", padx=(6, 8), pady=(3, 3))
        tk.Label(hist, text="Recent commands", font=(UI_FONT, 9, "bold"), fg=MUTED, bg="white",
                 anchor="w").grid(row=0, column=0, columnspan=2, sticky="w")
        self.history_labels = []
        for index in range(AWG_HISTORY_N):
            when = tk.Label(hist, text="", font=(UI_FONT, 9), fg=MUTED, bg="white", width=11, anchor="w")
            when.grid(row=index + 1, column=0, sticky="w")
            what = tk.Label(hist, text="", font=(UI_FONT, 9, "bold" if index == 0 else "normal"), fg=INK,
                            bg="white", width=24, anchor="w")
            what.grid(row=index + 1, column=1, sticky="w")
            self.history_labels.append((when, what))
        left = tk.Frame(body, bg=PANEL_BG)
        left.pack(side="left", fill="both", expand=True)

        row = tk.Frame(left, bg=PANEL_BG, padx=10, pady=2)
        row.pack(fill="x")
        self.badge = tk.Label(row, text="---", font=(UI_FONT, 20, "bold"), fg=MUTED, bg=PANEL_BG, width=13, anchor="w")
        self.badge.pack(side="left")
        info = tk.Frame(row, bg=PANEL_BG)
        info.pack(side="left", fill="x", expand=True)
        self.detail = tk.Label(info, text="connecting ...", font=(UI_FONT, 12, "bold"), fg=INK, bg=PANEL_BG,
                               anchor="w", width=1)
        self.detail.pack(fill="x")
        self.sub = tk.Label(info, text="", font=(UI_FONT, 9), fg=MUTED, bg=PANEL_BG, anchor="w", width=1)
        self.sub.pack(fill="x")
        self.run_label = tk.Label(info, text="", font=(UI_FONT, 10, "bold"), fg=AWG_UNKNOWN_COLOR, bg=PANEL_BG,
                                  anchor="w", width=1)
        self.run_label.pack(fill="x")

        ctl = tk.Frame(left, bg=PANEL_BG, padx=10)
        ctl.pack(fill="x")
        self.box_images = make_checkbox_images(self.frame)
        self.control_var = tk.BooleanVar(master=self.frame, value=False)
        self.control_toggle = tk.Checkbutton(
            ctl, text="  Control", variable=self.control_var, command=self.toggle_control,
            image=self.box_images[0], selectimage=self.box_images[1], compound="left", indicatoron=False,
            font=(UI_FONT, 12, "bold"), fg=INK, bg=PANEL_BG, activebackground=PANEL_BG, activeforeground=INK,
            selectcolor=PANEL_BG, relief="flat", offrelief="flat", overrelief="flat", borderwidth=0,
            highlightthickness=0, cursor="hand2")
        self.control_toggle.pack(side="left")
        self.lock_label = tk.Label(ctl, text="Locked", font=(UI_FONT, 10), fg=MUTED, bg=PANEL_BG, width=12, anchor="w")
        self.lock_label.pack(side="left", padx=(8, 0))
        self.fields = {}
        for key, title, width in (("freq", "CW (GHz)", 9), ("amp", "Drive (V)", 6)):
            tk.Label(ctl, text=title, font=(UI_FONT, 10), fg=MUTED, bg=PANEL_BG).pack(side="left", padx=(10, 4))
            field = Field(ctl, width, on_activity=self.field_activity, on_change=lambda text: self.field_activity())
            field.set_active(False)
            field.entry.pack(side="left")
            self.fields[key] = field
        self.cw_button = tk.Button(ctl, text="CW on", font=(UI_FONT, 11, "bold"), width=7, state="disabled",
                                   bg=DISABLED_BG, command=self.cw_clicked)
        self.cw_button.pack(side="left", padx=(12, 0))
        self.stop_button = tk.Button(ctl, text="STOP", font=(UI_FONT, 11, "bold"), width=7, state="disabled",
                                     bg=ALL_OFF_DIM, fg="white", activebackground=ALL_OFF_PRESSED,
                                     activeforeground="white", disabledforeground="#f7dcda", command=self.stop_clicked)
        self.stop_button.pack(side="left", padx=(24, 0))
        self.note = tk.Label(left, text="Control off · CW {:g}-{:g} GHz, drive up to {:g} V · locks after {} s "
                             "without edits".format(self.cfg["cw_min_ghz"], self.cfg["cw_max_ghz"],
                                                    self.cfg["max_amp_v"], CONTROL_IDLE_SECONDS),
                             anchor="w", font=(UI_FONT, 9), fg=MUTED, bg=PANEL_BG, padx=10, width=1)
        self.note.pack(fill="x", pady=(0, 2))

        self.poller = None
        if self.cfg["host"]:
            self.poller = AwgPoller(self.cfg, Path(app.args.base_dir) / AWG_LOG_SUBDIR, self.queue, self.controls)
            self.poller.start()
            print("AMC 527: status of {}:{} every {:g} s, changes logged into {}".format(
                self.cfg["host"], self.cfg["status_port"], AWG_POLL_S, Path(app.args.base_dir) / AWG_LOG_SUBDIR),
                file=sys.stderr)
        else:
            self.detail.configure(text="AWG server address not set", fg=ERROR_RED)
            self.sub.configure(text="set host in an [AMC527] section of dnp_monitor.conf (or HOST in {})".format(
                AWG_CMD_FILE))

    def stop(self):
        self.controls.set_enabled(False)
        if self.poller is not None:
            self.poller.stop()

    # ---- periodic -------------------------------------------------------------------

    def tick(self):
        while True:
            try:
                kind, payload = self.queue.get_nowait()
            except queue.Empty:
                break
            if kind == "reading":
                self.latest = payload
                if payload["status"] is not None:
                    self.good = (payload["status"], payload["epoch"])
                    self.note_history(payload["status"])
            elif kind == "sent":
                if payload["ok"] and self.awaiting is not None and not self.awaiting["readback"]:
                    self.awaiting = None
                    self.message("sent '{}' to the AWG server; no status port, so not read back".format(
                        payload["command"]), error=True)
                elif payload["ok"]:
                    self.awaiting = dict(self.awaiting or {}, sent=payload["epoch"])
                    self.message(payload["message"])
                else:
                    self.awaiting = None
                    self.message(payload["message"], error=True)
        self.check_readback()
        self.expire()
        self.update_readout()
        self.update_history()
        self.refresh_controls()

    def note_history(self, status):
        command = str(status.get("command", "") or "").strip()
        if not command:
            return
        entry = (str(status.get("since", "") or ""), command, str(status.get("result", "") or ""))
        for index, (since, old_command, _) in enumerate(self.history):
            if (since, old_command) == entry[:2]:
                self.history[index] = entry
                return
        self.history.append(entry)

    def update_history(self):
        """Newest first, in bold; a command that did not end in 'done' is red with 'failed'."""
        shown = tuple(reversed(self.history))
        if shown == self._history_shown:
            return
        self._history_shown = shown
        for index, (when, what) in enumerate(self.history_labels):
            if index < len(shown):
                since, command, result = shown[index]
                failed = result != "done"
                when.configure(text=awg_history_time(since))
                what.configure(text=command + ("  failed" if failed else ""), fg=ERROR_RED if failed else INK)
            else:
                when.configure(text="")
                what.configure(text="---" if index == 0 and not shown else "", fg=MUTED)

    def link_state(self):
        """'starting', 'live', 'busy' (connected, the server has not answered for a while:
        it is running a command), or 'down' (no connection for AWG_DOWN_AFTER_S)."""
        latest = self.latest
        if latest is None:
            return "starting"
        if latest["status"] is not None:
            return "live"
        recent = self.good is not None and time.time() - self.good[1] <= AWG_DOWN_AFTER_S
        if latest["error"]:
            return "live" if recent else "down"
        if self.good is None:
            return "busy"
        return "busy" if latest["busy_s"] > 3 * AWG_POLL_S else "live"

    def status(self):
        """The server's last report, unless the connection is down."""
        if self.good is None or self.link_state() in ("down", "starting"):
            return None
        return self.good[0]

    def run(self):
        return self.latest["run"] if self.latest is not None else None

    def check_readback(self):
        aw = self.awaiting
        if aw is None:
            return
        status = self.status()
        if status is not None and status.get("command") == aw["command"] and status.get("since") != aw["since_before"]:
            result = status.get("result", "?")
            self.message("AWG server: '{}' {}".format(aw["command"], result), error=result != "done")
            self.awaiting = None
        elif time.time() - aw["t"] > AWG_READBACK_S:
            self.message("'{}' was not reported back by the AWG server within {:.0f} s - check its window on the "
                         "AWG PC".format(aw["command"], AWG_READBACK_S), error=True)
            self.awaiting = None

    def update_readout(self):
        latest = self.latest
        status = self.status()
        run = self.run()
        if run:
            try:
                end = datetime.fromtimestamp(float(run.get("expected_end"))).strftime("%H:%M")
            except (TypeError, ValueError):
                end = "?"
            run_text = "DNP run in progress: {} {}, expnos {}-{}, ends ~{}. Controls locked except STOP.".format(
                run.get("kind", "?"), run.get("label", "?"), run.get("first", "?"), run.get("last", "?"), end)
        else:
            run_text = ""
        if self.run_label.cget("text") != run_text:
            self.run_label.configure(text=run_text)
        if latest is None:
            return
        state = self.link_state()
        status = self.status()
        sub_colour = MUTED
        if state == "down":
            badge, colour, detail_colour = "NO CONNECTION", ERROR_RED, ERROR_RED
            since = self.good[1] if self.good is not None else latest.get("down_since") or latest["epoch"]
            detail = "No status from the AWG server since {}: {}".format(awg_clock(since), latest["error"])
            sub = ("Is awg_dnp_server running on the AWG PC ({}, status port {})? STOP still sends 'stop' "
                   "to port {}.".format(self.cfg["host"], self.cfg["status_port"], self.cfg["port"]))
        elif status is None:
            badge, colour, detail_colour = "WAITING", AWG_UNKNOWN_COLOR, INK
            detail = "Connected; waiting for the AWG server's first reply"
            sub = "The server answers between commands; it may be running one now."
        else:
            badge, colour, detail, detail_colour, sub, sub_colour = awg_describe(status, self.cal)
            if state == "busy":
                sub = ("AWG server busy (running a command): no reply for {:.0f} s. Shown: its last report, "
                       "{}.".format(latest["busy_s"], awg_clock(self.good[1])))
                sub_colour = AWG_UNKNOWN_COLOR
        if self.badge.cget("text") != badge or self.badge.cget("fg") != colour:
            self.badge.configure(text=badge, fg=colour)
        if self.detail.cget("text") != detail or self.detail.cget("fg") != detail_colour:
            self.detail.configure(text=detail, fg=detail_colour)
        if self.sub.cget("text") != sub or self.sub.cget("fg") != sub_colour:
            self.sub.configure(text=sub, fg=sub_colour)

    # ---- control ---------------------------------------------------------------------

    def message(self, text, error=False):
        self.note.configure(text=text, fg=ERROR_RED if error else MUTED)

    def field_activity(self):
        self.controls.touch()

    def toggle_control(self):
        enabled = bool(self.control_var.get())
        self.controls.set_enabled(enabled)
        if enabled:
            status = self.status() or {}
            if status.get("mode") == "cw":
                freq, amp = awg_number(status.get("freq_ghz")), awg_number(status.get("amp_v"))
                if freq is not None:
                    self.fields["freq"].set_val("{:.3f}".format(freq))
                if amp is not None:
                    self.fields["amp"].set_val("{:g}".format(amp))
            self.message("Control on · CW on and STOP send at once" if not self.run()
                         else "Control on · DNP run in progress: only STOP is available, and it asks first")
        else:
            self.message("Control off")
        self.refresh_controls()

    def expire(self):
        if self.controls.enabled and self.controls.remaining() <= 0:
            self.controls.set_enabled(False)
            self.control_var.set(False)
            self.message("Control locked after {} seconds without edits".format(CONTROL_IDLE_SECONDS))
        label = "Locks in {} s".format(math.ceil(self.controls.remaining())) if self.controls.enabled else "Locked"
        if self.lock_label.cget("text") != label:
            self.lock_label.configure(text=label)

    def refresh_controls(self):
        enabled = self.controls.enabled and self.awaiting is None and self.poller is not None
        cw_ok = enabled and not self.run() and self.status() is not None and \
            self.status().get("awg_link") != "down"
        state = (cw_ok, enabled)
        if state == self._editable:
            return
        self._editable = state
        for field in self.fields.values():
            field.set_active(cw_ok)
        self.cw_button.configure(state="normal" if cw_ok else "disabled", bg="#dcecf8" if cw_ok else DISABLED_BG)
        self.stop_button.configure(state="normal" if enabled else "disabled",
                                   bg=ALL_OFF_RED if enabled else ALL_OFF_DIM)

    def who(self):
        import getpass
        try:
            user = getpass.getuser()
        except Exception:
            user = "?"
        return "{}@{}".format(user, socket.gethostname())

    def submit(self, command):
        status = self.status() or {}
        self.controls.touch()
        self.controls.submit({"command": command, "who": self.who()})
        self.awaiting = {"command": command, "since_before": status.get("since"), "t": time.time(),
                         "readback": self.status() is not None}
        self.refresh_controls()
        self.poller.wake.set()
        self.message("sending '{}' ...".format(command))

    def cw_clicked(self):
        try:
            if not self.controls.enabled or self.awaiting is not None:
                raise ValueError("Enable Control and wait for any command in progress")
            if self.run() or dnp_active_run():
                raise ValueError("A DNP run is in progress and controls the source: CW is not available")
            status = self.status()
            if status is None:
                raise ValueError("No status from the AWG server: CW is not sent without a read-back")
            if status.get("awg_link") == "down":
                raise ValueError("The AWG is not connected: open the Keysight AWG SFP on the AWG PC first")
            try:
                freq = float(self.fields["freq"].text)
                amp = float(self.fields["amp"].text)
            except ValueError:
                raise ValueError("Enter the frequency in GHz and the drive in V")
            if not self.cfg["cw_min_ghz"] <= freq <= self.cfg["cw_max_ghz"]:
                raise ValueError("Frequency must be {:g}-{:g} GHz".format(self.cfg["cw_min_ghz"], self.cfg["cw_max_ghz"]))
            limit = min(self.cfg["max_amp_v"], AWG_HARD_MAX_V, awg_number(status.get("amp_max_v")) or AWG_HARD_MAX_V)
            if not 0 < amp <= limit + 1e-9:
                raise ValueError("Drive must be above 0 and at most {:g} V".format(limit))
            self.submit("cw {:.3f} {:.3f}".format(freq, amp))
        except ValueError as exc:
            self.message(str(exc), error=True)

    def stop_clicked(self):
        try:
            if not self.controls.enabled or self.awaiting is not None:
                raise ValueError("Enable Control and wait for any command in progress")
            run = self.run() or dnp_active_run()
            if run and not messagebox.askyesno(
                    "Stop the microwaves during a run?",
                    "The DNP run {} {} is in progress and controls the source.\n\nStopping the microwaves now "
                    "spoils the ON record being acquired; the run goes on and switches CW on again for "
                    "its next ON record. To end the run, use ABORT RUN in its viewer instead.\n\n"
                    "Send 'stop' anyway?".format(run.get("kind", ""), run.get("label", "")),
                    icon="warning", default="no", parent=self.app.root):
                self.message("Stop not sent")
                return
            self.submit("stop")
        except ValueError as exc:
            self.message(str(exc), error=True)


# ==========================================================================
# Lake Shore panel
# ==========================================================================

def lakeshore_hint(error):
    """What to do about a connection error. 'Connection reset by peer' (errno 104) was seen after
    bruk800wb froze and restarted: the 336 accepted connections and dropped them at once, until
    it was power-cycled."""
    if "Errno 104" in error or "ConnectionReset" in error or "reset by peer" in error:
        return "\nThe 336 drops connections: close other programs using it; if it goes on, power-cycle the 336."
    if "Errno 111" in error or "ConnectionRefused" in error:
        return "\nThe 336 refuses connections: check that it is on and that its Ethernet interface is enabled."
    if "timed out" in error or "Errno 113" in error or "No route" in error:
        return "\nNo answer from the 336: check that it is on and its network cable."
    return ""


class VtPanel:
    """One strip with the values of TopSpin's temperature window: probe gas (BCU) and shims
    temperatures with their heaters, gas flow, and chiller mode. Read-only; no controls."""

    def __init__(self, app, parent):
        self.queue = queue.Queue()
        self.latest = None
        self.frame = tk.Frame(parent, relief="groove", borderwidth=2, bg=PANEL_BG)
        title = tk.Frame(self.frame, bg=INK, padx=10)
        title.pack(side="left", fill="y")
        tk.Label(title, text="Bruker BCU", font=(UI_FONT, 12, "bold"), fg="white", bg=INK).pack(anchor="w", pady=(6, 0))
        tk.Label(title, text="temperature", font=(UI_FONT, 10), fg="white", bg=INK).pack(anchor="w")
        self.time_label = tk.Label(title, text="", font=(UI_FONT, 9), fg="#c9d4e2", bg=INK, width=12, anchor="w")
        self.time_label.pack(anchor="w")
        body = tk.Frame(self.frame, bg=PANEL_BG, padx=6, pady=3)
        body.pack(side="left", fill="both", expand=True)
        self.boxes = {}
        for column, (key, name) in enumerate((("probe", "Probe (BCU)"), ("shim", "Shims"),
                                              ("gas", "Probe gas"), ("chiller", "Chiller"))):
            body.columnconfigure(column, weight=1, uniform="vt")
            box = tk.Frame(body, relief="groove", borderwidth=2, padx=8, bg="white")
            box.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 6, 0))
            tk.Label(box, text=name, font=(UI_FONT, 10), bg="white", anchor="e").pack(fill="x")
            big = tk.Label(box, text="---", font=(UI_FONT, 18, "bold"), fg="#888888", bg="white", anchor="e", width=1)
            big.pack(fill="x")
            sub = tk.Label(box, text="", font=(UI_FONT, 9), fg=MUTED, bg="white", anchor="e", width=1)
            sub.pack(fill="x")
            self.boxes[key] = (big, sub)
        # Why there are no values (full width, only while there are none)
        self.note = tk.Label(body, text="", font=(UI_FONT, 9), fg=ERROR_RED, bg=PANEL_BG, anchor="w", width=1)
        folder = Path(app.args.base_dir) / VT_LOG_SUBDIR
        self.poller = VtPoller(app.args.vt, folder, self.queue)
        self.poller.start()
        print("TopSpin temperature window: every {:g} s into {}".format(app.args.vt["poll_seconds"], folder),
              file=sys.stderr)

    def stop(self):
        self.poller.stop()

    def tick(self):
        while True:
            try:
                self.latest = self.queue.get_nowait()
            except queue.Empty:
                break
        latest = self.latest
        if latest is None:
            return
        error = latest["error"]
        if not error and time.time() - latest["epoch"] > VT_STALE_AFTER_S:
            error = "no fresh reading"
        shown = vt_texts({} if error else latest)
        for key, (big_text, sub_text) in shown.items():
            big, sub = self.boxes[key]
            big.configure(text=big_text, fg="#888888" if big_text == "---" else INK)
            sub.configure(text=sub_text)
        if latest.get("epoch"):
            self.time_label.configure(text=datetime.fromtimestamp(latest["epoch"]).strftime(
                "%H:%M:%S" if not error else "%d %b %H:%M"))
        problem = "no values: " + error if error else (
            "not logged: " + latest["log_error"] if latest["log_error"] else "")
        self.note.configure(text=problem)
        if problem:
            self.note.grid(row=1, column=0, columnspan=4, sticky="ew")
        else:
            self.note.grid_remove()


def vt_texts(reading):
    """{box: (large text, small text)} of a reading; '---' for a value that is missing."""
    def text(key, pattern):
        value = reading.get(key)
        return "" if value is None else pattern.format(value)

    def channel(name):
        heater = text(name + "_heater_pct", "heater {:.1f} %")
        limit = " of ".join(t for t in (text(name + "_heater_max_pct", "{:g} %"),
                                        text(name + "_heater_max_W", "{:g} W")) if t)
        return (text(name + "_temp_K", "{:.1f} K") or "---",
                heater + (" (max {})".format(limit) if heater and limit else ""))

    return {"probe": channel("probe"), "shim": channel("shim"),
            "gas": (text("probe_gas_lph", "{:.0f} L/h") or "---", text("probe_gas_target_lph", "target {:g}")),
            "chiller": (text("chiller_mode", "{}") or "---", text("chiller_code", "code {}"))}


class LakeShorePanel:

    def __init__(self, app, parent):
        self.app = app
        args = app.args
        self.interval = SamplingInterval(args.interval)
        self.controls = ControlState()
        self.live_row = None
        self.live_received = 0.0
        self.drafts = {}
        self.requested_targets = {}
        self.control_fields = {}
        self.apply_buttons = {}
        self.pid_labels = {}
        self.range_vars = {}
        self.range_buttons = {}
        self._range_styles = {}
        self._apply_states = {}
        self._all_off_state = None
        self.awaiting = set()
        self.refill = set()
        self.refill_next = set()
        self.syncing_fields = False
        self._editable_states = {}
        self.data = deque()     # temperature_point tuples with plot time inserted at index 1
        self.log_path = ""
        self.updates = queue.Queue()
        self.stop_event = threading.Event()
        self.result = [0]

        self._build(parent)
        self.ami = AmiPanel(app, self.readouts_frame, 2, self.side) if args.ami["enabled"] else None
        self.plot = PlotCanvas(app, self.main, 2, 1, margins=(64, 58, 24, 40, 0, 70), figsize=(8, 5))
        self.plot.frame.pack(fill="both", expand=True)
        self._build_plots(*self.plot.axes)
        self.plot.add_trace_toggles([("A", "bearing", CHANNELS[0][2]), ("B", "drive", CHANNELS[1][2]),
                                     ("temp", "temp", INK), ("setpoint", "setpt", INK), ("heater", "heater", INK)],
                                    hold_minutes=getattr(args, "ls_hold_minutes", HOLD_DEFAULT_MIN))

        folder = Path(args.base_dir) / LS_LOG_SUBDIR
        history = load_lakeshore_history(folder, time.time() - LONG_SPAN_S)
        gap = max(15.0, 3 * self.interval.seconds)
        if history:
            times = to_plot_times([p[0] for p in history])
            previous = None
            for point, plot_time in zip(history, times):
                if previous is not None and point[0] - previous > gap:
                    self.data.append((previous + 0.001, to_plot_time(previous + 0.001)) + (NAN,) * 6)
                self.data.append((point[0], plot_time) + point[1:])
                previous = point[0]
            # Break the lines between the saved history and this run
            self.data.append((previous + 0.001, to_plot_time(previous + 0.001)) + (NAN,) * 6)
        self.history_note = ("24 h history at start-up: {} readings".format(len(history))
                             if history else "no 24 h history at start-up")
        self.status_label.configure(text="Connecting to Lake Shore 336 at {}:{} ...".format(args.ls_host, args.ls_port))

        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()

    # ---- layout -----------------------------------------------------------------

    def _build(self, parent):
        self.frame = tk.Frame(parent, relief="groove", borderwidth=2, bg=PANEL_BG)
        args = self.app.args

        banner = tk.Frame(self.frame, bg=INK, padx=10, pady=4)
        banner.pack(fill="x")
        tk.Label(banner, text="LAKE SHORE 336", font=(UI_FONT, 17, "bold"), fg="white", bg=INK).pack(side="left")
        tk.Label(banner, text="  bearing (A) / drive (B)    {}:{}".format(args.ls_host, args.ls_port),
                 font=(UI_FONT, 10), fg="white", bg=INK).pack(side="left", pady=(4, 0))
        right = tk.Frame(banner, bg=INK)
        right.pack(side="right")
        tk.Label(right, text="Temperature interval (s)", font=(UI_FONT, 11), fg="white", bg=INK).grid(row=0, column=0, sticky="e")
        self.interval_box = Field(right, 5, on_activity=lambda: None, on_submit=self.change_interval)
        self.interval_box.set_val(f"{self.interval.seconds:g}")
        self.interval_box.entry.grid(row=0, column=1, padx=(6, 0))
        self.interval_note = tk.Label(right, text="Enter to apply", font=(UI_FONT, 8), fg="#c9d4e2", bg=INK,
                                      width=22, anchor="e")
        self.interval_note.grid(row=1, column=0, columnspan=2, sticky="e")

        # Two columns under the banner: readouts and plots (main), and the controls (side), so
        # the plots get the height the control rows used to take.
        columns = tk.Frame(self.frame, bg=PANEL_BG)
        columns.pack(fill="both", expand=True)
        columns.columnconfigure(0, weight=1)
        columns.rowconfigure(0, weight=1)
        self.main = tk.Frame(columns, bg=PANEL_BG)
        self.main.grid(row=0, column=0, sticky="nsew")
        self.side = tk.Frame(columns, bg=PANEL_BG)
        self.side.grid(row=0, column=1, sticky="ns", padx=(2, 6), pady=(4, 4))

        readouts = tk.Frame(self.main, padx=10, pady=4, bg=PANEL_BG)
        readouts.pack(fill="x")
        self.readouts_frame = readouts
        if args.ami["enabled"]:               # third column: AMI 1700 LN2 level (AmiPanel)
            readouts.columnconfigure(2, weight=2, uniform="readout")
        self.readouts = {}
        self.heater_badges = {}
        for column, (channel, name, color) in enumerate(CHANNELS):
            box = tk.Frame(readouts, relief="groove", borderwidth=2, padx=10, pady=1, bg="white")
            box.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 10, 0))
            readouts.columnconfigure(column, weight=3, uniform="readout")
            title_row = tk.Frame(box, bg="white")
            title_row.pack(fill="x")
            badge = tk.Label(title_row, text="", font=(UI_FONT, 9, "bold"), width=13, bg="white", fg=MUTED)
            badge.pack(side="left", pady=(2, 0))
            tk.Label(title_row, text="{} ({})".format(name.capitalize(), channel),
                     font=(UI_FONT, 11), bg="white").pack(side="right")
            big = tk.Label(box, text="---", anchor="e", font=(UI_FONT, 30, "bold"), fg=color, bg="white", width=8)
            big.pack(fill="x")
            sub = tk.Label(box, text="", anchor="e", font=(UI_FONT, 10), fg=MUTED, bg="white", width=1,
                           height=2, justify="right")
            sub.pack(fill="x")
            self.readouts[channel] = (big, sub, color)
            self.heater_badges[channel] = badge

        status_row = tk.Frame(self.main, bg=PANEL_BG, padx=10)
        status_row.pack(fill="x")
        self.live_badge = tk.Label(status_row, text="", font=(UI_FONT, 9, "bold"), width=7, bg=PANEL_BG, fg="white")
        self.live_badge.pack(side="left", padx=(0, 8))
        self.status_label = tk.Label(status_row, text="", anchor="w", font=(UI_FONT, 10),
                                     bg=PANEL_BG, justify="left", width=1)
        self.status_label.pack(side="left", fill="x", expand=True)
        self.timing_label = tk.Label(self.main, text="", anchor="nw", font=(UI_FONT, 8), fg=MUTED,
                                     padx=10, bg=PANEL_BG, justify="left", wraplength=820, width=1, height=1)
        self.timing_label.pack(fill="x")

        # Setpoint / ramp / PID controls in the side column, one block per output, with the
        # Control switch that unlocks them
        box = tk.LabelFrame(self.side, text=" Setpoint / ramp / PID ", font=(UI_FONT, 10, "bold"),
                            fg=INK, bg=PANEL_BG, padx=6, pady=2)
        box.pack(fill="x", pady=(0, 6))
        header = tk.Frame(box, bg=PANEL_BG)
        header.pack(fill="x")
        self.box_images = make_checkbox_images(self.frame)
        self.control_var = tk.BooleanVar(master=self.frame, value=False)
        self.control_toggle = tk.Checkbutton(
            header, text="  Control", variable=self.control_var, command=self.toggle_control,
            image=self.box_images[0], selectimage=self.box_images[1], compound="left", indicatoron=False,
            font=(UI_FONT, 12, "bold"), fg=INK, bg=PANEL_BG, activebackground=PANEL_BG, activeforeground=INK,
            selectcolor=PANEL_BG, relief="flat", offrelief="flat", overrelief="flat", borderwidth=0,
            highlightthickness=0, cursor="hand2")
        self.control_toggle.pack(side="left")
        self.lock_timer_label = tk.Label(header, text="Locked", font=(UI_FONT, 10), fg=MUTED, bg=PANEL_BG,
                                         width=12, anchor="w")
        self.lock_timer_label.pack(side="left", padx=(8, 0))

        small = (UI_FONT, 9)
        for channel, name, color in CHANNELS:
            block = tk.Frame(box, bg=PANEL_BG)
            block.pack(fill="x", pady=(5, 0))
            self.pid_labels[channel] = tk.Label(block, text=f"{name} · awaiting controller", fg=color, bg=PANEL_BG,
                                                font=(UI_FONT, 9, "bold"), justify="left", anchor="w")
            self.pid_labels[channel].pack(fill="x")
            self.control_fields[channel] = {}
            for keys in ((("SP", "Target K", 7), ("R", "Ramp K/min", 5)),
                         (("P", "P", 5), ("I", "I", 5), ("D", "D", 5))):
                line = tk.Frame(block, bg=PANEL_BG)
                line.pack(fill="x", pady=1)
                for index, (key, title, width) in enumerate(keys):
                    tk.Label(line, text=title, font=small, fg=MUTED, bg=PANEL_BG).pack(
                        side="left", padx=(0 if index == 0 else 8, 3))
                    widget = Field(line, width, on_activity=self.field_activity,
                                   on_change=lambda text: self.field_activity())
                    widget.set_active(False)
                    widget.entry.pack(side="left")
                    self.control_fields[channel][key] = widget
            line = tk.Frame(block, bg=PANEL_BG)
            line.pack(fill="x", pady=(1, 0))
            var = tk.IntVar(master=line, value=-1)
            buttons = []
            for code, text in HEATER_RANGES:
                radio = tk.Radiobutton(line, text=text, variable=var, value=code, indicatoron=False, width=4,
                                       font=(UI_FONT, 9, "bold"), fg=ERROR_RED if code == 0 else INK,
                                       selectcolor=LOCKED_SELECTED, bg=DISABLED_BG, state="disabled",
                                       highlightthickness=2, highlightbackground=PANEL_BG, highlightcolor=INK,
                                       command=self.range_clicked, cursor="hand2")
                radio.pack(side="left", padx=(0, 1))
                buttons.append(radio)
            self.range_vars[channel] = var
            self.range_buttons[channel] = buttons
            button = tk.Button(line, text="Apply", font=(UI_FONT, 10, "bold"), width=5, state="disabled",
                               bg=DISABLED_BG, command=lambda c=channel: self.apply_channel(c))
            button.pack(side="right")
            self.apply_buttons[channel] = button
        # Styled after the 336's front-panel ALL OFF key; works only while Control is on
        self.all_off_button = tk.Button(
            box, text="ALL OFF  (both heaters)", font=(UI_FONT, 11, "bold"), fg="white", bg=ALL_OFF_DIM,
            activebackground=ALL_OFF_PRESSED, activeforeground="white", disabledforeground="#fbe3e1",
            relief="raised", borderwidth=3, pady=1, state="disabled", cursor="hand2", command=self.all_off)
        self.all_off_button.pack(fill="x", pady=(8, 2))
        self.control_note = tk.Label(box, text="Control off · values update automatically",
                                     anchor="nw", font=small, fg=MUTED, bg=PANEL_BG,
                                     wraplength=290, justify="left", width=1, height=3)
        self.control_note.pack(fill="x", pady=(2, 0))
        tk.Label(box, text="Ramp 0 = off. Heater range is sent with Apply. Locks after {} s without "
                 "edits.".format(CONTROL_IDLE_SECONDS), anchor="w", font=(UI_FONT, 8), fg=MUTED, bg=PANEL_BG,
                 wraplength=290, justify="left").pack(fill="x")

    def _build_plots(self, ax_long, ax_short):
        self.panels = []
        for ax, title in ((ax_long, "Past 24 h"), (ax_short, "Past 30 min")):
            heater_ax = ax.twinx()
            heater_ax.tick_params(labelsize=8)
            ax.set_zorder(heater_ax.get_zorder() + 1)   # temperatures drawn over the heater traces
            ax.patch.set_visible(False)
            ax.set_title(title, fontsize=10, fontweight="bold", color=INK, loc="center")
            ax.set_title("solid: temperature   dashed: setpoint", fontsize=8, color=MUTED, loc="left")
            ax.set_title("faint: heater % (right axis)", fontsize=8, color=MUTED, loc="right")
            ax.set_ylabel("Temperature (K)", fontsize=9)
            heater_ax.set_ylabel("Heater (%)", fontsize=9)
            traces = {}
            for channel, name, color in CHANNELS:
                temp, = ax.plot([], [], color=color, linewidth=1.8)
                setpoint, = ax.plot([], [], color=color, linestyle=(0, (6, 4)), alpha=0.7,
                                    linewidth=1.3, drawstyle="steps-post")
                heater, = heater_ax.plot([], [], color=color, linewidth=0.8, alpha=0.3)
                traces[channel] = (temp, setpoint, heater)
            self.panels.append((ax, heater_ax, traces))

    # ---- worker -------------------------------------------------------------------

    def _worker(self):
        try:
            self.result[0] = acquire(self.app.args, self.stop_event, self.updates.put, self.interval,
                                     self.controls, lambda notice: self.updates.put({"_notice": notice}),
                                     lambda path: self.updates.put({"_file": path}))
        except Exception as exc:
            self.result[0] = 1
            print(f"Lake Shore logging stopped: {exc}", file=sys.stderr)
            self.updates.put({"timestamp_utc": utc_now(), "error": f"Logging stopped: {exc}"})

    def stop(self):
        self.controls.set_enabled(False)
        self.stop_event.set()

    # ---- periodic -------------------------------------------------------------------

    def tick(self):
        changed = False
        while True:
            try:
                item = self.updates.get_nowait()
            except queue.Empty:
                break
            if "_notice" in item:
                self.handle_notice(item["_notice"])
            elif "_file" in item:
                self.log_path = item["_file"]
            else:
                self.add(item)
                changed = True
        self.refresh_controls()
        self.expire_controls()
        self.update_readouts()
        return changed

    def add(self, row):
        self.awaiting.difference_update(self.refill_next)
        self.refill.update(self.refill_next)
        self.refill_next.clear()
        self.live_row = row
        self.live_received = time.monotonic()
        self.update_timing()
        self.refresh_controls()
        try:
            epoch = parse_iso(row["timestamp_utc"]).timestamp()
        except (KeyError, ValueError):
            epoch = time.time()
        point = temperature_point(row, epoch)
        entry = (epoch, to_plot_time(epoch)) + point[1:]
        if self.data and self.data[-1][0] == epoch:
            self.data[-1] = entry
        else:
            self.data.append(entry)
        while self.data and self.data[0][0] < epoch - LONG_SPAN_S:
            self.data.popleft()

    def fresh(self):
        row = self.live_row
        return row is not None and not row.get("error") and (
            time.monotonic() - self.live_received <= max(15, self.interval.seconds * 2))

    def update_readouts(self):
        row = self.live_row
        fresh = self.fresh()
        for channel, name, color in CHANNELS:
            big, sub, color = self.readouts[channel]
            self.update_badge(channel, row if fresh else None)
            if row is None:
                big.configure(text="---", fg="#888888")
                sub.configure(text="waiting for the controller\n")
                continue
            if not fresh:
                big.configure(text="NO DATA", fg="#888888")
                sub.configure(text="no fresh reading\n")
                continue
            status = reading_status(row, channel)
            if status:
                big.configure(text="INVALID", fg=ERROR_RED)
            else:
                big.configure(text="{:.2f} K".format(number_or_nan(row.get(f"temp_{channel}_K"))), fg=color)
            output = associated(row, channel)
            first, second = [], []
            if status:
                second.append("sensor status code {}".format(status))
            if output:
                setpoint = number_or_nan(row.get(f"out{output}_setpoint_K"))
                level = number_or_nan(row.get(f"out{output}_level_percent"))
                if math.isfinite(setpoint):
                    first.append("setpoint {:g} K".format(setpoint))
                if math.isfinite(level):
                    first.append("heater {:.1f} %".format(level))
                second.append("output {} ({})".format(output, row.get(f"out{output}_mode", "?")))
                if number_or_nan(row.get(f"out{output}_ramping")) == 1:
                    second.append("ramping")
            sub.configure(text="   ".join(first) + "\n" + "   ".join(second))

        if row is None:
            return
        if row.get("error"):
            badge, badge_bg, text, colour = "ERROR", ERROR_RED, row["error"] + lakeshore_hint(row["error"]), ERROR_RED
        elif not fresh:
            badge, badge_bg, text, colour = "STALE", ERROR_RED, "no fresh reading", ERROR_RED
        else:
            badge, badge_bg, text, colour = "LIVE", LIVE_GREEN, "", "black"
            if any(reading_status(row, c) for c in "AB"):
                text, colour = "sensor status warning; invalid temperatures hidden", ERROR_RED
        if not self.thread.is_alive():
            badge, badge_bg, colour = "STOPPED", ERROR_RED, ERROR_RED
            text = "logging stopped - restart the program"
        try:
            stamp = parse_iso(row["timestamp_utc"]).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        except (KeyError, ValueError):
            stamp = "?"
        if self.live_badge.cget("text") != badge:
            self.live_badge.configure(text=badge, bg=badge_bg)
        self.status_label.configure(text="Last sample: {}    {}".format(stamp, text), fg=colour)

    def update_badge(self, channel, row):
        """Heater state in the temperature box: OFF / LOW / MED / HIGH, or a heater fault."""
        badge = self.heater_badges[channel]
        channel_color = dict((c, colour) for c, _, colour in CHANNELS)[channel]
        output = associated(row, channel) if row else None
        code = number_or_nan(row.get(f"out{output}_range_code")) if output in (1, 2) else NAN
        fault = number_or_nan(row.get(f"out{output}_heater_status")) if output in (1, 2) else NAN
        if math.isfinite(fault) and int(fault) in HEATER_FAULTS:
            text, fg, bg = "HEATER " + HEATER_FAULTS[int(fault)], "white", ERROR_RED
        elif not math.isfinite(code):
            text, fg, bg = "", MUTED, "white"
        elif int(code) == 0:
            text, fg, bg = "HEATER OFF", "white", ERROR_RED
        else:
            text, fg, bg = "HEATER " + dict(HEATER_RANGES).get(int(code), "?").upper(), "white", channel_color
        if badge.cget("text") != text:
            badge.configure(text=text, fg=fg, bg=bg)

    def update_plots(self, long, short, now, follow):
        for do, (ax, heater_ax, traces), span, max_points in ((long, self.panels[0], LONG_SPAN_S, LONG_MAX_POINTS),
                                                               (short, self.panels[1], SHORT_SPAN_S, None)):
            if not do:
                continue
            columns = recent_columns(self.data, now - span, 8)
            epochs, xs = columns[0], columns[1]
            series = {"A": (columns[2], columns[6], columns[4]), "B": (columns[3], columns[7], columns[5])}
            keep, left, right = visible_limits(epochs, now, span)
            temps_in_view, levels_in_view = [], []
            for channel, (temp_line, setpoint_line, heater_line) in traces.items():
                for kind, line, values in zip(("temp", "setpoint", "heater"), (temp_line, setpoint_line, heater_line),
                                              series[channel]):
                    shown = self.plot.trace_shown(channel) and self.plot.trace_shown(kind)
                    if line.get_visible() != shown:
                        line.set_visible(shown)
                    if not shown:
                        continue       # hidden traces do not count for the y range either
                    x, y = xs[keep], values[keep]
                    if max_points:
                        x, y = envelope(x, y, max_points)
                    line.set_data(x, y)
                    (levels_in_view if line is heater_line else temps_in_view).append(y)
            if follow:
                ax.set_xlim(left, right)
                if temps_in_view:
                    set_y_limits(ax, np.concatenate(temps_in_view), 0.5)
                levels = np.concatenate(levels_in_view) if levels_in_view else np.zeros(0)
                levels = levels[np.isfinite(levels)]
                if levels.size:
                    heater_ax.set_ylim(min(0, math.floor(levels.min() / 10) * 10),
                                       max(1, math.ceil(levels.max() / 10) * 10))

    # ---- controls (logic unchanged from lakeshore336_logger.py) -----------------------

    def control_message(self, text, error=False):
        self.control_note.configure(text=text, fg=ERROR_RED if error else MUTED)

    def toggle_control(self):
        enabled = bool(self.control_var.get())
        self.controls.set_enabled(enabled)
        self.refill.update(("A", "B"))
        self.refresh_controls()
        self.control_message("Control on · edit fields, then Apply per channel" if enabled
                             else "Control off · unapplied edits discarded")

    def field_activity(self):
        if not self.syncing_fields:
            self.controls.touch()

    def range_clicked(self):
        self.field_activity()
        self.refresh_controls()       # restyle the selector at once

    def expire_controls(self):
        if self.controls.enabled and self.controls.remaining() <= 0:
            self.controls.set_enabled(False)
            self.control_var.set(False)
            self.control_message("Control locked after 30 seconds of field inactivity")
        label = f"Locks in {math.ceil(self.controls.remaining())} s" if self.controls.enabled else "Locked"
        if self.lock_timer_label.cget("text") != label:
            self.lock_timer_label.configure(text=label)

    def refresh_controls(self):
        row = self.live_row
        fresh = self.fresh()
        for channel, name, _ in CHANNELS:
            output = associated(row, channel) if fresh else None
            prefix = f"out{output}_"
            valid = fresh and output in (1, 2) and row.get(prefix + "setpoint_units") in ("K", "C")
            if valid:
                values = tuple(number(row[prefix + key]) for key in ("setpoint_K", "P", "I", "D"))
                rate = number(row.get(prefix + "ramp_rate_K_per_min", 0)) if int(row.get(prefix + "ramp_enabled", 0)) else 0.0
                requested = self.requested_targets.get(channel)
                if requested is not None and (requested["output"] != output or
                        math.isclose(values[0], requested["value"], abs_tol=0.001)):
                    self.requested_targets.pop(channel, None)
                    requested = None
                # Only rows read after the Apply can show that a ramp stopped (fixes a false
                # "ramp stopped" message from the last pre-Apply row in the original script).
                if (requested is not None and self.live_received > requested["since"]
                        and not int(row.get(prefix + "ramping", 0))):
                    self.control_message(f"{name}: ramp stopped at {values[0]:g} K; requested target was {requested['value']:g} K", error=True)
                    self.requested_targets.pop(channel, None)
                    self.refill.add(channel)
                    requested = None
                label = f"{name} · out {output}\nLive P {values[1]:g}   I {values[2]:g}   D {values[3]:g}"
                if int(row.get(prefix + "ramping", 0)):
                    label += f"\nActive {values[0]:g} K"
                    if requested is not None:
                        label += f" to {requested['value']:g} K"
                    else:                # started elsewhere: the 336 does not report the final target
                        label += ", ramping"
                if self.pid_labels[channel].cget("text") != label:
                    self.pid_labels[channel].configure(text=label)
                if not self.controls.enabled or channel not in self.drafts or channel in self.refill:
                    draft_values = (requested["value"] if requested is not None else values[0],) + values[1:]
                    range_code = int(number_or_nan(row.get(prefix + "range_code"))) \
                        if math.isfinite(number_or_nan(row.get(prefix + "range_code"))) else None
                    self.drafts[channel] = {"channel": channel, "output": output,
                                            "units": 1 if row[prefix + "setpoint_units"] == "K" else 2,
                                            "baseline": draft_values, "ramp_baseline": rate,
                                            "range_baseline": range_code}
                    self.range_vars[channel].set(-1 if range_code is None else range_code)
                    for key, value in zip(("SP", "P", "I", "D", "R"), draft_values + (rate,)):
                        self.syncing_fields = True
                        try:
                            self.control_fields[channel][key].set_val(f"{value:g}")
                        finally:
                            self.syncing_fields = False
                    self.refill.discard(channel)
            else:
                label = f"{name} · awaiting fresh heater readback"
                if self.pid_labels[channel].cget("text") != label:
                    self.pid_labels[channel].configure(text=label)
            editable = bool(valid and self.controls.enabled and channel not in self.awaiting)
            if self._editable_states.get(channel) != editable:
                self._editable_states[channel] = editable
                for widget in self.control_fields[channel].values():
                    widget.set_active(editable)
                for radio in self.range_buttons[channel]:
                    radio.configure(state="normal" if editable else "disabled")
            # Mark edits that have not been applied; Apply is offered only when there is one
            draft = self.drafts.get(channel) if valid else None
            live_range = draft.get("range_baseline") if draft else None
            changed = False
            if editable and draft:
                live = dict(zip(("SP", "P", "I", "D"), draft["baseline"]), R=draft["ramp_baseline"])
                for key, widget in self.control_fields[channel].items():
                    field_changed = differs(widget.text, live[key])
                    widget.set_changed(field_changed)
                    changed = changed or field_changed
                changed = changed or self.range_vars[channel].get() != live_range
            can_apply = editable and changed
            if self._apply_states.get(channel) != can_apply:
                self._apply_states[channel] = can_apply
                self.apply_buttons[channel].configure(state="normal" if can_apply else "disabled",
                                                      bg="#dcecf8" if can_apply else DISABLED_BG)
            self.style_range_buttons(channel, live_range, editable)
        all_off = bool(self.controls.enabled and self.fresh() and not self.awaiting)
        if all_off != self._all_off_state:
            self._all_off_state = all_off
            self.all_off_button.configure(state="normal" if all_off else "disabled",
                                          bg=ALL_OFF_RED if all_off else ALL_OFF_DIM)

    def style_range_buttons(self, channel, live_range, editable):
        """Selected range: solid fill with white text (amber if not yet applied); live range: dark outline."""
        selected = self.range_vars[channel].get()
        for (code, _), radio in zip(HEATER_RANGES, self.range_buttons[channel]):
            is_selected = code == selected
            if not editable:
                fill = LOCKED_SELECTED
            elif live_range is not None and selected != live_range:
                fill = PENDING_DARK
            else:
                fill = INK
            style = {
                "selectcolor": fill,
                "fg": "white" if is_selected else (ERROR_RED if code == 0 else INK),
                "activeforeground": "white" if is_selected else (ERROR_RED if code == 0 else INK),
                "disabledforeground": "#f2f4f7" if is_selected else "#a3adb8",
                "highlightbackground": INK if code == live_range else PANEL_BG,
                "bg": "white" if editable else DISABLED_BG,
            }
            if self._range_styles.get(radio) != style:
                self._range_styles[radio] = style
                radio.configure(**style)

    def apply_channel(self, channel):
        try:
            if not self.controls.enabled or channel in self.awaiting:
                raise ValueError("Enable Control and wait for any pending Apply")
            if not self.fresh():
                raise ValueError("Wait for fresh controller readings")
            draft = self.drafts[channel]
            if associated(self.live_row, channel) != draft["output"]:
                raise ValueError("Output assignment changed; switch Control off/on")
            values = validate_controls([self.control_fields[channel][key].text for key in ("SP", "P", "I", "D")])
            ramp_rate = validate_ramp(self.control_fields[channel]["R"].text)
            heater_range = self.range_vars[channel].get()
            if heater_range not in (0, 1, 2, 3):
                raise ValueError("Choose a heater range (Off, Low, Med, or High)")
            self.controls.submit(dict(draft, values=values, ramp_rate=ramp_rate, range=heater_range))
            self.awaiting.add(channel)
            self.refresh_controls()
            self.control_message(f"{channel}: Apply queued; waiting for readback")
        except (ValueError, KeyError) as exc:
            self.control_message(str(exc), error=True)

    def all_off(self):
        try:
            if not self.controls.enabled:
                raise ValueError("Enable Control first")
            if self.awaiting:
                raise ValueError("Wait for the pending Apply to finish")
            self.controls.touch()
            self.controls.submit({"channel": None, "channels": ("A", "B"), "all_off": True})
            self.awaiting.update(("A", "B"))
            self.refresh_controls()
            self.control_message("ALL OFF queued: switching heater outputs 1 and 2 off ...")
        except ValueError as exc:
            self.control_message(str(exc), error=True)

    def handle_notice(self, notice):
        for other in notice.get("channels", ()):
            self.refill_next.add(other)
        channel = notice["channel"]
        if channel is not None:
            self.refill_next.add(channel)
            if not notice["error"] and notice.get("target_K") is not None:
                self.requested_targets[channel] = {"value": notice["target_K"], "output": notice["output"],
                                                   "since": time.monotonic()}
            elif (not notice["error"] and notice.get("active_sp_K") is not None
                  and notice.get("desired_K") is not None
                  and math.isclose(notice["active_sp_K"], notice["desired_K"], abs_tol=0.001)):
                self.requested_targets.pop(channel, None)
        if not self.controls.enabled and self.control_var.get():
            self.control_var.set(False)
        self.control_message((f"{channel}: " if channel else "") + notice["message"], notice["error"])

    def update_timing(self):
        row = self.live_row or {}
        duration = "—"
        if row.get("timestamp_utc") and row.get("sample_end_utc"):
            try:
                seconds = (parse_iso(row["sample_end_utc"]) - parse_iso(row["timestamp_utc"])).total_seconds()
                duration = f"{seconds:.2f} s"
            except ValueError:
                pass
        if self.interval.seconds < FULL_REFRESH_SECONDS:
            fast_duration = row.get("_fast_read_seconds")
            fast_text = f"{fast_duration:.2f} s" if fast_duration is not None else duration
            text = f"Fast: {self.interval.seconds:g} s · Full: {FULL_REFRESH_SECONDS:g} s · Last read: {fast_text}"
        else:
            text = f"Requested interval: {self.interval.seconds:g} s · Last scan: {duration}"
        log = "    Log: {}".format(Path(self.log_path).name) if self.log_path else ""
        self.timing_label.configure(text=text + log + "    " + self.history_note)

    def change_interval(self, text):
        try:
            seconds = self.interval.set(text)
        except ValueError:
            self.interval_note.configure(text="Enter a number of at least 2 s", fg="#ffb4a8")
        else:
            self.interval_note.configure(text=f"Applied: {seconds:g} s", fg="#a7e3c4")
        self.update_timing()


# ==========================================================================
# The window
# ==========================================================================

class MonitorApp:

    def dark_clicked(self):
        self.set_dark(bool(self.dark_var.get()))
        save_theme(THEME["dark"])

    def set_dark(self, dark):
        if THEME["dark"] == dark:
            return
        THEME["dark"] = dark
        recolor_widgets(self.root, dark)
        for empty, ticked, size in CHECKBOX_IMAGES:
            paint_checkbox_images(empty, ticked, size)
        for plot in self.plots:
            recolor_toolbar(plot.toolbar, dark)
            recolor_figure(plot.figure, dark)
            plot.canvas.draw_idle()

    def open_log_viewer(self):
        """Start dnp_logviewer.py (next to this file) as its own process; it only reads the logs."""
        viewer = Path(__file__).resolve().with_name("dnp_logviewer.py")
        if not viewer.exists():
            self.viewer_note.configure(text="dnp_logviewer.py not found in {}".format(viewer.parent), fg="#ffb4a8")
            return
        try:
            subprocess.Popen([sys.executable, str(viewer), "--base-dir", str(self.args.base_dir)],
                             start_new_session=True, stdin=subprocess.DEVNULL)
        except OSError as error:
            self.viewer_note.configure(text="Could not start the log viewer: {}".format(error), fg="#ffb4a8")
            return
        self.viewer_button.configure(state="disabled", text="Opening the log viewer ...")
        self.viewer_note.configure(text="the log viewer opens in a separate window (a few seconds)", fg="#c9d4e2")
        self.root.after(4000, self._viewer_button_ready)

    def _viewer_button_ready(self):
        self.viewer_button.configure(state="normal", text="Open log viewer:  MAS3, Lake Shore 336, and LN2")
        self.viewer_note.configure(text="opens a separate window with the saved logs, any time range", fg="#c9d4e2")

    def __init__(self, root, args, lock_handle):
        self.root = root
        self.args = args
        self.lock_handle = lock_handle
        self.closing = False
        self.force_long = self.force_short = True
        self.last_long = self.last_short = 0.0

        root.title("DNP monitor - MAS3, Lake Shore 336, and AMI 1700 (bruk800wb)")
        if args.geometry:
            root.geometry(args.geometry)
        else:
            root.geometry("1600x950")
            try:
                root.attributes("-zoomed", True)   # fill the screen (X11)
            except tk.TclError:
                pass
        root.configure(bg=PANEL_BG)
        root.protocol("WM_DELETE_WINDOW", self.close)

        top_bar = tk.Frame(root, bg=INK)
        top_bar.pack(side="top", fill="x")
        # three columns; the outer two share the spare width equally, so the button sits in the centre
        top_bar.columnconfigure(0, weight=1, uniform="side")
        top_bar.columnconfigure(2, weight=1, uniform="side")
        left_side = tk.Frame(top_bar, bg=INK)
        left_side.grid(row=0, column=0, sticky="ew")
        self.dark_var = tk.BooleanVar(master=root, value=False)
        tk.Checkbutton(left_side, text="Dark mode", variable=self.dark_var, command=self.dark_clicked,
                       bg=INK, fg="#e6edf3", activebackground=INK, activeforeground="white", selectcolor=INK,
                       font=(UI_FONT, 9, "bold"), highlightthickness=0, cursor="hand2").pack(side="left", padx=(6, 0))
        tk.Button(left_side, text="Compact view", command=self.enter_compact, font=(UI_FONT, 9, "bold"),
                  bg="white", fg=INK, activebackground="#e4ebf4", relief="flat", bd=0, padx=8, pady=0,
                  highlightthickness=1, highlightbackground="#c9d4e2", cursor="hand2").pack(side="left", padx=(12, 0))
        self.compact = None
        self.instance = False
        self.compact_links = []
        self.compact_position = None
        self.keep_on_top = tk.BooleanVar(master=root, value=True)
        self.viewer_note = tk.Label(left_side, text="opens a separate window with the saved logs, any time range",
                                    bg=INK, fg="#c9d4e2", font=(UI_FONT, 9))
        self.viewer_note.pack(side="right", padx=(8, 10))
        self.viewer_button = tk.Button(
            top_bar, text="Open log viewer:  MAS3, Lake Shore 336, and LN2", command=self.open_log_viewer,
            font=(UI_FONT, 10, "bold"), bg="white", fg=INK, activebackground="#e4ebf4", relief="flat", bd=0,
            padx=14, pady=1, highlightthickness=1, highlightbackground="#c9d4e2", cursor="hand2", width=44)
        self.viewer_button.grid(row=0, column=1, pady=3)
        tk.Label(top_bar, text="Logs: " + str(Path(args.base_dir)), bg=INK, fg="#c9d4e2",
                 font=(UI_FONT, 9)).grid(row=0, column=2, sticky="e", padx=8)

        body = tk.Frame(root, bg=PANEL_BG)
        body.pack(fill="both", expand=True, padx=4, pady=4)
        # MAS | AMC 527, Lake Shore, LN2. Starts at 40:60; match_plot_widths() then moves the
        # split so the two MAS plots together are as wide as one Lake Shore plot.
        body.columnconfigure(0, weight=400, uniform="column")
        body.columnconfigure(1, weight=600, uniform="column")
        body.rowconfigure(0, weight=1)
        self.body = body
        self._split_pending = False
        body.bind("<Configure>", lambda event: self.schedule_split())

        left = tk.Frame(body, bg=PANEL_BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 3))
        left.columnconfigure(0, weight=1)
        self.mas = []
        for row, (name, cfg) in enumerate(args.mas.items()):
            panel = MasPanel(self, left, name, cfg)
            panel.frame.grid(row=row, column=0, sticky="nsew", pady=(0 if row == 0 else 3, 0))
            left.rowconfigure(row, weight=1, uniform="mas")
            self.mas.append(panel)

        right = tk.Frame(body, bg=PANEL_BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(3, 0))
        self.awg = AwgPanel(self, right) if args.awg["enabled"] else None
        if self.awg is not None:
            self.awg.frame.pack(fill="x", pady=(0, 3))
        self.vt = VtPanel(self, right) if args.vt["enabled"] else None
        if self.vt is not None:
            self.vt.frame.pack(fill="x", pady=(0, 3))
        self.ls = LakeShorePanel(self, right)
        self.ls.frame.pack(fill="both", expand=True)
        self.ami = self.ls.ami
        self.plots = [panel.plot for panel in self.mas] + [self.ls.plot]
        if load_theme():
            self.dark_var.set(True)
            self.set_dark(True)
        self.housekeeper = Housekeeper(args.base_dir)
        self.housekeeper.start()

        root.after(UI_TICK_MS, self._tick)

    def request_redraw(self):
        self.force_long = self.force_short = True

    # ---- compact view ------------------------------------------------------------------
    # A small separate window: one row per reading (spin rate of each MAS3 with its pressures or
    # fault, bearing and drive temperatures with the heater range, LN2 level with its state).
    # Its labels follow the full window's readouts every UI tick, so the full window keeps doing
    # all the work, including logging, while it is hidden.

    def _link(self, target, source, text=None, colours=("fg",)):
        """Keep target showing source's text (optionally transformed) and colours."""
        def sync():
            value = str(source.cget("text"))
            value = text(value) if text else value
            options = ["-text", value]
            for name in colours:
                options += ["-" + name, str(source.cget(name))]   # already in the current theme
            current = [str(target.cget(name)) for name in ("text",) + tuple(colours)]
            if current != options[1::2]:
                target.tk.call(target._w, "configure", *options)
        return sync

    def _ln2_state(self, label):
        ami = self.ami

        def sync():
            latest = ami.latest
            colour = MUTED
            if latest is None:
                text = "connecting"
            elif not ami.fresh():
                text, colour = "no data: " + str(ami.lines[1].cget("text")), ERROR_RED
            else:
                alarm = str(ami.lines[2].cget("text"))
                mode, _why = ami.shown_mode()
                if alarm.startswith(("ALARM", "FILL TIMEOUT", "instrument")):
                    text, colour = alarm, ERROR_RED
                elif mode == "off":
                    text = "autofill OFF"
                elif mode == "fill":
                    text = "Fill under way"
                else:
                    state = AMI_FILL_MODES.get(latest["autofill_mode"]) or \
                        AMI_FILL_STATES.get(latest["autofill_state"], "?")
                    text = state.replace("AUTOFILL ", "autofill ")
                    if latest["autofill_state"] == 2:
                        colour = ERROR_RED
                text += " \u00b7 valve " + ("open" if latest and latest.get("valve_open") else "closed") \
                    if latest is not None and ami.fresh() and not text.startswith(("ALARM", "FILL")) else ""
            if str(label.cget("text")) != text:
                label.configure(text=text)
            if str(label.cget("fg")) != theme_color(colour):
                label.configure(fg=colour)
        return sync

    def _mas_detail(self, panel, label):
        def sync():
            fault = str(panel.fault_label.cget("text"))
            if fault:
                text, colour = fault, ERROR_RED
            else:
                bearing = str(panel.pressure_labels["bearing_mbar"].cget("text"))
                drive = str(panel.pressure_labels["drive_mbar"].cget("text"))
                text = "B {}  D {} mbar".format(bearing, drive) if (bearing, drive) != ("---", "---") else ""
                colour = MUTED
            if str(label.cget("text")) != text:
                label.configure(text=text)
            if str(label.cget("fg")) != theme_color(colour):
                label.configure(fg=colour)
        return sync

    def enter_compact(self):
        if self.compact is not None:
            return
        window = tk.Toplevel(self.root, bg="white")
        window.title("DNP monitor")
        window.resizable(False, False)
        window.protocol("WM_DELETE_WINDOW", self.leave_compact)   # closing it brings the full window back
        links = []
        value_font = (UI_FONT, 18, "bold")
        name_font = (UI_FONT, 9, "bold")
        small = (UI_FONT, 9)

        header = tk.Frame(window, bg=INK, padx=6, pady=3)
        header.pack(fill="x")
        tk.Label(header, text="DNP monitor", bg=INK, fg="white", font=(UI_FONT, 10, "bold")).pack(side="left")
        tk.Button(header, text="Full monitor", command=self.leave_compact, font=(UI_FONT, 9, "bold"),
                  bg="white", fg=INK, activebackground="#e4ebf4", relief="flat", bd=0, padx=8, pady=0,
                  highlightthickness=1, highlightbackground="#c9d4e2", cursor="hand2").pack(side="right")
        tk.Checkbutton(header, text="on top", variable=self.keep_on_top, command=self._compact_on_top,
                       bg=INK, fg="#e6edf3", activebackground=INK, activeforeground="white", selectcolor=INK,
                       font=small, highlightthickness=0, cursor="hand2").pack(side="right", padx=(0, 8))

        body = tk.Frame(window, bg="white", padx=8, pady=4)
        body.pack(fill="both")
        body.columnconfigure(1, weight=1)
        row = 0
        for panel in self.mas:
            tk.Label(body, text=panel.name, bg="white", fg=panel.color, font=name_font,
                     anchor="w").grid(row=row, column=0, columnspan=3, sticky="w", pady=(4, 0))
            value = tk.Label(body, text="---", bg="white", font=value_font, anchor="e", width=10)
            value.grid(row=row + 1, column=1, sticky="e")       # right edge in line with the temperatures
            links.append(self._link(value, panel.spin_label))
            detail = tk.Label(body, text="", bg="white", fg=MUTED, font=small, anchor="e", width=24)
            detail.grid(row=row + 1, column=2, sticky="e", padx=(6, 0))
            links.append(self._mas_detail(panel, detail))
            row += 2
        tk.Frame(body, bg="#c9d4e2", height=1).grid(row=row, column=0, columnspan=3, sticky="ew", pady=(6, 4))
        row += 1
        for channel, name, _colour in CHANNELS:
            big = self.ls.readouts[channel][0]
            tk.Label(body, text="{} ({})".format(name.capitalize(), channel), bg="white", fg=MUTED, font=small,
                     anchor="w").grid(row=row, column=0, sticky="w")
            value = tk.Label(body, text="---", bg="white", font=value_font, anchor="e", width=10)
            value.grid(row=row, column=1, sticky="e")
            links.append(self._link(value, big))
            badge = tk.Label(body, text="", bg="white", font=(UI_FONT, 8, "bold"), width=11)
            badge.grid(row=row, column=2, sticky="e", padx=(6, 0))
            links.append(self._link(badge, self.ls.heater_badges[channel],
                                    text=lambda t: t.replace("HEATER ", "heater "), colours=("fg", "bg")))
            row += 1
        if self.ami is not None:
            tk.Label(body, text="LN2", bg="white", fg=MUTED, font=small, anchor="w").grid(row=row, column=0,
                                                                                       sticky="w")
            value = tk.Label(body, text="---", bg="white", font=value_font, anchor="e", width=10)
            value.grid(row=row, column=1, sticky="e")
            links.append(self._link(value, self.ami.big))
            state = tk.Label(body, text="", bg="white", fg=MUTED, font=small, anchor="e", width=24)
            state.grid(row=row + 1, column=0, columnspan=3, sticky="e", pady=(0, 2))
            links.append(self._ln2_state(state))
            row += 2
        if self.awg is not None:
            tk.Frame(body, bg="#c9d4e2", height=1).grid(row=row, column=0, columnspan=3, sticky="ew", pady=(6, 4))
            row += 1
            tk.Label(body, text="527 GHz", bg="white", fg=MUTED, font=small, anchor="w").grid(row=row, column=0,
                                                                                           sticky="w")
            value = tk.Label(body, text="---", bg="white", font=value_font, anchor="e", width=10)
            value.grid(row=row, column=1, sticky="e")
            links.append(self._link(value, self.awg.badge))
            detail = tk.Label(body, text="", bg="white", fg=MUTED, font=small, anchor="e", width=24)
            detail.grid(row=row + 1, column=0, columnspan=3, sticky="e", pady=(0, 2))
            links.append(self._link(detail, self.awg.detail, text=lambda t: t if len(t) < 48 else t[:46] + "..."))

        if THEME["dark"]:                  # made with light-mode colours
            recolor_widgets(window, True)
        self.compact = window
        self.compact_links = links
        self.sync_compact()
        self._compact_on_top()
        if self.compact_position:
            window.geometry(self.compact_position)
        self.root.withdraw()

    def _compact_on_top(self):
        if self.compact is not None:
            try:
                self.compact.attributes("-topmost", bool(self.keep_on_top.get()))
            except tk.TclError:
                pass

    def sync_compact(self):
        for sync in self.compact_links:
            try:
                sync()
            except tk.TclError:
                pass

    def leave_compact(self):
        if self.compact is None:
            return
        try:
            self.compact_position = "+{}+{}".format(self.compact.winfo_rootx(), self.compact.winfo_rooty())
        except tk.TclError:
            pass
        self.compact.destroy()
        self.compact = None
        self.compact_links = []
        self.root.deiconify()
        self.root.lift()

    def schedule_split(self, delay=200):
        if not self._split_pending:
            self._split_pending = True
            self.root.after(delay, self.match_plot_widths)

    def match_plot_widths(self):
        """Move the MAS | right-half split so the two MAS plots together (24 h and 30 min, width
        ratios 3:2) are as wide as one Lake Shore plot. The plot margins are fixed in pixels, so
        with M + L the two canvas widths (their sum does not change with the split):
            M - MAS margins = L - Lake Shore margins."""
        self._split_pending = False
        if not self.mas or self.closing:
            return
        mas_width = self.mas[0].plot.canvas.get_tk_widget().winfo_width()
        ls_width = self.ls.plot.canvas.get_tk_widget().winfo_width()
        columns = [self.body.grid_bbox(column, 0)[2] for column in (0, 1)]
        if min(mas_width, ls_width) < 100 or min(columns) < 100:
            return
        m_left, m_right, _, _, m_gap, _ = self.mas[0].plot.margins
        l_left, l_right = self.ls.plot.margins[:2]
        total = mas_width + ls_width
        target = (total - l_left - l_right + m_left + m_right + m_gap) / 2.0
        delta = target - mas_width
        if abs(delta) <= 2:
            return
        share = min(0.7, max(0.25, (columns[0] + delta) / float(sum(columns))))
        self.body.columnconfigure(0, weight=int(round(share * 1000)))
        self.body.columnconfigure(1, weight=1000 - int(round(share * 1000)))
        self.schedule_split(400)          # check again once the figures have been resized

    def bring_to_front(self):
        """Another start on this screen: show this window instead (the compact one if it is open)."""
        if self.compact is not None:
            bring_to_front(self.compact, self.keep_on_top.get())
        else:
            bring_to_front(self.root)

    def _tick(self):
        if self.closing:
            return
        new = any([panel.tick() for panel in self.mas])
        new = self.ls.tick() or new
        if self.ami is not None:
            self.ami.tick()
        if self.awg is not None:
            self.awg.tick()
        if self.vt is not None:
            self.vt.tick()
        for plot in self.plots:
            plot.tick()
        if self.compact is not None:
            self.sync_compact()
        serve_instance(self.instance, self.bring_to_front)
        now = time.monotonic()
        long = self.force_long or now - self.last_long >= LONG_REDRAW_S
        short = long or self.force_short or (new and now - self.last_short >= SHORT_REDRAW_S)
        if long or short:
            epoch = time.time()
            for panel in self.mas:
                panel.update_plots(long, short, epoch)
            self.ls.update_plots(long, short, epoch, self.ls.plot.follow_live)
            for plot in self.plots:
                plot.canvas.draw_idle()
            if long:
                self.last_long = now
            self.last_short = now
            self.force_long = self.force_short = False
        self.root.after(UI_TICK_MS, self._tick)

    def close(self):
        if self.closing:
            return
        self.closing = True
        self.housekeeper.stop()
        self.ls.stop()
        if self.ami is not None:
            self.ami.stop()
        if self.awg is not None:
            self.awg.stop()
        if self.vt is not None:
            self.vt.stop()
        for panel in self.mas:
            panel.stop()
        self.ls.thread.join(timeout=self.args.timeout + 3)
        for panel in self.mas:
            panel.poller.join(timeout=2 * MAS_REQUEST_TIMEOUT_S + 2)   # includes the logout
        if self.ami is not None:
            self.ami.poller.join(timeout=12)
        if self.awg is not None and self.awg.poller is not None:
            self.awg.poller.join(timeout=2 * AWG_STATUS_TIMEOUT_S + 12)
        if self.lock_handle is not None:
            self.lock_handle.close()
            self.lock_handle = None
        print("Stopped.", file=sys.stderr)
        self.root.destroy()


# ==========================================================================
# One window per screen (the same code is in dnp_logviewer.py)
# ==========================================================================

def display_name():
    display = os.environ.get("DISPLAY", "")
    return display[:-2] if display.endswith(".0") else display


def instance_address(name):
    """Linux abstract socket, one per program, user and X display; the kernel frees it when the
    program ends, so a crash leaves nothing behind."""
    return "\0dnp_{}:{}:{}".format(name, os.getuid(), display_name())


def claim_instance(name):
    """A listening socket if no copy of <name> is open on this screen, else None."""
    if not sys.platform.startswith("linux") or not hasattr(socket, "AF_UNIX"):
        return False                 # no check possible here: always the first copy
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(instance_address(name))
    except OSError:
        server.close()
        return None
    server.listen(4)
    server.setblocking(False)
    return server


def raise_running_copy(name, timeout=15.0):
    """Ask the copy of <name> open on this screen to come to the front; True if it answered."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(instance_address(name))
            client.sendall(b"raise\n")
            return client.recv(16).startswith(b"ok")
    except OSError:
        return False


def serve_instance(server, on_raise):
    """Answer pending 'raise' requests (called from the Tk loop; never blocks for long)."""
    if not server:
        return
    while True:
        try:
            conn, _ = server.accept()
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            return
        try:
            conn.settimeout(1.0)
            if conn.recv(16).startswith(b"raise"):
                on_raise()
                conn.sendall(b"ok\n")
        except OSError:
            pass
        finally:
            conn.close()


def bring_to_front(window, keep_on_top=False):
    try:
        window.deiconify()
        window.lift()
        window.attributes("-topmost", True)
        window.after(400, lambda: window.attributes("-topmost", bool(keep_on_top)))
        window.focus_force()
    except tk.TclError:
        pass


# ==========================================================================

def acquire_lock(base_dir):
    Path(base_dir).mkdir(parents=True, exist_ok=True)
    handle = open(str(Path(base_dir) / LOCK_NAME), "a+")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.seek(0)
        owner = handle.read().strip()
        handle.close()
        return None, owner
    handle.seek(0)
    handle.truncate()
    handle.write("pid {} on {} display {} started {}\n".format(
        os.getpid(), socket.gethostname(), display_name() or "?", datetime.now().isoformat(timespec="seconds")))
    handle.flush()
    return handle, ""


def parse_args():
    parser = argparse.ArgumentParser(description="MAS3 and Lake Shore 336 monitor.")
    parser.add_argument("--base-dir", default=BASE_DIR, help="folder for logs and config (default: %(default)s)")
    parser.add_argument("--config", default=None,
                        help="config file (default: <base-dir>/{})".format(CONFIG_NAME))
    parser.add_argument("--interval", type=positive_seconds, default=DEFAULT_INTERVAL_SECONDS,
                        help="Lake Shore fast interval in seconds (default 3, minimum 2; full refresh minimum: 5)")
    parser.add_argument("--timeout", type=positive_seconds, default=5.0, help="Lake Shore socket timeout (s)")
    parser.add_argument("--geometry", default="", help="window size, e.g. 1700x950 (default: fill the screen)")
    args = parser.parse_args()
    if args.interval < MIN_INTERVAL_SECONDS:
        parser.error("--interval must be at least {:g} seconds".format(MIN_INTERVAL_SECONDS))
    args.config = args.config or str(Path(args.base_dir) / CONFIG_NAME)
    return args


def main():
    args = parse_args()
    root = tk.Tk()
    try:
        args.mas, lakeshore, args.ami, created, ami_added, args.awg, args.vt = load_config(args.config)
    except ConfigError as error:
        print("Configuration error: {}".format(error), file=sys.stderr)
        root.withdraw()
        messagebox.showerror("DNP monitor - configuration error",
                             "{}\n\nFix the file and start the monitor again.".format(error))
        root.destroy()
        return 2
    args.ls_host, args.ls_port = lakeshore["host"], lakeshore["port"]
    args.ls_hold_minutes = lakeshore["hold_minutes"]
    if created:
        print("Wrote a default configuration file: {}".format(args.config), file=sys.stderr)
    elif ami_added:
        print("Added an [AMI1700] section to {}".format(args.config), file=sys.stderr)

    instance = claim_instance("monitor")
    if instance is None:
        root.destroy()
        if raise_running_copy("monitor"):
            print("The DNP monitor is already open on this screen: brought it to the front.", file=sys.stderr)
            return 0
        root = tk.Tk()
    lock_handle, owner = acquire_lock(args.base_dir)
    if lock_handle is None:
        root.withdraw()
        messagebox.showerror("DNP monitor already running",
                             "Another copy of the DNP monitor is already running ({}).\n\n"
                             "Close that window first; only one copy may log at a time.".format(owner or "owner unknown"))
        root.destroy()
        return 1
    app = MonitorApp(root, args, lock_handle)
    app.instance = instance

    def on_signal(signum, frame):
        root.after(0, app.close)

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    root.mainloop()
    return app.ls.result[0]


if __name__ == "__main__":
    sys.exit(main())
