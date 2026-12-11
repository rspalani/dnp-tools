#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dnp_viewer.py  -  plot a DNP frequency profile from a run file of dnp_core.py
(system Python 3.6+, numpy, matplotlib; tkinter for the window)

    python3 dnp_viewer.py RUNFILE [--ppm 37] [--width 20] [--mode extreme|max|sum|FID(t0)]
                               [--interval 15] [--once] [--csv]

RUNFILE is <dataset>/dnp_runs/<run id>/run.txt, written by the acquisition
scripts (fs_p1.py, fs_bdpa.py, fs_nox.py through /opt/dnptools/dnp_core.py).
Run files of the earlier scripts, <dataset>/fs_<name>_live_run_<START_EXPNO>.txt,
are read as well. For every record listed in the run file, the script reads the
processed spectrum (pdata/1/1r, 1i and procs) and NS (acqus), and takes one
intensity per record from a window of --width ppm centred at --ppm (the whole
spectrum if the run file has peak_ppm = none):
    extreme : the point with the largest |value|, sign kept (default)
    max     : the largest value (for magnitude spectra, 'mc')
    sum     : the sum of the points in the window
    FID(t0) : the start of the raw FID instead of the spectrum (see below;
              on a shell command line write --mode 'FID(t0)' or --mode fid)
Intensities are divided by NS (FID(t0) by NS*RG). If the run has start OFF records, the profile
is plotted as I_on/I_off - 1, each set (REPEATS > 1) against the start OFF of
the same set; otherwise as intensity per scan. End OFFs are reported relative
to the start OFF of their set.

The expnos are looked for in the dataset that contains the dnp_runs folder, so
a dataset copied or moved together with its dnp_runs folder is read from its
new place; for an older run file, in dataset_dir from the run file.

The defaults for --ppm, --width and --mode come from the run file. The plot is
refreshed every --interval s, also after the run has ended, so that data
reprocessed in TopSpin show up; the window stays open until it is closed.
--once draws a single time and exits. Every update also writes plot.png and
values.tsv next to run.txt (<RUNFILE without .txt>_plot.png and _values.tsv
for an older run file). Without a display, only these files are written, and
the script exits once the run has ended.

Window: profile, spectrum side, and controls
    The window shows the profile on the left and one record on the spectrum
    side on the right, with a divider that can be dragged; the controls of
    the spectrum side are in a strip along the bottom ('Hide controls' under
    the spectrum hides them). 'Hide spectrum' (top bar) hides the whole
    spectrum side with its controls, leaving the profile across the window.

    Above the profile, the status of the run: a blinking red dot with
    'Experiment running' while the run goes on (with the record reached out of
    those planned, from settings.txt in the run folder, and the expected end),
    'Finished' when dnp_core.py has written '# end: complete', 'Stopped before
    the end' in red when the run was aborted or stopped from TopSpin, and an
    amber 'No new record for N min' when the run file has no end line but has
    not grown for much longer than usual. 'Live' refreshes the window every
    --interval s; it is off from the start for a run that has ended, and turns
    itself off when the run ends ('Refresh' updates the window once, e.g. after
    reprocessing; ticking 'Live' again keeps it on). Below that, the run, the
    intensity measure and processing, the OFF records and any warnings, one row
    each.

    ABORT RUN (red, beside 'Live') appears only while this run is the one in
    progress on this computer (/opt/nmrdata/dnp_active.json, kept fresh by
    dnp_core.py). After a first confirmation it sends 'stop' to the AWG
    (awg_cmd.py) and writes abort.request into the run folder; dnp_core.py stops
    the acquisition in TopSpin within a second and writes the end line. A second
    question then offers to move the run folder and its expnos to
    <dataset>/dnp_trash/<time>_<run id>/ (deleted for good after 30 days; a
    README.txt there says how to restore it). The status row also shows the next
    queued run, or that the queue is paused.

    The spectrum side shows the latest record while 'Follow latest' is
    ticked. Choosing a record in its list ('Record'), clicking a point of the
    profile (or of the FID phase), or '< Prev' and 'Next >' (also Page Up and
    Page Down) show another record and untick it; so does touching a phase,
    baseline or window control, so that a new record does not replace the one
    being worked on. Ticking it again shows the latest record. Moving between
    records keeps the zoom. 'Spectrum' and 'FID start' switch between the
    spectrum and the start of the FID (FID start whenever the mode is switched
    to FID(t0)). The size and position of the window, the divider, and whether
    the spectrum side is shown are saved in ~/.config/fs_plot/window.txt when
    the window is closed, and the next viewer opens the same way.

    These settings can be tried on the record shown, with the record as
    processed by TopSpin drawn in grey for comparison:
      - a zero- and first-order phase correction (PH0 and PH1 in degrees; PH1
        is the change across the full spectral width, PH0 the correction at
        the pivot, which is set by a left click in the spectrum);
      - magnitude mode, |1r + i*1i|, instead of the phase correction;
      - a polynomial baseline correction;
      - the intensity window (centre and width, or the whole spectrum) and the
        intensity mode; dragging with the right mouse button in the spectrum
        sets the window, a right click moves it there.
    'Apply to all records' applies them to every record, including later ones,
    and redraws the main window; 'Changes not applied yet' next to it means the
    settings shown differ from the applied ones. The y axis is rescaled to the visible traces
    when the record, magnitude, baseline, or (with baseline) the window changes;
    while PH0, PH1, or the pivot are adjusted it is held, so that successive
    phase changes can be compared ('Fit y' rescales it at any time).

    'Also plot: window integral' (main window) adds the integral of
    the same window, with the same corrections, as a second series: the sum of
    the points times the point spacing in ppm, per scan. With start OFFs it is
    plotted as integral_on/integral_off - 1 on the same axis as the peak
    values; otherwise on a right-hand axis. It is not shown separately when the
    intensity mode is 'sum', which is already that integral up to the point
    spacing. The TSV always has the columns integral_per_scan and y_integral.

    Phase and magnitude are computed from 1r and 1i; TopSpin's data are not
    changed. The phase correction is a correction on top of TopSpin's
    processing (efp; absn) and is applied to the records processed with the
    same PHC0/PHC1 as the record it was set on; records processed with other
    values are shown as processed. The settings are kept in phase.txt next to
    run.txt, so that a reopened viewer uses them, and the TopSpin script
    fs_rephase.py can apply the phase to the data themselves. A window given
    with --ppm, --width or --mode takes precedence over the one in phase.txt
    until a window is applied in the spectrum pane.

    The baseline correction fits a polynomial of the chosen order to the
    points outside the intensity window, leaving out peaks: points more than
    3 robust standard deviations from the fit, and 0.25 % of the spectrum on
    either side of them, are excluded and the fit is repeated until the
    excluded points no longer change. It cannot remove a baseline that is
    distorted across the whole spectrum.

FID(t0) mode
    For each record the raw fid is read (acqus: DTYPA 0 = int32, multiplied by
    2**NC, or 2 = float64; BYTORDA 0 = little-endian, 1 = big-endian) as complex
    points c = f[0::2] + i*f[1::2]. With g = ceil(GRPDLY), the first point after the
    group delay of the digital filter, the value is mean(|c[g:g+N]|) or, with the
    linear fit, a straight line fitted to |c[g:g+N]| against the point index and
    evaluated at t = GRPDLY, the time origin (up to one dwell before g); either is
    divided by NS*RG. N (default 4) and the fit are set in the spectrum pane
    next to the mode and applied with it. The value depends on none of the phase,
    magnitude, baseline and window settings; these are disabled in the spectrum
    controls while the mode is FID(t0), and choosing another mode there enables them
    again (they still set the spectrum shown and the window integral). A record
    whose acqus has no GRPDLY, or a negative one, gets no value, with a warning
    in the plot, the TSV, the CSV and the viewer's output. In this mode the
    right-hand panel of plot.png shows the start of the latest FID, with GRPDLY, g
    and the N points marked, as does 'FID start' in the window for the record shown.

    The FID phase is arg(mean(c[g:g+N])) in degrees, relative to the median over
    all ON records (the median is taken about their circular mean, so the step at
    +/-180 deg does not matter) and wrapped to (-180, 180]. 'Show the FID phase'
    (main window) plots it against the mm-wave frequency in a panel below the
    profile, in any mode.

Exports (copied to /opt/nmrdata/export)
    'Export' (main window): choose PNG (default, 300 dpi), EPS, SVG or PDF and press
    'Plot' to write profile.png (.eps, .svg, .pdf) next to run.txt (<RUNFILE without
    .txt>_profile.png for an older run file), overwriting the previous one: the
    profile as shown (with the window integral and the FID phase if these are
    shown), without the lines above the plot, the grid or the marker of the latest
    record, over the whole profile, 7 in wide (the full page width of ACS
    journals; Elsevier's is 190 mm) and as high as the window's profile is in
    proportion (2 to 5 in). In the EPS the text is Helvetica text (editable in
    Illustrator), each trace is one path and each marker its own path, and nothing is
    clipped to the axes, so that Illustrator shows no clipping masks. The SVG and
    the PDF keep the text as text.
    Every export (plot or CSV) is also copied to /opt/nmrdata/export/<run id>.<ext>,
    replacing an earlier export of the same run in the same format, so that it can
    be fetched from one folder.

CSV export
    'CSV' (main window), or --csv, writes records.csv next to run.txt
    (<RUNFILE without .txt>_records.csv for an older run file) with one row per
    record: expno, set, kind, label, mm-wave frequency, acquisition time (acqus
    DATE), NS, RG, GRPDLY, the plotted values (intensity_per_scan in the mode and
    window shown, ppm_of_point, y as plotted, integral_per_scan and y_integral, as in
    values.tsv), |FID(t0)| per NS*RG as the mean and as the linear fit, the FID
    phase (relative and absolute), and the real and magnitude integrals of the
    current window per scan, with the applied phase and baseline settings.
    Lines starting with '# key: value' give the mode, the window, the meaning of
    each value column and the settings (MATLAB: readtable(f, 'CommentStyle', '#');
    pandas: read_csv(f, comment='#')). With --csv the file is rewritten whenever the
    PNG and TSV are (without the copy to /opt/nmrdata/export).

Build-up runs
    A run file with '# type = buildup' (written by bu.py through dnp_core.py) has
    one record per build-up time D1 (eighth column), ON (microwaves on) or OFF.
    The window and plot.png then show the intensity per scan (or FID(t0) per
    NS*RG) of the ON and OFF records against D1, each series of each set with a
    fitted curve, chosen with 'Fit' (main window):
      mono-exponential               S_inf*(1 - exp(-D1/T_B))   (default)
      mono-exponential, free start   S_inf - (S_inf - S_0)*exp(-D1/T_B), for a
                                     saturation that leaves S_0
      stretched exponential          S_inf*(1 - exp(-(D1/T_B)^beta)), beta 0.1 to 3
      bi-exponential                 S_1*(1 - exp(-D1/T_1)) + S_2*(1 - exp(-D1/T_2))
    The fits are least squares weighted by NS (the noise of an intensity per scan
    goes as 1/sqrt(NS)), with standard errors from the scatter about the fit. For
    each fit the largest signal per square root of the build-up time, S/sqrt(D1),
    is given with the D1 where it occurs (1.26 T_B for the mono-exponential; for
    the free start, from the rise above S_0); with ON and OFF in the same set,
    also the ratios S_inf(ON)/S_inf(OFF) and of these maxima. With ON and OFF
    shown, OFF is on a right-hand axis; 'normalized' divides each series by its
    fitted S_inf instead, on one axis, to compare the build-up times. 'log D1'
    makes the D1 axis logarithmic. The record pane, its phase, baseline and
    window settings, FID(t0), the FID phase and the exports work as for a
    profile; the window integral is not plotted. values.tsv then has the D1 and
    the fitted value of each record and the fit results in its header,
    records.csv a d1_s column, and 'Export: Plot' writes buildup.png (.eps, ...).
    The expected end of a running build-up is the sum of the expected durations
    of the records still to come (from settings.txt), and the run counts as
    quiet only when the next record is overdue. A build-up at several
    frequencies (FREQS in the settings; '# set_cw' in run.txt) has one set per
    frequency; each series is named by its frequency (and power, where they
    differ), and the 'repeats' error bars average over the repeats of the same
    frequency.

Decay runs
    A run file with '# type = decay' (written by decay.py through dnp_core.py) has a
    reference record with the microwaves on, acquired at the end of the polarization,
    and the decay records after the microwaves went off, each with its time t after
    'stop' (ninth column; the target time in the tenth). The window and plot.png then
    show the intensity per scan (or FID(t0) per NS*RG) against t, the reference as a
    diamond at t = 0 (at the left edge with 'log t'), each set with a fitted curve,
    chosen with 'Fit':
      mono-exponential        S_eq + (S_0 - S_eq)*exp(-t/T1)   (default)
      stretched exponential   S_eq + (S_0 - S_eq)*exp(-(t/T1)^beta), beta 0.1 to 3
      bi-exponential          S_eq + S_1*exp(-t/T_1) + S_2*exp(-t/T_2)
    Each record's pulse leaves cos(flip angle) of the polarization, so the k-th record
    sees cos^k times the deviation from S_eq it would have without the earlier
    pulses; the fit includes this (for the mono-exponential exactly, with the thermal
    polarization that the pulses also take), with the flip angle from the run file
    or the 'flip angle' field in the row below the top bar. The plot shows the fitted
    curve as sampled (solid) and the decay without the pulses' losses (dotted), which
    is the one T1 describes. 'S_eq' in the same row fixes the equilibrium level (in
    the units of the plot, intensity per scan or FID(t0) per NS*RG), for a decay that
    was not followed long enough to fit it; empty, it is fitted. The fits, standard
    errors, error bars, 'normalized' (dividing by the fitted S_0), and the exports
    work as for a build-up; the ratio S_0/S_eq is the enhancement retained at t = 0
    over the equilibrium level. values.tsv has t and the fitted value of each record,
    records.csv d1_s, t_s, and target_s columns, and 'Export: Plot' writes decay.png
    (.eps, ...). The 'Timing' row reports how well the records met their target times.

Power-dependence runs
    A run file with '# type = powdep' (written by powdep.py) is a profile at one frequency
    in which the AWG drive voltage changes from record to record; the eighth column holds
    the voltage, and the header the source's calibration (cal_mV, cal_mW, cal_freq_GHz,
    full_power_V; awg_power_cal.txt next to this file is used for a run file without
    them). Each ON record is plotted against the fraction of the power at full drive,
    P/P_full, from a monotone cubic interpolation of the calibration, with the power in
    mW (the calibration's, valid at its frequency) under each tick and the drive voltage
    of each point along the top; '√P' plots against sqrt(P/P_full) instead. y is as for
    a profile: I_on/I_off - 1 with the start OFF of the set (the intensity per scan
    without one). 'Fit' fits a saturation curve, y = A*P/(P + P_half) (y_0 + A*P/(P +
    P_half) for intensities), to each set (to the means with 'repeats'), or none; the
    rows above the plot give A, P_half as a fraction and in mW, and the share of A reached
    at full power. values.tsv adds drive_V, power_fraction, power_mW_cal, and y_fit,
    records.csv the first three, and 'Export: Plot' writes powdep.png (.eps, ...).

Chirp grids
    A run file with '# type = chirp2d' (written by chirp2d.py) has, per set, one CW record
    (label cw, width 0) and one record per chirp of a grid of chirp widths (eighth column,
    MHz) and chirp times (ninth column, us) at one centre frequency. The plot is a map:
    chirp width across (logarithmic; 'log width' off for linear), chirp time up
    (logarithmic), one cell per chirp of the grid with its value written in it, empty
    until it is measured and hatched if it is not in the plan ('# chirps' in the run
    file, e.g. cells left out by RATE_RANGE); dashed lines of constant sweep rate,
    rate = width/time (2 x width/time for the V shapes), labelled in MHz/us; the latest
    chirp outlined in red. 'Map' sets the colour: I_chirp/I_CW (= eps_chirp/eps_CW, the
    intensity over that of the CW record of the set; needs no OFF record; diverging
    colours about 1) or I_on/I_off - 1 (with the start OFF of the set or the OFF reference;
    the intensity per scan without either). With several sets each cell is the mean over
    them (with 'repeats' +/- its standard error, with 'noise floor' the combined sigma).
    A click in a cell shows its latest record on the spectrum side. values.tsv adds
    width_MHz, time_us, rate_MHz_per_us, ratio_to_cw, and cw_expno, records.csv the first
    three, and 'Export: Plot' writes chirp2d.png (.eps, ...).

On/off loops
    A run file with '# type = onoff' (written by onoff.py) has one ON and one OFF record
    per cycle (the set column). The plot is I_on/I_off - 1 of each cycle, with the OFF of
    the same cycle, against the quantity chosen under 'x axis' (onoff_x in phase.txt):
    the bearing or drive temperature (Lake Shore 336 inputs A and B), the spin rate of a
    MAS3 controller, or the time. Each x is the mean of the DNP monitor's readings over
    the cycle, from the zg of its first record (the 'zg=' field of run.txt, else log.txt)
    to the end of its last, with a horizontal bar from the minimum to the maximum. The
    readings come from <monitor_dir>/lakeshore336_logs (full and _fast files, .gz too)
    and <monitor_dir>/mas_logs/<controller>/ (monitor_dir from the run file, or
    --monitor-dir). Values of cycles that are over (the logs go past them, or they are
    10 min old) are written to temps.tsv in the run folder, per record and per cycle
    (mean, min, max, sd, n of each quantity), and read back from there, so a copy of the
    dataset without the logs shows the same plot. A panel below shows the enhancement
    and the logged temperatures (or the spin rate) against the time, with the cycles
    shaded. 'End loop' (beside ABORT RUN, while the loop runs on this computer) writes
    end_loop.request into the run folder: dnp_core.py ends the loop, complete, before the
    next cycle. values.tsv has one row per cycle; 'Export: Plot' writes onoff.png (.eps, ...).

OFF reference (profile, power-dependence, and chirp runs)
    A run file with '# off_ref = <dataset>/<expno>' (OFF_REF in the settings) takes I_off
    from that record, processed with the same viewer settings as the run's own records,
    for every set; start and end OFF records of the run are then listed as checks, each
    as a multiple of the reference. If the folder is not where the run file says, a
    dataset of the same name next to the run's dataset is used (a copied data
    directory). A reference without a usable value is reported and the start OFF of
    each set is used instead.

Error bars ('Error bars' in the main window; error_bars in phase.txt)
    noise floor  +/-1 sigma of each record from the noise of its own spectrum: the
                 points outside the intensity window (the whole spectrum if there is
                 none) less a cubic, with peaks excluded as in the baseline fit, or the
                 ppm range given in the row below the top bar, less a straight line;
                 the spectrum is taken with the applied phase, magnitude and baseline
                 settings. 'sum' and the window integral: the sigma of a sum of the m
                 points of the window, from sigma and the autocorrelation of the noise
                 (zero filling and apodization correlate neighbouring points);
                 'extreme' and 'max': sigma of one point, an upper bound (when the peak
                 top spans several points the maximum scatters less, by up to a factor
                 of about 1.5 for white noise); FID(t0): from the noise of the last
                 quarter of the fid (sigma/sqrt(N) for the mean, the extrapolation error
                 of the line for the fit). Divided by NS (FID(t0): NS*RG); for
                 I_on/I_off - 1 combined with the sigma of the start OFF of the set.
    repeats      the mean of the records at the same frequency (profile) or D1
                 (build-up, ON and OFF separately) over the sets (and a D1 repeated in
                 D1_LIST), or of the k-th record of each set (decay), +/- its standard
                 error, std/sqrt(n); one series instead of one per set. A point from one
                 record has no bar.
    For build-ups and decays, 'weight the fits by 1/sigma^2' (fit_sigma) fits with these sigmas
    instead of NS and takes the standard errors from them; chi2/dof then compares the
    scatter with the error bars (about 1 if the noise explains it). With repeats, this
    needs at least 3 records at every D1 (every time); otherwise the fit stays weighted by NS. With
    error bars on, values.tsv and records.csv get the sigma (or mean, standard error,
    and number of records) of each record; with them off, the files are as before.

The terminal command that reopens this plot for this run file (including any
--ppm, --width, --mode and --csv given) is shown in the window title, in the
'Reopen' field of the top bar (to copy), along the bottom of plot.png, and in the
viewer's output (viewer.log when the acquisition script started the viewer).
plot.png keeps its layout: the profile and the latest spectrum (or FID start).
"""
import argparse
import csv
import io
import json
import logging
import math
import os
import re
import shlex
import shutil
import sys
import time
import warnings
from collections import OrderedDict

import numpy as np
import matplotlib
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator, FixedLocator, FixedFormatter, NullLocator
from matplotlib.backends.backend_agg import FigureCanvasAgg

try:
    import tkinter as tk
    import tkinter.font as tkfont
    from tkinter import ttk
except ImportError:          # no python3-tk: files only
    tk = ttk = tkfont = None


# --------------------------------------------------------------------------
# Run in progress, queue, ABORT, trash (the same files as dnp_core.py)
# --------------------------------------------------------------------------
ACTIVE_PATH    = "/opt/nmrdata/dnp_active.json"   # the run in progress (dnp_core.py)
ACTIVE_STALE_S = 600                              # older heartbeat: not running
QUEUE_PATH     = "/opt/nmrdata/dnp_queue/queue.json"
INDEX_PATH     = "/opt/nmrdata/dnp_runs.tsv"
ABORT_NAME     = "abort.request"                  # read by dnp_core.py every second
ABORT_WAIT_S   = 120                              # how long to wait for dnp_core.py to confirm
AWG_CMD_PATH   = "/opt/dnptools/awg_cmd.py"
TRASH_SUBDIR   = "dnp_trash"
TRASH_INDEX    = "/opt/nmrdata/dnp_trash.tsv"
TRASH_DAYS     = 30


def read_json(path, default):
    try:
        with open(path) as fh:
            return json.load(fh)
    except Exception:
        return default


def active_here(runpath):
    """The run in progress (from ACTIVE_PATH) if it is the run of runpath and its
    heartbeat is fresh; else None. Only then can the run be aborted from here."""
    try:
        if time.time() - os.path.getmtime(ACTIVE_PATH) > ACTIVE_STALE_S:
            return None
    except OSError:
        return None
    act = read_json(ACTIVE_PATH, None)
    if not isinstance(act, dict):
        return None
    try:
        same = os.path.samefile(act.get("run_dir", ""), os.path.dirname(os.path.abspath(runpath)))
    except OSError:
        same = False
    return act if same else None


def queue_state():
    q = read_json(QUEUE_PATH, {})
    if not isinstance(q, dict):
        q = {}
    return q.get("entries") or [], bool(q.get("paused")), q.get("pause_reason", "")


def queue_text():
    """One line on the queue for the status row ('' if it is empty)."""
    entries, paused, _ = queue_state()
    if not entries:
        return ""
    e = entries[0]
    nxt = "%s %s" % (e.get("cmd", "?"), e.get("label", "?"))
    if paused:
        return "queue PAUSED: %d run(s) waiting ('dnpq' in TopSpin resumes it)" % len(entries)
    return "next in queue: %s%s" % (nxt, " (+%d more)" % (len(entries) - 1) if len(entries) > 1 else "")


def who_am_i():
    import getpass
    import socket
    try:
        user = getpass.getuser()
    except Exception:
        user = "?"
    return "%s@%s%s at %s" % (user, socket.gethostname(),
                              (" " + os.environ["DISPLAY"]) if os.environ.get("DISPLAY") else "",
                              time.strftime("%Y-%m-%d %H:%M:%S"))


def send_awg_stop():
    """Sends 'stop' to the AWG with awg_cmd.py. Returns (ok, text)."""
    import subprocess
    try:
        p = subprocess.run([sys.executable, AWG_CMD_PATH, "stop"], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=30)
        out = p.stdout.decode("utf-8", "replace").strip().splitlines()
        return p.returncode == 0, (out[-2] if len(out) > 1 else (out[-1] if out else ""))
    except Exception as ex:
        return False, str(ex)


def purge_trash():
    """Deletes trashed runs older than TRASH_DAYS (listed in TRASH_INDEX); only folders
    inside a dnp_trash folder are ever deleted. Same rule as dnp_core.py."""
    try:
        with open(TRASH_INDEX) as fh:
            lines = fh.read().splitlines()
    except OSError:
        return
    keep, changed = [], False
    for line in lines:
        parts = line.split("\t")
        if line.startswith("#") or len(parts) < 3:
            keep.append(line)
            continue
        try:
            t_trash = float(parts[0])
        except ValueError:
            keep.append(line)
            continue
        path = parts[2]
        if not os.path.isdir(path):
            changed = True
            continue
        if (time.time() - t_trash < TRASH_DAYS * 86400
                or os.path.basename(os.path.dirname(os.path.normpath(path))) != TRASH_SUBDIR):
            keep.append(line)
            continue
        try:
            shutil.rmtree(path)
            changed = True
        except OSError:
            keep.append(line)
    if changed:
        try:
            with open(TRASH_INDEX, "w") as fh:
                fh.write("\n".join(keep) + ("\n" if keep else ""))
        except OSError:
            pass


def trash_run(runpath, first, last, who):
    """Moves the run folder and the expnos first..last of its dataset into
    <dataset>/dnp_trash/<time>_<run id>/ (a new folder every time, so names never clash),
    with a README.txt on how to restore them. Returns (folder, expnos moved, purge date)."""
    run_dir = os.path.dirname(os.path.abspath(runpath))
    if os.path.basename(os.path.dirname(run_dir)) != "dnp_runs":
        raise ValueError("%s is not a run folder in dnp_runs" % run_dir)
    ds_root = os.path.dirname(os.path.dirname(run_dir))
    run_id = os.path.basename(run_dir)
    meta = read_run(runpath)[0]
    base = os.path.join(ds_root, TRASH_SUBDIR, "%s_%s" % (time.strftime("%Y%m%d-%H%M%S"), run_id))
    item, k = base, 2
    while os.path.exists(item):
        item, k = "%s_%d" % (base, k), k + 1
    os.makedirs(os.path.join(item, "expnos"))
    moved = []
    for e in range(first, last + 1):
        src = os.path.join(ds_root, str(e))
        if os.path.isdir(src):
            os.rename(src, os.path.join(item, "expnos", str(e)))
            moved.append(e)
    os.rename(run_dir, os.path.join(item, run_id))
    t = time.time()
    purge = time.strftime("%Y-%m-%d", time.localtime(t + TRASH_DAYS * 86400))
    with open(os.path.join(item, "README.txt"), "w") as fh:
        fh.write("Run %s, aborted and moved here from the viewer by %s.\n"
                 "Expnos moved: %s (of %d-%d).\n"
                 "Deleted for good on or after %s (%d days), by the next run or viewer that cleans the trash.\n\n"
                 "To restore it before then:\n"
                 "    mv '%s'/expnos/* '%s'/\n"
                 "    mv '%s' '%s'/dnp_runs/\n"
                 "    rm -r '%s'\n"
                 % (run_id, who, ", ".join(str(e) for e in moved) or "none", first, last, purge, TRASH_DAYS,
                    item, ds_root, os.path.join(item, run_id), ds_root, item))
    try:
        new = not os.path.exists(TRASH_INDEX)
        with open(TRASH_INDEX, "a") as fh:
            if new:
                fh.write("# trashed_epoch\ttrashed\tfolder\trun_id\tby\n")
            fh.write("%.0f\t%s\t%s\t%s\t%s\n" % (t, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)),
                                                 item, run_id, who.replace("\t", " ")))
    except OSError:
        pass
    try:
        with open(INDEX_PATH, "a") as fh:
            fh.write("\t".join([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)), "trash",
                                "moved to %s; deleted after %s" % (item, purge), run_id,
                                meta.get("label", ""), meta.get("sample", ""), ds_root,
                                "%d-%d" % (first, last), item, who.split("@")[0],
                                meta.get("type", "fs")]) + "\n")
    except OSError:
        pass
    purge_trash()
    return item, moved, purge


# --------------------------------------------------------------------------
# Run file
# --------------------------------------------------------------------------
EDITS_PATH = "/opt/nmrdata/dnp_run_edits.tsv"   # corrections saved by dnp_runs.py (run.txt is never changed)
RUN_TYPE_NAME = {"fs": "frequency profile", "buildup": "build-up", "decay": "decay",
                 "powdep": "power dependence", "chirp2d": "chirp grid", "onoff": "on/off loop"}


def rotor_name(text):
    """A rotor label as the rotor log's sheet names: c-1-3, c1-3 -> C1-3; ZrO2 -> zirconia."""
    t = (text or "").strip()
    m = re.match(r"^([a-z]{1,3})-?(\d+)[-_](\d+)$", t, re.I)
    if m:
        return "%s%s-%s" % (m.group(1).upper(), m.group(2), m.group(3))
    if re.match(r"^(zirconia|zro2)$", t, re.I):
        return "zirconia"
    return t


def parse_conditions(text):
    """(rotor, MAS kHz, temperature) from the free text of run.txt's conditions
    (same rules as dnp_runs.py / dnp_catalog.py)."""
    text = text or ""
    rotor = ""
    m = re.search(r"\b([a-z]{1,3})-?(\d+)[-_](\d+)\b", text, re.I)
    if m:
        rotor = rotor_name(m.group(0))
    elif re.search(r"zirconia|ZrO2", text, re.I):
        rotor = "zirconia"
    m = re.search(r"(\d+(?:\.\d+)?)\s*kHz", text, re.I)
    mas = ("%g" % float(m.group(1))) if m else ""
    m = re.search(r"(\d+(?:\.\d+)?)\s*K\b", text)
    temp = ("%g K" % float(m.group(1))) if m else (
        "RT" if re.search(r"(?<![A-Za-z])RT(?:\b|(?=expt))|room\s*temp", text, re.I) else "")
    return rotor, mas, temp


def run_edits(run_id, path=EDITS_PATH):
    """{field: value} of the newest corrections of a run in dnp_run_edits.tsv ({} if none)."""
    out = {}
    try:
        with io.open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                f = line.rstrip("\n").split("\t")
                if not line.startswith("#") and len(f) >= 6 and f[2] == run_id:
                    out[f[3]] = f[5]
    except (IOError, OSError):
        pass
    return out


def apply_run_edits(meta, runpath):
    """Puts the corrected sample, rotor, MAS rate and temperature (dnp_runs.py's edits, else
    what run.txt's conditions say) into meta: sample, rotor, mas_khz, temp, and conditions
    rewritten as 'C1-3 rotor, 13 kHz MAS, RT'. run.txt's own text stays in conditions_runtxt."""
    if "conditions_runtxt" in meta:
        return meta
    run_id = meta.get("run_id") or run_label(runpath)
    ed = run_edits(run_id)
    rotor, mas, temp = parse_conditions(meta.get("conditions", ""))
    meta["conditions_runtxt"] = meta.get("conditions", "")
    meta["sample"] = ed.get("sample", meta.get("sample", ""))
    meta["rotor"] = ed.get("rotor", rotor)
    meta["mas_khz"] = ed.get("mas_khz", mas)
    meta["temp"] = ed.get("temp", temp)
    meta["run_notes"] = ed.get("notes", "")
    meta["edited"] = ",".join(sorted(k for k in ed if k != "notes"))
    parts = [("%s rotor" % meta["rotor"]) if meta["rotor"] else "",
             ("%s kHz MAS" % meta["mas_khz"]) if meta["mas_khz"] else "", meta["temp"]]
    meta["conditions"] = ", ".join(x for x in parts if x) or meta["conditions_runtxt"]
    return meta


def read_run(path):
    """Returns (meta, rows, ended). ended is None while the run is going."""
    meta, rows, ended = {}, [], None
    with open(path) as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            if line.startswith("#"):
                body = line[1:].strip()
                if body.startswith("end:"):
                    ended = body[4:].strip()
                else:
                    m = re.match(r"(\w+)\s*=\s*(.*)$", body)
                    if m:
                        meta[m.group(1)] = m.group(2).strip()
                continue
            parts = line.split("\t")
            zg = [q[3:] for q in parts if q.startswith("zg=")]          # when zg was sent (tagged, last)
            parts = [q for q in parts if not q.startswith("zg=")]
            if len(parts) < 5:
                continue
            try:
                row = {
                    "expno": int(parts[0]),
                    "kind": parts[1],
                    "label": parts[2],
                    "freq": None if parts[3] in ("", "-") else float(parts[3]),
                    "ns_run": int(parts[4]),
                    "finished": parts[5] if len(parts) > 5 else "",
                    "set": 1,
                    "d1": None,
                    "t": None,
                    "target": None,
                    "volt": None,
                    "width": None,
                    "ctime": None,
                    "zg": zg[0] if zg else None,
                }
            except ValueError:
                continue
            if len(parts) > 6:
                try:
                    row["set"] = int(parts[6])
                except ValueError:
                    pass
            if len(parts) > 7:                  # build-up runs: D1 in s
                try:
                    row["d1"] = float(parts[7])
                except ValueError:
                    pass
            if len(parts) > 9:                  # decay runs: time after the microwaves went off, target
                try:
                    row["t"] = float(parts[8])
                    row["target"] = float(parts[9])
                except ValueError:
                    pass
                if row["t"] is not None and row["t"] != row["t"]:      # nan
                    row["t"] = None
            if meta.get("type") == "powdep":    # power dependence: the drive voltage, not D1
                row["volt"], row["d1"] = row["d1"], None
            if meta.get("type") == "chirp2d":   # chirp grids: chirp width (MHz) and time (us)
                row["d1"] = None
                for key, i in (("width", 7), ("ctime", 8)):
                    try:
                        row[key] = float(parts[i]) if len(parts) > i and parts[i] not in ("", "-") else None
                    except ValueError:
                        pass
            rows.append(row)
    cw = parse_set_cw(meta)
    if cw:                                      # multi-frequency build-up: the condition of each set
        for row in rows:
            if row["set"] in cw:
                row["cond"] = cw[row["set"]][2]
    return meta, rows, ended


def parse_set_cw(meta):
    """{set: (GHz, power, condition index from 1)} of a build-up with several frequencies
    ('# set_cw = 1 526.0080 0.4; 2 525.9850 0.4; ...' in the run file), or {}. Sets with the
    same frequency and power (repeats) share the condition index."""
    text = meta.get("set_cw", "").strip()
    out, conds = {}, []
    for part in text.split(";"):
        f = part.split()
        if len(f) != 3:
            continue
        try:
            s, ghz, pw = int(f[0]), float(f[1]), float(f[2])
        except ValueError:
            continue
        key = (round(ghz, 6), round(pw, 6))
        if key not in conds:
            conds.append(key)
        out[s] = (ghz, pw, conds.index(key) + 1)
    return out


def cond_label(cw, s, ascii_only=False):
    """'526.008 GHz' for set s (with the power when the sets differ in power)."""
    ghz, pw, k = cw[s]
    powers = set(round(v[1], 6) for v in cw.values())
    return ("%.3f GHz" % ghz) if len(powers) == 1 else ("%.3f GHz, power %g" % (ghz, pw))


def off_ref_location(path, ds_dir):
    """(dataset folder, expno) of the OFF reference in run.txt (# off_ref): the folder as
    written, or else a dataset of the same name next to this run's dataset (a copied data
    directory); expno None if the path does not end in an expno."""
    path = path.strip().rstrip("/")
    base = os.path.basename(path)
    ds = os.path.dirname(path)
    if not base.isdigit():
        return ds, None
    if not os.path.isdir(path):
        alt = os.path.join(os.path.dirname(ds_dir), os.path.basename(ds))
        if os.path.isdir(os.path.join(alt, base)):
            ds = alt
    return ds, int(base)


def parse_center(text):
    """peak_ppm from the run file; None (whole spectrum) for 'none'."""
    if text is None or text.strip().lower() in ("", "none"):
        return None
    return float(text)


# --------------------------------------------------------------------------
# TopSpin data
# --------------------------------------------------------------------------
PROCS_KEYS = ["SI", "OFFSET", "SW_p", "SF", "BYTORDP", "NC_proc", "DTYPP", "PHC0", "PHC1"]


def jcamp_params(path, keys):
    with open(path, errors="replace") as fh:
        txt = fh.read()
    out = {}
    for k in keys:
        m = re.search(r"^##\$%s=\s*(\S+)" % re.escape(k), txt, re.M)
        if m:
            out[k] = m.group(1)
    return out


def read_binary(path, p, si):
    endian = ">" if int(p.get("BYTORDP", "0")) == 1 else "<"
    if int(p.get("DTYPP", "0")) == 0:
        data = np.fromfile(path, dtype=endian + "i4").astype(float)
        data *= 2.0 ** int(p.get("NC_proc", "0"))
    else:
        data = np.fromfile(path, dtype=endian + "f8")
    return data[:si]


def file_key(expdir):
    """(mtime of 1r, mtime of 1i or None). Raises IOError without 1r."""
    pdir = os.path.join(expdir, "pdata", "1")
    f1r = os.path.join(pdir, "1r")
    if not os.path.exists(f1r):
        raise IOError("no processed spectrum (pdata/1/1r)")
    f1i = os.path.join(pdir, "1i")
    return (os.path.getmtime(f1r), os.path.getmtime(f1i) if os.path.exists(f1i) else None)


def read_spectrum(expdir):
    """Returns a dict: ppm, re, im (None if 1i is missing or stale, reason in
    im_note), ns, phc0, phc1, si, offset, sw_p, sf. Raises an exception with a
    reason if 1r cannot be used."""
    pdir = os.path.join(expdir, "pdata", "1")
    f1r = os.path.join(pdir, "1r")
    f1i = os.path.join(pdir, "1i")
    if not os.path.exists(f1r):
        raise IOError("no processed spectrum (pdata/1/1r)")
    p = jcamp_params(os.path.join(pdir, "procs"), PROCS_KEYS)
    for k in ("SI", "OFFSET", "SW_p", "SF"):
        if k not in p:
            raise ValueError("procs has no %s" % k)
    si = int(p["SI"])
    re_ = read_binary(f1r, p, si)
    if re_.size == 0:
        raise ValueError("1r is empty")
    acq = jcamp_params(os.path.join(expdir, "acqus"), ["NS"])
    if "NS" not in acq:
        raise ValueError("acqus has no NS")
    ns = int(acq["NS"])
    # 1r must have been written after the acquisition, not copied from the template
    audita = os.path.join(expdir, "audita.txt")
    t_acq = os.path.getmtime(audita) if os.path.exists(audita) else None
    if t_acq is not None and os.path.getmtime(f1r) < t_acq - 2:
        raise ValueError("1r is older than the acquisition (not processed?)")
    im, im_note = None, ""
    if not os.path.exists(f1i):
        im_note = "1i is missing"
    elif t_acq is not None and os.path.getmtime(f1i) < t_acq - 2:
        im_note = "1i is older than the acquisition"
    else:
        im = read_binary(f1i, p, si)
        if im.size != re_.size:
            im, im_note = None, "1i and 1r differ in size"
    offset, sw_p, sf = float(p["OFFSET"]), float(p["SW_p"]), float(p["SF"])
    ppm = offset - np.arange(re_.size) * sw_p / sf / si
    return {"ppm": ppm, "re": re_, "im": im, "im_note": im_note, "ns": ns,
            "phc0": float(p.get("PHC0", "0")), "phc1": float(p.get("PHC1", "0")),
            "si": si, "offset": offset, "sw_p": sw_p, "sf": sf}


FID_HEAD = 256       # complex points kept after g (the largest N)
ACQUS_KEYS = ["NS", "RG", "TD", "DTYPA", "BYTORDA", "GRPDLY", "NC", "DATE"]


def fid_file_key(expdir):
    """(mtime of fid, mtime of acqus). Raises IOError without a fid."""
    f = os.path.join(expdir, "fid")
    if not os.path.exists(f):
        raise IOError("no fid")
    a = os.path.join(expdir, "acqus")
    return (os.path.getmtime(f), os.path.getmtime(a) if os.path.exists(a) else None)


def read_fid(expdir):
    """The start of the raw FID and the acqus values FID(t0) needs. Returns a dict:
    c (complex points 0 .. g+FID_HEAD), grpdly (None if missing), g (None if GRPDLY is
    missing or negative, the reason in warn), ns, rg, date (acqus DATE, s since 1970,
    or None). Raises an exception with a reason if the fid cannot be read."""
    acq = jcamp_params(os.path.join(expdir, "acqus"), ACQUS_KEYS)
    for k in ("NS", "RG", "TD", "DTYPA", "BYTORDA"):
        if k not in acq:
            raise ValueError("acqus has no %s" % k)
    dtypa = int(float(acq["DTYPA"]))
    endian = ">" if int(float(acq["BYTORDA"])) == 1 else "<"
    if dtypa == 0:
        dtype, scale = endian + "i4", 2.0 ** int(float(acq.get("NC", "0")))
    elif dtypa == 2:
        dtype, scale = endian + "f8", 1.0
    else:
        raise ValueError("DTYPA = %d in acqus: only 0 (int32) and 2 (float64) are read" % dtypa)
    ns, rg = int(float(acq["NS"])), float(acq["RG"])
    if not (ns > 0 and rg > 0):
        raise ValueError("NS = %s, RG = %s in acqus: cannot divide by NS*RG" % (acq["NS"], acq["RG"]))
    grpdly, warn, g = None, "", None
    if "GRPDLY" not in acq:
        warn = "acqus has no GRPDLY"
    else:
        grpdly = float(acq["GRPDLY"])
        if grpdly < 0:
            warn = "GRPDLY = %g in acqus (no group delay given)" % grpdly
        else:
            g = int(math.ceil(grpdly))
    td = int(float(acq["TD"]))
    count = min(td, 2 * ((g if g is not None else 0) + FID_HEAD))
    f = np.fromfile(os.path.join(expdir, "fid"), dtype=dtype, count=count).astype(float) * scale
    f = f[:f.size // 2 * 2]
    date = float(acq["DATE"]) if "DATE" in acq else None
    return {"c": f[0::2] + 1j * f[1::2], "grpdly": grpdly, "g": g, "warn": warn,
            "ns": ns, "rg": rg, "date": date}


def fid_t0(fid, n):
    """|FID(t0)| per NS*RG from the N points c[g:g+N]: 'mean' = mean |c|, 'fit' = a line
    fitted to |c| against the point index, evaluated at t = GRPDLY (None for N < 2),
    'line' = (slope, intercept) of that line per NS*RG; 'phase' = arg(mean c) in deg.
    Raises ValueError with the reason if it cannot be computed."""
    if fid["g"] is None:
        raise ValueError("%s: FID(t0) not computed" % fid["warn"])
    g, c, n = fid["g"], fid["c"], int(n)
    if c.size < g + n:
        raise ValueError("the fid has %d complex points; FID(t0) needs g + N = %d" % (c.size, g + n))
    seg = c[g:g + n]
    mag = np.abs(seg)
    norm = float(fid["ns"]) * fid["rg"]
    out = {"mean": float(np.mean(mag)) / norm, "fit": None, "line": None,
           "phase": float(np.angle(np.mean(seg), deg=True))}
    if n >= 2:
        slope, icpt = np.polyfit(np.arange(g, g + n, dtype=float), mag, 1)
        out["fit"] = float(icpt + slope * fid["grpdly"]) / norm
        out["line"] = (float(slope) / norm, float(icpt) / norm)
    return out


def wrap_pm180(x):
    """Angle(s) in degrees wrapped to (-180, 180]."""
    return 180.0 - (180.0 - x) % 360.0


def phase_reference(deg):
    """Median of angles in degrees, taken about their circular mean so that the
    step at +/-180 does not matter."""
    a = np.asarray(deg, dtype=float)
    m = float(np.angle(np.mean(np.exp(1j * np.deg2rad(a))), deg=True))
    return m + float(np.median(wrap_pm180(a - m)))


def integrate(ppm, data, center, width):
    """Integral over the window (whole spectrum if center is None): the sum of the
    points times the point spacing in ppm."""
    if center is None:
        sel = np.ones(ppm.size, dtype=bool)
    else:
        sel = np.abs(ppm - center) <= width / 2.0
        if not np.any(sel):
            raise ValueError("window %.1f +/- %.1f ppm is outside the spectrum" % (center, width / 2.0))
    step = abs(float(ppm[0] - ppm[1])) if ppm.size > 1 else 1.0
    return float(np.sum(data[sel])) * step


def measure(ppm, data, center, width, mode):
    """Returns (value, ppm_of_point or None). center None = whole spectrum."""
    if center is None:
        sel = np.ones(ppm.size, dtype=bool)
    else:
        sel = np.abs(ppm - center) <= width / 2.0
        if not np.any(sel):
            raise ValueError("window %.1f +/- %.1f ppm is outside the spectrum (%.1f..%.1f ppm)"
                             % (center, width / 2.0, ppm.min(), ppm.max()))
    seg, segppm = data[sel], ppm[sel]
    if mode == "extreme":
        i = int(np.argmax(np.abs(seg)))
        return float(seg[i]), float(segppm[i])
    if mode == "max":
        i = int(np.argmax(seg))
        return float(seg[i]), float(segppm[i])
    return float(np.sum(seg)), None


# --------------------------------------------------------------------------
# Error bars: noise floor of a record, and repeated records
# --------------------------------------------------------------------------
ERROR_MODES = OrderedDict([("none", "none"), ("noise", "noise floor"), ("repeats", "repeats")])
NOISE_MIN_POINTS = 50       # noise points needed for an estimate
NOISE_LAGS = 64             # largest lag of the noise autocorrelation used for sums


def spectrum_noise(y, ppm, center, width, region=None):
    """The noise of a spectrum: (sigma of one point, autocorrelation rho[k-1] of the noise
    at lags k = 1.., mask of the noise points). region (lo, hi) ppm: those points, less a
    straight line; None: the points outside the intensity window (the whole spectrum if
    there is none) less a cubic, with peaks excluded as in the baseline fit (points more
    than 3 robust standard deviations from the fit, and their neighbours). sigma is the
    standard deviation of the remaining points about the fit. Raises ValueError if fewer
    than NOISE_MIN_POINTS points are left."""
    n = y.size
    x = np.linspace(-1.0, 1.0, n)
    if region is not None:
        lo, hi = min(region), max(region)
        mask0 = (ppm >= lo) & (ppm <= hi)
        order = 1
    else:
        mask0 = np.ones(n, dtype=bool) if center is None else np.abs(ppm - center) > width / 2.0
        order = 3
    if mask0.sum() < NOISE_MIN_POINTS:
        raise ValueError("noise region has %d points (at least %d needed)" % (mask0.sum(), NOISE_MIN_POINTS))
    pad = max(2, n // 400)
    idx_all = np.arange(n)
    lo_i = np.clip(idx_all - pad, 0, n)
    hi_i = np.clip(idx_all + pad + 1, 0, n)
    mask = mask0.copy()
    r = None
    for _ in range(20):
        idx = np.nonzero(mask)[0]
        coef = np.polynomial.polynomial.polyfit(x[idx], y[idx], order)
        r = y - np.polynomial.polynomial.polyval(x, coef)
        rk = r[idx]
        s = 1.4826 * np.median(np.abs(rk - np.median(rk)))
        if not s > 0:
            break
        c = np.concatenate(([0], np.cumsum(np.abs(r) > 3.0 * s)))
        new = mask0 & ((c[hi_i] - c[lo_i]) == 0)
        if np.array_equal(new, mask) or new.sum() < NOISE_MIN_POINTS:
            break
        mask = new
    m = mask.astype(float)
    z = r * m
    cnt = float(m.sum())
    sd = math.sqrt(float(np.dot(z, z)) / cnt)
    rho = np.zeros(NOISE_LAGS)
    if sd > 0:
        for k in range(1, NOISE_LAGS + 1):
            both = float(np.dot(m[:-k], m[k:]))
            if both < 20:
                break
            rho[k - 1] = float(np.dot(z[:-k], z[k:])) / (both * sd * sd)
        # keep the lags up to the first one that is no longer clearly correlated
        small = np.nonzero(rho < max(0.05, 2.0 / math.sqrt(cnt)))[0]
        if small.size:
            rho[small[0]:] = 0.0
    return sd, rho, mask


def sum_noise_factor(m, rho):
    """sqrt of the variance of a sum of m consecutive noise points in units of the
    variance of one point: sqrt(m + 2*sum_k (m - k)*rho_k)."""
    m = int(m)
    k = np.arange(1, min(m - 1, rho.size) + 1)
    v = m + 2.0 * float(np.sum((m - k) * rho[:k.size]))
    return math.sqrt(max(v, 1.0))


def window_points(ppm, center, width):
    if center is None:
        return ppm.size
    return int(np.count_nonzero(np.abs(ppm - center) <= width / 2.0))


def measure_noise(ppm, y, center, width, mode, region=None):
    """sigma of measure(ppm, y, center, width, mode) and of integrate(...) from the noise of
    y: (sigma value, sigma integral, sigma of one point). extreme and max: one point;
    sum: m points of the window, with their correlation (zero filling, apodization)."""
    sd, rho, _ = spectrum_noise(y, ppm, center, width, region)
    f = sum_noise_factor(window_points(ppm, center, width), rho)
    step = abs(float(ppm[0] - ppm[1])) if ppm.size > 1 else 1.0
    return (sd * f if mode == "sum" else sd), sd * f * step, sd


def read_fid_tail(expdir):
    """The last quarter of the raw fid (at least 256 complex points), complex."""
    acq = jcamp_params(os.path.join(expdir, "acqus"), ACQUS_KEYS)
    dtypa = int(float(acq["DTYPA"]))
    endian = ">" if int(float(acq["BYTORDA"])) == 1 else "<"
    if dtypa == 0:
        dtype, scale, size = endian + "i4", 2.0 ** int(float(acq.get("NC", "0"))), 4
    elif dtypa == 2:
        dtype, scale, size = endian + "f8", 1.0, 8
    else:
        raise ValueError("DTYPA = %d in acqus" % dtypa)
    td = int(float(acq["TD"])) // 2 * 2
    have = os.path.getsize(os.path.join(expdir, "fid")) // size
    td = min(td, have // 2 * 2)
    n = max(256, td // 8) * 2                # real numbers in the tail
    n = min(n, td)
    f = np.fromfile(os.path.join(expdir, "fid"), dtype=dtype, count=n,
                    offset=(td - n) * size).astype(float) * scale
    return f[0::2] + 1j * f[1::2]


def fid_noise_sigma(tail):
    """Noise of one complex fid point (per component), from the tail less a straight line
    (robust standard deviation of the real and imaginary residuals)."""
    if tail.size < 32:
        raise ValueError("fid tail too short for a noise estimate")
    k = np.arange(tail.size, dtype=float)
    res = []
    for part in (tail.real, tail.imag):
        c = np.polyfit(k, part, 1)
        res.append(part - np.polyval(c, k))
    r = np.concatenate(res)
    return 1.4826 * float(np.median(np.abs(r - np.median(r))))


def fid_t0_sigma(fid, n, fit, sigma_c):
    """sigma of FID(t0) per NS*RG for noise sigma_c per point and component: the mean of N
    magnitudes, sigma_c/sqrt(N); the line at t = GRPDLY, the usual extrapolation error of a
    straight line (consecutive points taken as independent)."""
    norm = float(fid["ns"]) * fid["rg"]
    n = int(n)
    if not fit or n < 2:
        return sigma_c / math.sqrt(n) / norm
    k = np.arange(fid["g"], fid["g"] + n, dtype=float)
    d = float(np.sum((k - k.mean()) ** 2))
    return sigma_c * math.sqrt(1.0 / n + (fid["grpdly"] - k.mean()) ** 2 / d) / norm


def ratio_sigma(v, ev, ref, eref):
    """sigma of v/ref - 1 (or v/ref) from the sigmas of v and ref."""
    if ev is None or eref is None or not ref:
        return None
    return math.sqrt(ev ** 2 + (v * eref / ref) ** 2) / abs(ref)


def repeat_means(recs, xkey, ykey, nd=6):
    """Records grouped by x (rounded to nd decimals): [{"x", "y" mean, "e" standard error of
    the mean (None for one record), "n", "ns" (total scans), "recs"}], sorted by x."""
    groups = OrderedDict()
    for r in recs:
        if r.get(ykey) is None or r.get(xkey) is None:
            continue
        groups.setdefault(round(r[xkey], nd), []).append(r)
    out = []
    for x in sorted(groups):
        g = groups[x]
        ys = np.array([r[ykey] for r in g], dtype=float)
        e = float(np.std(ys, ddof=1) / math.sqrt(ys.size)) if ys.size > 1 else None
        out.append({"x": float(np.mean([r[xkey] for r in g])), "y": float(np.mean(ys)), "e": e,
                    "n": ys.size, "ns": sum((r["ns"] or r["ns_run"]) for r in g), "recs": g})
    return out


def error_text(a, ascii_only=False):
    """What the error bars show, for the info rows, the PNG and the TSV ('' without)."""
    em = a.get("error_bars", "none")
    pm = "+/-" if ascii_only else "±"
    if em == "noise":
        reg = a.get("noise_region")
        where = ("%.4g to %.4g ppm" % (min(reg), max(reg))) if reg else "outside the window, peaks excluded"
        if a["fid_mode"]:
            where = "the last quarter of each fid"
        return "error bars %s1%s from the noise floor (%s)" % (pm, " sigma" if ascii_only else "σ", where)
    if em == "repeats":
        return "mean %s standard error over repeated records" % pm
    return ""


# --------------------------------------------------------------------------
# Phase and baseline correction
# --------------------------------------------------------------------------
PH0_RANGE = 180.0
PH1_RANGE = 720.0


def wrap180(x):
    return (x + 180.0) % 360.0 - 180.0


FID_MODE = "FID(t0)"
MODES = ("extreme", "max", "sum", FID_MODE)


def canon_mode(text):
    """The mode name for text (case ignored; 'fid' also means FID(t0)), or None."""
    m = str(text).strip().lower()
    if m in ("extreme", "max", "sum"):
        return m
    if m in ("fid(t0)", "fid", "fid_t0", "fidt0", "fid0"):
        return FID_MODE
    return None


def mode_label(mode, ph):
    """The mode as shown in titles: FID(t0) with N and the method."""
    if mode != FID_MODE:
        return mode
    return "FID(t0), N %d, %s" % (int(ph["fid_n"]), "fit to t = GRPDLY" if ph["fid_fit"] else "mean")


def default_phase():
    """Viewer settings. win_set False: the intensity window and mode come from the run
    file (or --ppm/--width/--mode); True: center (None = whole spectrum), width and
    mode below are used."""
    return {"ph0": 0.0, "ph1": 0.0, "pivot": None, "base0": None, "base1": None,
            "baseline": False, "order": 3, "magnitude": False,
            "win_set": False, "center": None, "width": 20.0, "mode": "extreme",
            "show_integral": False, "fid_n": 4, "fid_fit": False, "show_fid_phase": False,
            "fit_model": "mono", "log_d1": False, "normalize": False,
            "error_bars": "none", "noise_from": None, "noise_to": None, "fit_sigma": False,
            "s_eq": None, "flip_deg": None, "sqrt_power": False, "chirp_z": "ratio", "log_width": True,
            "onoff_x": ONOFF_DEFAULT_X}


def phase_active(ph):
    return ph["ph0"] != 0.0 or ph["ph1"] != 0.0


def phase_key(ph):
    """Changes whenever any viewer setting changes."""
    return proc_key(ph) + (bool(ph.get("show_integral")), bool(ph.get("show_fid_phase")),
                           ph.get("fit_model", "mono"), bool(ph.get("log_d1")), bool(ph.get("normalize")),
                           ph.get("error_bars", "none"), ph.get("noise_from"), ph.get("noise_to"),
                           bool(ph.get("fit_sigma")), ph.get("s_eq"), ph.get("flip_deg"),
                           bool(ph.get("sqrt_power")), ph.get("chirp_z", "ratio"), bool(ph.get("log_width", True)),
                           ph.get("onoff_x", ONOFF_DEFAULT_X))


def proc_key(ph):
    """Changes whenever a setting that changes the computed values changes."""
    def r(x):
        return None if x is None else round(float(x), 6)
    win = (r(ph["center"]), r(ph["width"]), ph["mode"]) if ph["win_set"] else None
    return (r(ph["ph0"]), r(ph["ph1"]), r(ph["pivot"]), r(ph["base0"]), r(ph["base1"]),
            bool(ph["baseline"]), int(ph["order"]), bool(ph["magnitude"]), win,
            int(ph.get("fid_n", 4)), bool(ph.get("fid_fit")))


def base_matches(spec, ph):
    """True if the record was processed with the PHC0/PHC1 the correction is for."""
    if ph["base0"] is None or ph["base1"] is None:
        return True
    return (abs(wrap180(spec["phc0"] - ph["base0"])) < 5e-4
            and abs(spec["phc1"] - ph["base1"]) < 5e-4)


def u_of_ppm(spec, ppm):
    """Position as a fraction of the spectral width, 0 at the first point (OFFSET)."""
    return (spec["offset"] - ppm) * spec["sf"] / spec["sw_p"]


def default_pivot(spec, center):
    if center is not None:
        return float(center)
    mag = np.abs(spec["re"]) if spec["im"] is None else np.hypot(spec["re"], spec["im"])
    return float(spec["ppm"][int(np.argmax(mag))])


def rephase(spec, ph0, ph1, pivot):
    """Real part of (1r + i*1i) * exp(i*phi), phi = ph0 + ph1*(u - u_pivot) in degrees."""
    u = np.arange(spec["re"].size) / float(spec["si"])
    phi = np.deg2rad(ph0 + ph1 * (u - u_of_ppm(spec, pivot)))
    return spec["re"] * np.cos(phi) - spec["im"] * np.sin(phi)


def baseline_correct(y, ppm, center, width, order):
    """Returns (corrected y, note). See the header for the method."""
    n = y.size
    order = max(0, int(order))
    x = np.linspace(-1.0, 1.0, n)
    if center is None:
        outside = np.ones(n, dtype=bool)
    else:
        outside = np.abs(ppm - center) > width / 2.0
    mask = outside.copy()
    pad = max(2, n // 400)
    step = max(1, n // 8192)
    idx_all = np.arange(n)
    lo = np.clip(idx_all - pad, 0, n)
    hi = np.clip(idx_all + pad + 1, 0, n)
    base = None
    for _ in range(20):
        idx = np.nonzero(mask)[0][::step]
        if idx.size < 10 * (order + 1):
            return y, "baseline: too few baseline points, not corrected"
        coef = np.polynomial.polynomial.polyfit(x[idx], y[idx], order)
        base = np.polynomial.polynomial.polyval(x, coef)
        r = y - base
        rk = r[idx]
        sigma = 1.4826 * np.median(np.abs(rk - np.median(rk)))
        if not sigma > 0:
            break
        c = np.concatenate(([0], np.cumsum(np.abs(r) > 3.0 * sigma)))
        new = outside & ((c[hi] - c[lo]) == 0)
        if np.array_equal(new, mask):
            break
        mask = new
    return y - base, ""


def corrected(spec, ph, center, width, force=False):
    """The spectrum with the settings of ph: magnitude |1r + i*1i| if ph['magnitude'],
    otherwise the real part with the phase correction; then the baseline correction.
    force=True applies the phase whatever PHC0/PHC1 the record was processed with.
    Returns (y, notes, ok); ok is False if the magnitude or the phase correction asked
    for could not be applied to this record."""
    y, notes, applied = spec["re"], [], True
    if ph.get("magnitude"):
        if spec["im"] is None:
            notes.append("%s: magnitude not possible, shown as processed" % spec["im_note"])
            applied = False
        else:
            y = np.hypot(spec["re"], spec["im"])
    elif phase_active(ph):
        applied = False
        if spec["im"] is None:
            notes.append("%s: phase correction not applied" % spec["im_note"])
        elif not force and not base_matches(spec, ph):
            notes.append("processed with PHC0 %.3f, PHC1 %.3f: shown as processed"
                         % (spec["phc0"], spec["phc1"]))
        else:
            pivot = ph["pivot"] if ph["pivot"] is not None else default_pivot(spec, center)
            y = rephase(spec, ph["ph0"], ph["ph1"], pivot)
            applied = True
    if ph["baseline"]:
        y, note = baseline_correct(y, spec["ppm"], center, width, ph["order"])
        if note:
            notes.append(note)
    return y, notes, applied


def describe_phase(ph, with_base=True, window=True):
    if ph.get("magnitude"):
        s = "magnitude (no phase)"
    elif phase_active(ph):
        s = "PH0 %+.1f, PH1 %+.1f deg, pivot %.2f ppm" % (
            ph["ph0"], ph["ph1"], ph["pivot"] if ph["pivot"] is not None else float("nan"))
        if with_base and ph["base0"] is not None:
            s += " (for PHC0 %.2f, PHC1 %.2f)" % (ph["base0"], ph["base1"])
    else:
        s = "none (as processed by TopSpin)"
    if ph["baseline"]:
        s += "; baseline polynomial order %d" % ph["order"]
    if window and ph["win_set"]:
        s += "; %s, %s" % (window_desc(ph["center"], ph["width"]), ph["mode"])
    return s


def window_desc(center, width):
    if center is None:
        return "whole spectrum"
    return "window %.1f +/- %.1f ppm" % (center, width / 2.0)


# Phase file ---------------------------------------------------------------
RUN_FILE_NAME = "run.txt"     # run file inside a run folder <dataset>/dnp_runs/<run id>/


def is_run_folder_layout(runpath):
    return os.path.basename(runpath) == RUN_FILE_NAME


def output_paths(runpath):
    """(png, tsv, phase file): plot.png, values.tsv and phase.txt next to run.txt,
    or <run file without .txt>_plot.png etc. for an older run file."""
    if is_run_folder_layout(runpath):
        d = os.path.dirname(runpath)
        return (os.path.join(d, "plot.png"), os.path.join(d, "values.tsv"),
                os.path.join(d, "phase.txt"))
    base = runpath[:-4] if runpath.endswith(".txt") else runpath
    return base + "_plot.png", base + "_values.tsv", base + "_phase.txt"


def phase_file_path(runpath):
    return output_paths(runpath)[2]


PLOT_FORMATS = ("PNG", "EPS", "SVG", "PDF")     # the 'Export' list; the first is the default
EXPORT_DIR = "/opt/nmrdata/export"              # every export is also copied here as <run id>.<ext>
PNG_DPI = 300


def plot_path(runpath, kind=False, fmt="EPS"):
    """profile.<ext> (buildup, decay, powdep, chirp2d or onoff.<ext> with kind) next to run.txt,
    or <run file without .txt>_profile.<ext>; ext is fmt in lower case."""
    name = ("decay" if kind == "decay" else "powdep" if kind == "powdep"
            else "chirp2d" if kind == "chirp2d" else "onoff" if kind == "onoff"
            else "buildup" if kind else "profile") + "." + fmt.lower()
    if is_run_folder_layout(runpath):
        return os.path.join(os.path.dirname(runpath), name)
    return (runpath[:-4] if runpath.endswith(".txt") else runpath) + "_" + name


def eps_path(runpath, buildup=False):
    return plot_path(runpath, buildup, "EPS")


def export_copy(path, runpath, export_dir=None):
    """Copies an exported file to <export_dir>/<run id>.<ext> (replacing an earlier export of
    the same run in that format) and returns that path."""
    d = export_dir or EXPORT_DIR
    if not os.path.isdir(d):
        os.makedirs(d)
        try:
            os.chmod(d, 0o777)      # every account on the PC exports here
        except OSError:
            pass
    rid = run_label(runpath)
    if rid.endswith(".txt"):
        rid = rid[:-4]
    dest = os.path.join(d, rid + os.path.splitext(path)[1])
    tmp = dest + ".tmp"
    shutil.copyfile(path, tmp)
    os.replace(tmp, dest)
    try:
        os.chmod(dest, 0o666)       # another account may export the same run later
    except OSError:
        pass
    return dest


def csv_path(runpath):
    """records.csv next to run.txt, or <run file without .txt>_records.csv."""
    if is_run_folder_layout(runpath):
        return os.path.join(os.path.dirname(runpath), "records.csv")
    return (runpath[:-4] if runpath.endswith(".txt") else runpath) + "_records.csv"


def run_label(runpath):
    """The run id (name of the run folder), or the file name of an older run file."""
    if is_run_folder_layout(runpath):
        return os.path.basename(os.path.dirname(runpath))
    return os.path.basename(runpath)


def dataset_dir(runpath, meta):
    """The dataset holding the run's expnos. For run.txt in <dataset>/dnp_runs/<run id>/
    this is the folder two levels up, so a dataset that was moved or copied (with its
    dnp_runs folder) is still found; otherwise dataset_dir from the run file, or the
    run file's own folder."""
    if is_run_folder_layout(runpath):
        up = os.path.dirname(os.path.dirname(os.path.dirname(runpath)))
        if os.path.isdir(up):
            return up
    d = meta.get("dataset_dir", "")
    if os.path.isdir(d):
        return d
    return os.path.dirname(runpath)


def read_phase_file(path):
    vals = {}
    with open(path) as fh:
        for line in fh:
            line = line.split("#", 1)[0].strip()
            m = re.match(r"(\w+)\s*=\s*(\S+)$", line)
            if m:
                vals[m.group(1)] = m.group(2)

    def num(key, default):
        v = vals.get(key)
        if v is None or v.lower() == "none":
            return default
        return float(v)
    ph = default_phase()
    ph["ph0"] = num("ph0", 0.0)
    ph["ph1"] = num("ph1", 0.0)
    ph["pivot"] = num("pivot_ppm", None)
    ph["base0"] = num("base_phc0", None)
    ph["base1"] = num("base_phc1", None)
    ph["baseline"] = bool(int(num("baseline", 0)))
    ph["order"] = int(num("baseline_order", 3))
    ph["magnitude"] = bool(int(num("magnitude", 0)))
    ph["show_integral"] = bool(int(num("show_integral", 0)))
    ph["fid_n"] = max(1, min(FID_HEAD, int(num("fid_points", 4))))
    ph["fid_fit"] = bool(int(num("fid_fit", 0)))
    ph["show_fid_phase"] = bool(int(num("show_fid_phase", 0)))
    if vals.get("fit_model") in FIT_MODELS or vals.get("fit_model") in POWDEP_MODELS:
        ph["fit_model"] = vals["fit_model"]
    ph["log_d1"] = bool(int(num("log_d1", 0)))
    ph["normalize"] = bool(int(num("normalize", 0)))
    if vals.get("error_bars") in ERROR_MODES:
        ph["error_bars"] = vals["error_bars"]
    ph["noise_from"] = num("noise_from", None)
    ph["noise_to"] = num("noise_to", None)
    ph["fit_sigma"] = bool(int(num("fit_sigma", 0)))
    ph["s_eq"] = num("s_eq", None)
    ph["flip_deg"] = num("flip_deg", None)
    ph["sqrt_power"] = bool(int(num("sqrt_power", 0)))
    if vals.get("chirp_z") in CHIRP_Z:
        ph["chirp_z"] = vals["chirp_z"]
    ph["log_width"] = bool(int(num("log_width", 1)))
    if re.match(r"^[\w.-]+$", vals.get("onoff_x", "")):
        ph["onoff_x"] = vals["onoff_x"]
    if "window_width" in vals:
        ph["win_set"] = True
        ph["center"] = num("window_center", None)
        ph["width"] = num("window_width", 20.0)
        ph["mode"] = canon_mode(vals.get("mode", "extreme")) or "extreme"
    return ph


def write_phase_file(path, ph, runpath):
    def v(x):
        return "none" if x is None else repr(float(x))
    window = ""
    if ph["win_set"]:
        window = ("window_center = %s\nwindow_width = %s\nmode = %s\n"
                  % (v(ph["center"]), v(ph["width"]), ph["mode"]))
    text = (
        "# viewer settings for run %s, written by dnp_viewer.py at %s\n"
        "# dnp_viewer.py multiplies 1r + i*1i of every record processed with PHC0 = base_phc0\n"
        "# and PHC1 = base_phc1 by exp(i*phi), phi = ph0 + ph1*(k/SI - u_pivot) (deg),\n"
        "# k = 0 at OFFSET, u_pivot = (OFFSET - pivot_ppm)*SF/SW_p; with magnitude = 1 it\n"
        "# uses |1r + i*1i| instead; with baseline = 1 it subtracts a polynomial of order\n"
        "# baseline_order. window_center (none = whole spectrum), window_width and mode, if\n"
        "# present, replace the intensity window of the run file. show_integral = 1 also\n"
        "# plots the integral of the window. fid_points (N) and fid_fit (1 = linear fit\n"
        "# to t = GRPDLY) set mode FID(t0); show_fid_phase = 1 shows the FID phase panel.\n"
        "# Build-up runs: fit_model (mono, offset, stretched, biexp), log_d1 = 1 for a\n"
        "# logarithmic D1 axis, normalize = 1 to divide each series by its fitted S_inf.\n"
        "# error_bars: none, noise (noise floor; noise_from/noise_to in ppm, none =\n"
        "# outside the window) or repeats; fit_sigma = 1 weights build-up fits by 1/sigma^2.\n"
        "# Decay runs: s_eq fixes the equilibrium level (none = fitted); flip_deg overrides the\n"
        "# flip angle in the run file. Power-dependence runs: fit_model saturation or none;\n"
        "# sqrt_power = 1 plots against the square root of the power. Chirp grids: chirp_z ratio\n"
        "# (I_chirp/I_CW) or enh (I_on/I_off - 1); log_width = 1 for a logarithmic width axis.\n"
        "# On/off loops: onoff_x is the x axis: bearing_K, drive_K, spin_<controller>_Hz or time.\n"
        "# fs_rephase.py (TopSpin)\n"
        "# applies the phase to the TopSpin data; everything else stays in the viewer.\n"
        "ph0 = %s\nph1 = %s\npivot_ppm = %s\nbase_phc0 = %s\nbase_phc1 = %s\n"
        "baseline = %d\nbaseline_order = %d\nmagnitude = %d\nshow_integral = %d\n"
        "fid_points = %d\nfid_fit = %d\nshow_fid_phase = %d\n"
        "fit_model = %s\nlog_d1 = %d\nnormalize = %d\n"
        "error_bars = %s\nnoise_from = %s\nnoise_to = %s\nfit_sigma = %d\n"
        "s_eq = %s\nflip_deg = %s\nsqrt_power = %d\nchirp_z = %s\nlog_width = %d\nonoff_x = %s\n%s"
        % (run_label(runpath), time.strftime("%Y-%m-%d %H:%M:%S"),
           v(ph["ph0"]), v(ph["ph1"]), v(ph["pivot"]), v(ph["base0"]), v(ph["base1"]),
           1 if ph["baseline"] else 0, int(ph["order"]), 1 if ph["magnitude"] else 0,
           1 if ph.get("show_integral") else 0, int(ph.get("fid_n", 4)),
           1 if ph.get("fid_fit") else 0, 1 if ph.get("show_fid_phase") else 0,
           ph.get("fit_model", "mono"), 1 if ph.get("log_d1") else 0, 1 if ph.get("normalize") else 0,
           ph.get("error_bars", "none"), v(ph.get("noise_from")), v(ph.get("noise_to")),
           1 if ph.get("fit_sigma") else 0, v(ph.get("s_eq")), v(ph.get("flip_deg")),
           1 if ph.get("sqrt_power") else 0, ph.get("chirp_z", "ratio"), 1 if ph.get("log_width", True) else 0,
           ph.get("onoff_x", ONOFF_DEFAULT_X), window))
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(text)
    os.replace(tmp, path)


# --------------------------------------------------------------------------
# Build-up fits
# --------------------------------------------------------------------------
FIT_MODELS = OrderedDict([
    ("mono", "mono-exponential"),
    ("offset", "mono-exponential, free start"),
    ("stretched", "stretched exponential"),
    ("biexp", "bi-exponential"),
])
FIT_SHORT = {"mono": "mono-exp.", "offset": "mono + S₀", "stretched": "stretched",
             "biexp": "bi-exp."}           # in the window's list
FIT_FORMULAS = {                          # ASCII, for the TSV, the CSV and the PNG
    "mono": "S_inf*(1 - exp(-D1/T_B))",
    "offset": "S_inf - (S_inf - S_0)*exp(-D1/T_B)",
    "stretched": "S_inf*(1 - exp(-(D1/T_B)^beta))",
    "biexp": "S_1*(1 - exp(-D1/T_1)) + S_2*(1 - exp(-D1/T_2)), S_inf = S_1 + S_2",
}
FIT_FORMULAS_UI = {                       # for the window
    "mono": "S∞·(1 − exp(−D1/T_B))",
    "offset": "S∞ − (S∞ − S₀)·exp(−D1/T_B)",
    "stretched": "S∞·(1 − exp(−(D1/T_B)^β))",
    "biexp": "S₁·(1 − exp(−D1/T₁)) + S₂·(1 − exp(−D1/T₂))",
}
FIT_NPAR = {"mono": 2, "offset": 3, "stretched": 3, "biexp": 4}
# x = t/T_B where (1 - exp(-x))/sqrt(x) is largest: exp(-x)*(2x + 1) = 1
SENS_X = 1.2564312086261697


def fit_model_value(model, p, t):
    """The fitted curve at the build-up times t (array)."""
    t = np.asarray(t, dtype=float)
    if model == "mono":
        return p[0] * -np.expm1(-t / p[1])
    if model == "offset":
        return p[0] - (p[0] - p[1]) * np.exp(-t / p[2])
    if model == "stretched":
        return p[0] * -np.expm1(-(t / p[1]) ** p[2])
    return p[0] * -np.expm1(-t / p[1]) + p[2] * -np.expm1(-t / p[3])


def _fit_basis(model, q, t):
    """Columns of the linear amplitudes for the nonlinear parameters q (times, beta)."""
    if model == "mono":
        return [-np.expm1(-t / q[0])]
    if model == "offset":
        e = np.exp(-t / q[0])
        return [1.0 - e, e]
    if model == "stretched":
        return [-np.expm1(-(t / q[0]) ** q[1])]
    return [-np.expm1(-t / q[0]), -np.expm1(-t / q[1])]


def _amplitudes(cols, y, sw):
    """Weighted least squares amplitudes for the columns, and the weighted sum of squares."""
    A = np.column_stack(cols) * sw[:, None]
    coef = np.linalg.lstsq(A, y * sw, rcond=None)[0]
    r = y * sw - A.dot(coef)
    return coef, float(r.dot(r))


def _nelder_mead(f, x0, step, iters=800):
    """Minimises f from x0 (simplex with edges step); returns (x, f(x))."""
    n = len(x0)
    pts = [np.array(x0, dtype=float)]
    for i in range(n):
        x = np.array(x0, dtype=float)
        x[i] += step[i]
        pts.append(x)
    vals = [f(x) for x in pts]
    for _ in range(iters):
        order = np.argsort(vals)
        pts = [pts[i] for i in order]
        vals = [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) <= 1e-12 * (abs(vals[0]) + 1e-300) and \
                max(np.max(np.abs(p - pts[0])) for p in pts[1:]) < 1e-9:
            break
        c = np.mean(pts[:-1], axis=0)
        xr = c + (c - pts[-1])
        fr = f(xr)
        if fr < vals[0]:
            xe = c + 2.0 * (c - pts[-1])
            fe = f(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c) if fr >= vals[-1] else c + 0.5 * (xr - c)
            fc = f(xc)
            if fc < min(fr, vals[-1]):
                pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0]] + [pts[0] + 0.5 * (p - pts[0]) for p in pts[1:]]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
    i = int(np.argmin(vals))
    return pts[i], vals[i]


def fit_buildup(t, y, w, model, absolute=False):
    """Weighted least squares fit of the build-up y(t) (weights w: NS, as the noise of an
    intensity per scan goes as 1/sqrt(NS)). The amplitudes are linear; the times (and beta)
    are searched on a grid over 1/30 of the shortest to 30 times the longest D1, then
    refined. absolute=True: w = 1/sigma^2 of each point, and the standard errors come from
    these sigmas (not from the scatter); chi2_red then compares the scatter with them.
    Returns a dict (see the end); raises ValueError if there are too few points."""
    t, y, w = (np.asarray(v, dtype=float) for v in (t, y, w))
    k = FIT_NPAR[model]
    if t.size < k:
        raise ValueError("%d point%s; the %s fit needs at least %d"
                         % (t.size, "" if t.size == 1 else "s", FIT_MODELS[model], k))
    sw = np.sqrt(w) if absolute else np.sqrt(w / np.mean(w))
    tmin, tmax = float(t.min()), float(t.max())
    lo, hi = math.log(tmin / 30.0), math.log(tmax * 30.0)
    big = 1e300

    def cost(u):                          # u: log of the times; for stretched also log(beta)
        if model == "stretched":
            if not (lo - 1 < u[0] < hi + 1 and math.log(0.1) <= u[1] <= math.log(3.0)):
                return big
            q = [math.exp(u[0]), math.exp(u[1])]
        else:
            if any(not (lo - 1 < x < hi + 1) for x in u):
                return big
            q = sorted(math.exp(x) for x in u)
        return _amplitudes(_fit_basis(model, q, t), y, sw)[1]

    grid = np.linspace(lo, hi, 121)
    if model == "biexp":
        g = grid[::4]
        u0 = min(([a, b] for i, a in enumerate(g) for b in g[i + 1:]), key=cost)
        starts = [u0]
    elif model == "stretched":
        u0 = min(grid, key=lambda x: cost([x, 0.0]))
        starts = [[u0, 0.0], [u0, math.log(0.5)], [u0, math.log(1.5)]]
    else:
        starts = [[min(grid, key=lambda x: cost([x]))]]
    best = None
    for s in starts:
        u, c = _nelder_mead(cost, s, [0.3] * len(s))
        if best is None or c < best[1]:
            best = (u, c)
    u, chi2 = best
    if model == "stretched":
        q = [math.exp(u[0]), math.exp(u[1])]
    else:
        q = sorted(math.exp(x) for x in u)
    amp = _amplitudes(_fit_basis(model, q, t), y, sw)[0]
    if model == "mono":
        p = np.array([amp[0], q[0]])
    elif model == "offset":
        p = np.array([amp[0], amp[1], q[0]])
    elif model == "stretched":
        p = np.array([amp[0], q[0], q[1]])
    else:
        p = np.array([amp[0], q[0], amp[1], q[1]])

    # Standard errors from the Jacobian of the curve, scaled by the scatter about the fit
    n = t.size
    cov = None
    if n > k:
        J = np.empty((n, k))
        for j in range(k):
            h = 1e-6 * max(abs(p[j]), 1e-12)
            pp, pm = p.copy(), p.copy()
            pp[j] += h
            pm[j] -= h
            J[:, j] = (fit_model_value(model, pp, t) - fit_model_value(model, pm, t)) / (2 * h)
        Jw = J * sw[:, None]
        try:
            cov = np.linalg.inv(Jw.T.dot(Jw)) * (1.0 if absolute else chi2 / (n - k))
        except np.linalg.LinAlgError:
            cov = None
    elif absolute:
        try:
            Jw = np.empty((n, k))
            for j in range(k):
                h = 1e-6 * max(abs(p[j]), 1e-12)
                pp, pm = p.copy(), p.copy()
                pp[j] += h
                pm[j] -= h
                Jw[:, j] = sw * (fit_model_value(model, pp, t) - fit_model_value(model, pm, t)) / (2 * h)
            cov = np.linalg.inv(Jw.T.dot(Jw))
        except np.linalg.LinAlgError:
            cov = None

    def err(grad):
        if cov is None:
            return None
        v = float(np.dot(grad, cov.dot(grad)))
        return math.sqrt(v) if v >= 0 and np.isfinite(v) else None

    def unit(j):
        e = np.zeros(k)
        e[j] = 1.0
        return e
    par = OrderedDict()
    notes = []
    if model == "biexp":
        s_inf = p[0] + p[2]
        par["S_inf"] = (s_inf, err(np.array([1.0, 0.0, 1.0, 0.0])))
        par["T_1"] = (p[1], err(unit(1)))
        par["T_2"] = (p[3], err(unit(3)))
        if s_inf != 0:
            g1 = np.array([p[2] / s_inf ** 2, 0.0, -p[0] / s_inf ** 2, 0.0])
            par["f_1"] = (p[0] / s_inf, err(g1))
        if p[0] * p[2] < 0:
            notes.append("components of opposite sign")
        times = [p[1], p[3]]
    else:
        par["S_inf"] = (p[0], err(unit(0)))
        if model == "offset":
            par["S_0"] = (p[1], err(unit(1)))
        it = 2 if model == "offset" else 1
        par["T_B"] = (p[it], err(unit(it)))
        if model == "stretched":
            par["beta"] = (p[2], err(unit(2)))
            if p[2] <= 0.101 or p[2] >= 2.99:
                notes.append("beta at the limit of the search (0.1 to 3)")
        times = [p[it]]
    # A time at the edge of the search is not determined by the data (e.g. a series that
    # still rises linearly, or one already at its plateau)
    why = None
    if max(times) >= tmax * 29.0:
        why = "T_B beyond 30 times the longest D1 (the curve has not bent yet)"
    elif min(times) <= tmin / 29.0:
        why = "T_B below 1/30 of the shortest D1 (no rise sampled)"
    t_long, t_short = ("T_2", "T_1") if model == "biexp" else ("T_B", "T_B")
    if why is None and tmax < 3.0 * max(times):
        notes.append("longest D1 = %.2g %s: S_inf extrapolated" % (tmax / max(times), t_long))
    if why is None and tmin > 0.5 * min(times):
        notes.append("shortest D1 = %.2g %s: rise hardly sampled" % (tmin / min(times), t_short))

    # Largest signal per square root of time, from the build-up part of the curve
    if model == "mono":
        t_opt = SENS_X * p[1]
        s_opt = abs(p[0]) * -math.expm1(-SENS_X) / math.sqrt(t_opt)
    else:
        tt = np.exp(np.linspace(math.log(min(times) / 1000.0), math.log(max(times) * 100.0), 4001))
        g = np.abs(fit_model_value(model, p, tt) - fit_model_value(model, p, [0.0])[0]) / np.sqrt(tt)
        i = int(np.argmax(g))
        lo_t, hi_t = tt[max(0, i - 1)], tt[min(tt.size - 1, i + 1)]
        tt = np.linspace(lo_t, hi_t, 2001)
        g = np.abs(fit_model_value(model, p, tt) - fit_model_value(model, p, [0.0])[0]) / np.sqrt(tt)
        i = int(np.argmax(g))
        t_opt, s_opt = float(tt[i]), float(g[i])
    return {"model": model, "p": p, "params": par, "n": n, "chi2_red": chi2 / (n - k) if n > k else None,
            "s_inf": par["S_inf"][0], "times": times, "t_opt": t_opt, "s_opt": s_opt,
            "notes": notes, "tmin": tmin, "tmax": tmax, "determined": why is None, "why": why,
            "absolute": bool(absolute)}


def fmt_pm(v, e):
    """v ± e with e to two significant digits (v alone without e)."""
    if e is None or not np.isfinite(e) or e <= 0:
        return "%.3g" % v
    if v != 0 and e < 1e-5 * abs(v):                 # e.g. data without noise
        return "%.5g ± %.1g" % (v, e)
    if abs(v) >= 1e5 or abs(v) < 1e-3 or e >= 1e5:
        return "%.3g ± %.2g" % (v, e)
    d = max(0, 1 - int(math.floor(math.log10(e))))
    return "%.*f ± %.*f" % (d, v, d, e)


def fmt_time(v, e=None):
    """A time in s, ± e, with minutes added from 2 min."""
    s = fmt_pm(v, e) + " s"
    if v >= 120:
        s += " (%.3g min)" % (v / 60.0)
    return s


def fit_summary(f, ascii_only=False):
    """One line: the fitted parameters and the largest S/sqrt(t)."""
    pm = (lambda v, e: fmt_pm(v, e).replace("±", "+/-")) if ascii_only else fmt_pm
    tm = (lambda v, e=None: fmt_time(v, e).replace("±", "+/-")) if ascii_only else fmt_time
    names = {"S_inf": "S_inf" if ascii_only else "S∞", "S_0": "S_0" if ascii_only else "S₀",
             "T_B": "T_B", "T_1": "T_1" if ascii_only else "T₁", "T_2": "T_2" if ascii_only else "T₂",
             "beta": "beta" if ascii_only else "β", "f_1": "f_1" if ascii_only else "f₁"}
    parts = []
    for k, (v, e) in f["params"].items():
        parts.append("%s %s" % (names[k], tm(v, e) if k.startswith("T_") else pm(v, e)))
    if f["model"] == "mono":
        parts.append("max S/%s %.4g at D1 = 1.26 T_B = %s"
                     % ("sqrt(t)" if ascii_only else "√t", f["s_opt"], tm(f["t_opt"])))
    else:
        parts.append("max S/%s %.4g at D1 = %s" % ("sqrt(t)" if ascii_only else "√t", f["s_opt"], tm(f["t_opt"])))
    if f.get("absolute") and f["chi2_red"] is not None:
        parts.append("%s %.3g" % ("chi2/dof" if ascii_only else "χ²/dof", f["chi2_red"]))
    return ("; " if ascii_only else " · ").join(parts)


def fit_weight_text(a, ascii_only=False):
    if a.get("fit_sigma"):
        return "weighted by 1/sigma^2" if ascii_only else "weighted by 1/σ²"
    return "weighted by NS"


def ui_text(text):
    """Notes and parameter names for the window (S_inf -> S∞ etc.)."""
    for a, b in (("S_inf", "S∞"), ("T_1", "T₁"), ("T_2", "T₂"), ("beta", "β"), ("sqrt(t)", "√t"),
                 ("chi2/dof", "χ²/dof")):
        text = text.replace(a, b)
    return text


def fit_summary_ui(f):
    """Short form for the window: the build-up time(s) first, then S∞, the other parameters
    and the largest S/√t; or why the fit is not determined."""
    if not f["determined"]:
        return ui_text("not determined: " + f["why"])
    P = f["params"]
    first = [k for k in ("T_B", "T_1", "T_2") if k in P]
    parts = ["%s %s" % (ui_text(k), fmt_time(*P[k])) for k in first]
    parts += ["%s %s" % (ui_text(k).replace("S_0", "S₀").replace("f_1", "f₁"), fmt_pm(*P[k]))
              for k in P if k not in first]
    at = fmt_time(f["t_opt"]) + (" (1.26 T_B)" if f["model"] == "mono" else "")
    parts.append("max S/√t %.4g at %s" % (f["s_opt"], at))
    if f.get("absolute") and f["chi2_red"] is not None:
        parts.append("χ²/dof %.3g" % f["chi2_red"])
    return " · ".join(parts)



def buildup_series(results):
    """{(kind, set): records with a value and a D1, sorted by D1}, ON before OFF."""
    out = OrderedDict()
    for kind in ("ON", "OFF"):
        for s in sorted(set(r["set"] for r in results)):
            pts = sorted([r for r in results if r["kind"] == kind and r["set"] == s
                          and r["y"] is not None and r["d1"] is not None], key=lambda r: r["d1"])
            if pts:
                out[(kind, s)] = pts
    return out


def buildup_view(results, errm):
    """The points of each build-up series: {(kind, set): {"x", "y", "e" (sigma or None per
    point), "ns" (scans per point), "n" (records per point), "recs" (the records of each
    point)}}. With errm 'repeats', one series per kind (set 0): the mean over the records
    with the same D1 (in any set), with its standard error."""
    out = OrderedDict()
    if errm == "repeats" and any(r.get("cond") for r in results):
        # several frequencies: one mean series per frequency (key (kind, -condition))
        for kind in ("ON", "OFF"):
            for k in sorted(set(r["cond"] for r in results if r.get("cond"))):
                g = repeat_means([r for r in results if r["kind"] == kind and r.get("cond") == k
                                  and r["y"] is not None and r["d1"] is not None], "d1", "y")
                if g:
                    out[(kind, -k)] = {"x": [q["x"] for q in g], "y": [q["y"] for q in g],
                                       "e": [q["e"] for q in g], "ns": [q["ns"] for q in g],
                                       "n": [q["n"] for q in g], "recs": [q["recs"] for q in g]}
        return out
    if errm == "repeats":
        for kind in ("ON", "OFF"):
            g = repeat_means([r for r in results if r["kind"] == kind and r["y"] is not None
                              and r["d1"] is not None], "d1", "y")
            if g:
                out[(kind, 0)] = {"x": [q["x"] for q in g], "y": [q["y"] for q in g],
                                  "e": [q["e"] for q in g], "ns": [q["ns"] for q in g],
                                  "n": [q["n"] for q in g], "recs": [q["recs"] for q in g]}
        return out
    for key, pts in buildup_series(results).items():
        out[key] = {"x": [r["d1"] for r in pts], "y": [r["y"] for r in pts],
                    "e": [r.get("ey") for r in pts], "ns": [r["ns"] if r["ns"] else r["ns_run"] for r in pts],
                    "n": [1] * len(pts), "recs": [[r] for r in pts]}
    return out


def buildup_fits(view, model, fit_sigma=False):
    """{(kind, set): fit_buildup result, or {"error": text}} for each series of the view;
    weighted by 1/sigma^2 if fit_sigma and every point has an error bar, else by NS."""
    fits = OrderedDict()
    for key, v in view.items():
        e = v["e"]
        use_sigma = fit_sigma and all(x is not None and x > 0 for x in e)
        rough = key[1] <= 0 and min(v["n"]) < 3       # standard errors of 2 records: too rough
        try:
            if use_sigma and not rough:
                f = fit_buildup(v["x"], v["y"], [1.0 / x ** 2 for x in e], model, absolute=True)
                if f["chi2_red"] is not None and f["chi2_red"] > 3:
                    f["notes"].append("scatter about %.2g times the error bars (chi2/dof %.3g)%s"
                                      % (math.sqrt(f["chi2_red"]), f["chi2_red"],
                                         "" if key[1] <= 0 else "; for a weak signal the extreme or max "
                                         "of the window follows the noise, 'sum' does not"))
            else:
                f = fit_buildup(v["x"], v["y"], v["ns"], model)
                if fit_sigma:
                    f["notes"].append("weighted by NS: %s" % (
                        "fewer than 3 records at some D1, too few for weights from their spread" if rough
                        else "not every point has an error bar"))
            fits[key] = f
        except (ValueError, np.linalg.LinAlgError, FloatingPointError, OverflowError) as ex:
            fits[key] = {"error": str(ex)}
    return fits


# --------------------------------------------------------------------------
# Decay runs: fits with the small-flip-angle pulses taken into account
# --------------------------------------------------------------------------
DECAY_MODELS = OrderedDict([
    ("mono", "mono-exponential"),
    ("stretched", "stretched exponential"),
    ("biexp", "bi-exponential"),
])
DECAY_FORMULAS = {
    "mono": "S_eq + (S_0 - S_eq)*exp(-t/T1)",
    "stretched": "S_eq + (S_0 - S_eq)*exp(-(t/T1)^beta)",
    "biexp": "S_eq + S_1*exp(-t/T_1) + S_2*exp(-t/T_2), S_0 = S_eq + S_1 + S_2",
}
DECAY_FORMULAS_UI = {
    "mono": "S_eq + (S₀ − S_eq)·exp(−t/T₁)",
    "stretched": "S_eq + (S₀ − S_eq)·exp(−(t/T₁)^β)",
    "biexp": "S_eq + S₁·exp(−t/T₁) + S₂·exp(−t/T₂)",
}
DECAY_SHORT = {"mono": "mono-exp.", "stretched": "stretched", "biexp": "bi-exp."}
DECAY_NPAR = {"mono": 3, "stretched": 4, "biexp": 5}       # with S_eq free


def decay_model(name):
    """The decay model for the fit_model setting (the build-up's 'offset' has no decay form)."""
    return name if name in DECAY_MODELS else "mono"


def decay_columns(model, q, t, pulses, ct):
    """Columns of the linear amplitudes of a decay sampled by pulses (each leaves cos(theta)
    = ct of the polarization), at the times t of the records, for the nonlinear parameters q
    (times; beta). Returns (columns for S_0 or S_1, S_2, column for S_eq). Mono-exponential:
    exact, including the pulses' effect on the thermal part; the others: the deviation from
    S_eq is multiplied by ct^k, k = pulses before t."""
    t = np.asarray(t, dtype=float)
    pulses = np.asarray(pulses, dtype=float)
    k = np.array([np.count_nonzero(pulses < x - 1e-9) for x in t], dtype=float)
    ck = ct ** k
    if model == "mono":
        T = q[0]
        f = ck * np.exp(-t / T)
        extra = np.zeros(t.size)
        for i, x in enumerate(t):           # (1 - ct) * S_eq taken by each earlier pulse
            tp = pulses[pulses < x - 1e-9]
            if tp.size:
                j = np.arange(tp.size)
                extra[i] = (1.0 - ct) * np.sum(ct ** (tp.size - 1 - j) * np.exp(-(x - tp) / T))
        return [f], 1.0 - f - extra
    if model == "stretched":
        f = ck * np.exp(-(t / q[0]) ** q[1])
        return [f], 1.0 - f
    return [ck * np.exp(-t / q[0]), ck * np.exp(-t / q[1])], np.ones(t.size)


def decay_value(model, p, t, pulses, ct, s_eq=None):
    """The fitted decay at times t; p as returned by fit_decay (S_eq included or fixed)."""
    if model == "mono":
        (a,), b = decay_columns(model, [p[2]], t, pulses, ct)
        return p[0] * a + p[1] * b
    if model == "stretched":
        (a,), b = decay_columns(model, [p[2], p[3]], t, pulses, ct)
        return p[0] * a + p[1] * b
    (a1, a2), b = decay_columns(model, [p[3], p[4]], t, pulses, ct)
    return p[0] * a1 + p[1] * a2 + p[2] * b


def fit_decay(t, y, w, model, pulses, flip_deg, s_eq=None, absolute=False):
    """Weighted least squares fit of a decay y(t) sampled by pulses of flip_deg at the times
    pulses (all records of the series, with or without a value). s_eq: fixed equilibrium
    level, or None to fit it. w, absolute: as for fit_buildup. Parameters p: mono [S_0,
    S_eq, T1], stretched [S_0, S_eq, T1, beta], biexp [S_1, S_2, S_eq, T_1, T_2]."""
    t, y, w = (np.asarray(v, dtype=float) for v in (t, y, w))
    ct = math.cos(math.radians(flip_deg))
    k = DECAY_NPAR[model] - (1 if s_eq is not None else 0)
    if t.size < k:
        raise ValueError("%d point%s; the %s fit needs at least %d"
                         % (t.size, "" if t.size == 1 else "s", DECAY_MODELS[model], k))
    sw = np.sqrt(w) if absolute else np.sqrt(w / np.mean(w))
    tpos = t[t > 0]
    tmin = float(tpos.min()) if tpos.size else 1.0
    tmax = float(t.max())
    lo, hi = math.log(tmin / 30.0), math.log(tmax * 30.0)
    big = 1e300

    def q_of(u):
        if model == "stretched":
            return [math.exp(u[0]), math.exp(u[1])]
        return sorted(math.exp(x) for x in u)

    def amps(q):
        cols, beq = decay_columns(model, q, t, pulses, ct)
        if s_eq is None:
            return _amplitudes(cols + [beq], y, sw)
        return _amplitudes(cols, y - s_eq * beq, sw)

    def cost(u):
        if model == "stretched":
            if not (lo - 1 < u[0] < hi + 1 and math.log(0.1) <= u[1] <= math.log(3.0)):
                return big
        elif any(not (lo - 1 < x < hi + 1) for x in u):
            return big
        return amps(q_of(u))[1]

    grid = np.linspace(lo, hi, 121)
    if model == "biexp":
        g = grid[::4]
        starts = [min(([a, b] for i, a in enumerate(g) for b in g[i + 1:]), key=cost)]
    elif model == "stretched":
        u0 = min(grid, key=lambda x: cost([x, 0.0]))
        starts = [[u0, 0.0], [u0, math.log(0.5)], [u0, math.log(1.5)]]
    else:
        starts = [[min(grid, key=lambda x: cost([x]))]]
    best = None
    for s0 in starts:
        u, c = _nelder_mead(cost, s0, [0.3] * len(s0))
        if best is None or c < best[1]:
            best = (u, c)
    u, chi2 = best
    q = q_of(u)
    a = amps(q)[0]
    seq = float(a[-1]) if s_eq is None else float(s_eq)
    if model == "mono":
        p = np.array([a[0], seq, q[0]])
    elif model == "stretched":
        p = np.array([a[0], seq, q[0], q[1]])
    else:
        p = np.array([a[0], a[1], seq, q[0], q[1]])
    free = [j for j in range(p.size) if not (s_eq is not None and j == (2 if model == "biexp" else 1))]

    n = t.size
    cov = None
    if n > k or absolute:
        J = np.empty((n, len(free)))
        for col, j in enumerate(free):
            h = 1e-6 * max(abs(p[j]), 1e-12)
            pp, pm = p.copy(), p.copy()
            pp[j] += h
            pm[j] -= h
            J[:, col] = (decay_value(model, pp, t, pulses, ct) - decay_value(model, pm, t, pulses, ct)) / (2 * h)
        Jw = J * sw[:, None]
        try:
            cov = np.linalg.inv(Jw.T.dot(Jw)) * (1.0 if absolute else chi2 / (n - k))
        except np.linalg.LinAlgError:
            cov = None

    def err(grad_full):
        if cov is None:
            return None
        g = np.array([grad_full[j] for j in free])
        v = float(np.dot(g, cov.dot(g)))
        return math.sqrt(v) if v >= 0 and np.isfinite(v) else None

    def unit(j):
        e = np.zeros(p.size)
        e[j] = 1.0
        return e
    par = OrderedDict()
    notes = []
    fixed = s_eq is not None
    if model == "biexp":
        par["T_1"] = (p[3], err(unit(3)))
        par["T_2"] = (p[4], err(unit(4)))
        par["S_0"] = (p[0] + p[1] + p[2], err(np.array([1.0, 1.0, 0.0 if fixed else 1.0, 0, 0])))
        par["S_eq"] = (p[2], None if fixed else err(unit(2)))
        s1 = p[0] + p[1]
        if s1:
            par["f_1"] = (p[0] / s1, err(np.array([p[1] / s1 ** 2, -p[0] / s1 ** 2, 0, 0, 0])))
        times = [p[3], p[4]]
        s0, sq = par["S_0"][0], p[2]
    else:
        par["T1"] = (p[2], err(unit(2)))
        par["S_0"] = (p[0], err(unit(0)))
        par["S_eq"] = (p[1], None if fixed else err(unit(1)))
        if model == "stretched":
            par["beta"] = (p[3], err(unit(3)))
            if p[3] <= 0.101 or p[3] >= 2.99:
                notes.append("beta at the limit of the search (0.1 to 3)")
        times = [p[2]]
        s0, sq = p[0], p[1]
    why = None
    if max(times) >= tmax * 29.0:
        why = "T1 beyond 30 times the last time (hardly any decay yet)"
    elif min(times) <= tmin / 29.0:
        why = "T1 below 1/30 of the first time (decayed before the first record)"
    if why is None and not fixed and tmax < 3.0 * max(times):
        notes.append("last time = %.2g T1: S_eq poorly determined (fix it in the viewer if known)"
                     % (tmax / max(times)))
    ratio = s0 / sq if (sq and abs(sq) > 1e-12 * abs(s0)) else None
    return {"model": model, "p": p, "params": par, "n": n, "chi2_red": chi2 / (n - k) if n > k else None,
            "times": times, "notes": notes, "determined": why is None, "why": why, "absolute": bool(absolute),
            "s_inf": s0, "s0": s0, "s_eq": sq, "s_eq_fixed": fixed, "ratio": ratio, "flip_deg": flip_deg,
            "pulses": list(pulses), "tmin": tmin, "tmax": tmax}


def decay_summary(f, ascii_only=False):
    """One line: T1 (or T_1, T_2), S_0, S_eq, the other parameters, S_0/S_eq."""
    if not ascii_only and not f["determined"]:
        return ui_text("not determined: " + f["why"])
    names = {"T1": "T1" if ascii_only else "T₁", "T_1": "T_1" if ascii_only else "T₁",
             "T_2": "T_2" if ascii_only else "T₂", "S_0": "S_0" if ascii_only else "S₀",
             "S_eq": "S_eq", "beta": "beta" if ascii_only else "β", "f_1": "f_1" if ascii_only else "f₁"}
    pm = (lambda v, e: fmt_pm(v, e).replace("±", "+/-")) if ascii_only else fmt_pm
    tm = (lambda v, e: fmt_time(v, e).replace("±", "+/-")) if ascii_only else fmt_time
    parts = []
    for key, (v, e) in f["params"].items():
        txt = tm(v, e) if key.startswith("T") else pm(v, e)
        if key == "S_eq" and f["s_eq_fixed"]:
            txt = "%.6g (fixed)" % v
        parts.append("%s %s" % (names[key], txt))
    if f["ratio"] is not None:
        parts.append("S_0/S_eq %.4g" % f["ratio"] if ascii_only else "S₀/S_eq %.4g" % f["ratio"])
    if f.get("absolute") and f["chi2_red"] is not None:
        parts.append("%s %.3g" % ("chi2/dof" if ascii_only else "χ²/dof", f["chi2_red"]))
    return ("; " if ascii_only else " · ").join(parts)


def decay_t(r):
    """Time of a decay record after the microwaves went off; the reference counts as t = 0."""
    return 0.0 if r["kind"] == "ON" else r["t"]


def decay_records(results):
    """{set: the records of the set with a time, in acquisition order (reference first)}."""
    out = OrderedDict()
    for s in sorted(set(r["set"] for r in results if r.get("t") is not None)):
        out[s] = sorted([r for r in results if r["set"] == s and r.get("t") is not None],
                        key=lambda r: (r["kind"] != "ON", r["t"]))
    return out


def decay_view(results, errm):
    """The points of each decay series: {("D", set): {"x" (t, reference 0), "y", "e", "ns",
    "n", "recs", "ref" (reference point?), "pulses" (times of every record of the set, with or
    without a value)}}. With errm 'repeats', one series (set 0): the mean over the sets of the
    k-th record of each, with its standard error."""
    per = decay_records(results)
    out = OrderedDict()
    if errm == "repeats" and per:
        n = max(len(v) for v in per.values())
        v = {"x": [], "y": [], "e": [], "ns": [], "n": [], "recs": [], "ref": [], "pulses": []}
        for i in range(n):
            g = [recs[i] for recs in per.values() if i < len(recs)]
            v["pulses"].append(float(np.mean([decay_t(r) for r in g])))
            gy = [r for r in g if r["y"] is not None]
            if not gy:
                continue
            ys = np.array([r["y"] for r in gy], dtype=float)
            v["x"].append(float(np.mean([decay_t(r) for r in gy])))
            v["y"].append(float(np.mean(ys)))
            v["e"].append(float(np.std(ys, ddof=1) / math.sqrt(ys.size)) if ys.size > 1 else None)
            v["ns"].append(sum((r["ns"] or r["ns_run"]) for r in gy))
            v["n"].append(ys.size)
            v["recs"].append(gy)
            v["ref"].append(gy[0]["kind"] == "ON")
        if v["x"]:
            out[("D", 0)] = v
        return out
    for s, recs in per.items():
        pts = [r for r in recs if r["y"] is not None]
        if pts:
            out[("D", s)] = {"x": [decay_t(r) for r in pts], "y": [r["y"] for r in pts],
                             "e": [r.get("ey") for r in pts],
                             "ns": [r["ns"] if r["ns"] else r["ns_run"] for r in pts],
                             "n": [1] * len(pts), "recs": [[r] for r in pts],
                             "ref": [r["kind"] == "ON" for r in pts],
                             "pulses": [decay_t(r) for r in recs]}
    return out


def decay_fits(view, model, fit_sigma, s_eq, flip_deg):
    """{key: fit_decay result, or {"error": text}} for each series of the view; weights as
    for buildup_fits."""
    fits = OrderedDict()
    for key, v in view.items():
        e = v["e"]
        use_sigma = fit_sigma and all(x is not None and x > 0 for x in e)
        rough = key[1] == 0 and min(v["n"]) < 3
        try:
            if use_sigma and not rough:
                f = fit_decay(v["x"], v["y"], [1.0 / x ** 2 for x in e], model, v["pulses"], flip_deg,
                              s_eq, absolute=True)
                if f["chi2_red"] is not None and f["chi2_red"] > 3:
                    f["notes"].append("scatter about %.2g times the error bars (chi2/dof %.3g)"
                                      % (math.sqrt(f["chi2_red"]), f["chi2_red"]))
            else:
                f = fit_decay(v["x"], v["y"], v["ns"], model, v["pulses"], flip_deg, s_eq)
                if fit_sigma:
                    f["notes"].append("weighted by NS: %s" % (
                        "fewer than 3 records at some time, too few for weights from their spread" if rough
                        else "not every point has an error bar"))
            fits[key] = f
        except (ValueError, np.linalg.LinAlgError, FloatingPointError, OverflowError) as ex:
            fits[key] = {"error": str(ex)}
    return fits


def decay_series_name(key, multi):
    if key[1] == 0:
        return "mean"
    return ("set %d" % key[1]) if multi else "decay"


T_LABEL = "time after the microwaves went off (s)"


def plot_decay(ax1, a, ascii_only=False, ms=5):
    """The decay series of a with their error bars and fitted curves on ax1: the curve as
    sampled (with the pulses' losses) and, thinner, the decay without them. The reference
    is a diamond at t = 0 (on a log axis at the left edge). Returns (artists, view, scales)."""
    view = decay_view(a["results"], a["error_bars"])
    fits, norm, multi = a["fits"], a["normalize"], a["multi_set"]
    ct = math.cos(math.radians(a["flip_deg"]))
    xs = [x for v in view.values() for x in v["x"] if x > 0]
    logx = a["log_d1"] and bool(xs)
    x0 = (min(xs) / 3.0) if logx else 0.0          # where the reference is drawn
    tt = None
    if xs:
        if logx:
            tt = np.exp(np.linspace(math.log(min(xs) / 2.0), math.log(max(xs) * 1.5), 400))
        else:
            tt = np.linspace(0.0, max(xs) * 1.05, 400)
    arts, scales = [], {}
    ref_done = False                               # one legend entry for the references
    for i, (key, v) in enumerate(view.items()):
        col = SET_COLORS[i % len(SET_COLORS)]
        f = fits.get(key)
        ok = f is not None and "error" not in f
        scale = 1.0
        if norm:
            if not ok or not f["determined"] or not f["s0"]:
                continue
            scale = 1.0 / f["s0"]
        scales[key] = scale
        name = decay_series_name(key, multi)
        px = [x0 if r else x for x, r in zip(v["x"], v["ref"])]
        withe = [(x, y, e) for x, y, e in zip(px, v["y"], v["e"]) if e is not None]
        if withe:
            c = ax1.errorbar([q[0] for q in withe], [q[1] * scale for q in withe],
                             yerr=[q[2] * scale for q in withe], fmt="none", ecolor=col,
                             elinewidth=0.9, capsize=2.5, zorder=2.5)
            arts += [x for x in [c.lines[0]] + list(c.lines[1]) + list(c.lines[2]) if x is not None]
        dx = [x for x, r in zip(px, v["ref"]) if not r]
        dy = [y * scale for y, r in zip(v["y"], v["ref"]) if not r]
        arts += ax1.plot(dx, dy, ls="none", marker="o", color=col, ms=ms, label=name, zorder=3)
        rx = [x for x, r in zip(px, v["ref"]) if r]
        if rx:
            ry = [y * scale for y, r in zip(v["y"], v["ref"]) if r]
            arts += ax1.plot(rx, ry, ls="none", marker="D", color=col, mfc="none", ms=ms + 1, mew=1.4,
                             label=None if ref_done else "%s (t = 0%s)" % (
                                 "references" if multi else "reference", ", drawn at the left" if logx else ""),
                             zorder=3)
            ref_done = True
        if ok and tt is not None:
            p, pulses = f["p"], v["pulses"]
            lab = ("%s fit" % name) if multi or a["error_bars"] == "repeats" else "fit"
            if f["determined"]:
                P = f["params"]
                if f["model"] == "biexp":
                    lab += (", T1 %.3g s, T2 %.3g s" if ascii_only else ", T₁ %.3g s, T₂ %.3g s") \
                        % (P["T_1"][0], P["T_2"][0])
                else:
                    lab += (", T1 %.3g s" if ascii_only else ", T₁ %.3g s") % P["T1"][0]
                    if f["model"] == "stretched":
                        lab += (", beta %.2f" if ascii_only else ", β %.2f") % P["beta"][0]
            else:
                lab += ": not determined"
            arts += ax1.plot(tt, decay_value(f["model"], p, tt, pulses, ct) * scale,
                             "-" if f["determined"] else "--", color=col, lw=1.1, label=lab, zorder=2)
            if f["determined"]:
                arts += ax1.plot(tt, decay_value(f["model"], p, tt, [], 1.0) * scale, ":", color=col,
                                 lw=1.0, label="without the pulses' losses" if i == 0 else None, zorder=1.5)
    return arts, view, scales


def decay_xlim(ax1, a, view):
    xs = [x for v in view.values() for x in v["x"] if x > 0]
    if a["log_d1"] and xs:
        ax1.set_xscale("log")
        ax1.set_xlim(min(xs) / 4.0, max(xs) * 1.6)
        ax1.xaxis.set_major_formatter(FuncFormatter(lambda v, pos: "%g" % v))
    elif xs:
        ax1.set_xlim(-0.02 * max(xs), max(xs) * 1.07)


def decay_ylabel(a, ascii_only=False):
    if a["normalize"]:
        return "S / S_0 (fitted)" if ascii_only else "S / S₀ (fitted)"
    return "FID(t0) / (NS*RG)" if a["fid_mode"] else "intensity per scan"


def draw_decay(p, a, runpath):
    """The decay against the time after the microwaves went off (ax1), the FID phase below it
    if shown (ax3), and for plot.png the latest spectrum (ax2)."""
    p.layout(a["show_fid_phase"])
    ax1, ax2, ax1b, ax3 = p.ax1, p.ax2, p.ax1b, p.ax3
    fig = p.fig
    if ax1.get_xscale() != "linear":
        ax1.set_xscale("linear")
    ax1.clear()
    if ax2 is not None:
        ax2.clear()
    ax1b.clear()
    ax1b.set_visible(False)
    if ax3 is not None:
        ax3.clear()
    res, multi = a["results"], a["multi_set"]
    arts, view, scales = plot_decay(ax1, a)
    pts = [(key, i) for key, v in view.items() if key in scales for i in range(len(v["x"]))]
    if pts:
        allr = [r for key, v in view.items() if key in scales for rs in v["recs"] for r in rs]
        last = max(allr, key=lambda q: q["expno"])
        for key, v in view.items():
            if key not in scales:
                continue
            for i, rs in enumerate(v["recs"]):
                if last in rs:
                    xs = [x for x in v["x"] if x > 0]
                    x = v["x"][i] if not v["ref"][i] else ((min(xs) / 3.0) if (a["log_d1"] and xs) else 0.0)
                    ax1.plot([x], [v["y"][i] * scales[key]], "o", color="#c0392b", ms=8, mfc="none", mew=1.8,
                             zorder=4)
        ax1.legend(fontsize=8, loc="best")
    else:
        ax1.text(0.5, 0.5, "waiting for the first record" if not view else
                 "no fit to normalize to (see the lines above)", transform=ax1.transAxes,
                 ha="center", va="center", color="0.4")
    ax1.set_ylabel(decay_ylabel(a))
    ax1.axhline(0.0, color="0.6", lw=0.8)
    decay_xlim(ax1, a, view)
    if ax3 is not None:
        on = [r for r in res if r.get("t") is not None and r["fid"] and r["fid"]["phase_rel"] is not None]
        for i, (s, recs) in enumerate(decay_records(res).items()):
            q = [r for r in on if r["set"] == s]
            if q:
                ax3.plot([max(decay_t(r), 1e-9) for r in q], [r["fid"]["phase_rel"] for r in q], ls="none",
                         marker="o", color=SET_COLORS[i % len(SET_COLORS)], ms=4)
        if not on:
            ax3.text(0.5, 0.5, "no FID phase (see the lines above the plot)", transform=ax3.transAxes,
                     ha="center", va="center", color="0.4")
        ax3.axhline(0.0, color="0.6", lw=0.8)
        if p.compact:
            ax3.set_title("FID phase (deg), relative to the reference record", loc="left", fontsize=8)
        else:
            ax3.set_ylabel("FID phase (deg)", fontsize=9)
        ax3.set_xlabel(T_LABEL)
        ax3.grid(True, color="0.9")
        ax1.tick_params(labelbottom=False)
        fig.align_ylabels([ax1, ax3])
    else:
        ax1.set_xlabel(T_LABEL)
    ax1.grid(True, color="0.9")
    if p.compact:
        p.fit_layout()
        return
    model = a["fit_model"]
    lines = ["fit: %s, %s (%s; each record corrected for the %g deg pulses before it; +/- one standard error)"
             % (DECAY_MODELS[model], DECAY_FORMULAS[model], fit_weight_text(a, True), a["flip_deg"])]
    if a["error_bars"] != "none":
        lines.append(error_text(a, ascii_only=True))
    for key, f in a["fits"].items():
        name = decay_series_name(key, multi)
        if "error" in f:
            lines.append("%s: no fit: %s" % (name, f["error"]))
            continue
        lines.append("%s: %s" % (name, decay_summary(f, ascii_only=True)))
        lines += ["%s: NOTE: %s" % (name, n) for n in
                  f["notes"] + ([] if f["determined"] else ["not determined: " + f["why"]])]
    lines.extend(phase_status(a))
    lines += decay_timing(a, ascii_only=True)
    bad = [r for r in res if r["value"] is None
           and not (a["fid_mode"] and r["fid"]["read"] and r["fid"]["g"] is None)]
    for r in bad[-3:]:
        lines.append("expno %d: %s" % (r["expno"], r["note"]))
    ax1.set_title("\n".join(lines), loc="left", fontsize=8, color="0.25", family="monospace")
    draw_latest(ax2, a)
    meta = a["meta"]
    status = "running" if a["ended"] is None else a["ended"]
    what = mode_label(a["mode"], a) if a["fid_mode"] else "%s, %s" % (window_text(a), a["mode"])
    fig.suptitle("%s  |  %s  |  %s\n%s  |  decay, %s  |  %d records  |  %s"
                 % (meta.get("sample", ""), meta.get("conditions", ""),
                    os.path.basename(meta.get("dataset_dir", "")) or os.path.dirname(runpath),
                    run_label(runpath), what, len(res), status), fontsize=9)
    relayout(fig, 0.05 if p.with_text else 0.0, 0.92)


def draw_chirp2d(p, a, runpath):
    """The chirp map (ax1, its colour bar in p.sec_axes) and for plot.png the latest spectrum
    (ax2) and the lines above the map."""
    p.layout(False)
    ax1, ax2, ax1b = p.ax1, p.ax2, p.ax1b
    fig = p.fig
    ax1.set_xscale("linear")                     # clear() would set limits (0, 1) on log axes
    ax1.set_yscale("linear")
    ax1.clear()
    ax1b.clear()
    ax1b.set_visible(False)
    if ax2 is not None:
        ax2.clear()
    cax, cells = plot_chirp_map(ax1, a, compact=p.compact)
    if cax is not None:
        p.sec_axes = [cax]
    if p.compact:
        p.fit_layout()
        return
    res = a["results"]
    lines = ["%s: %s" % (key, row) for key, row, warn in chirp_info_rows(a, ascii_only=True)]
    lines += off_lines(a)
    if a["error_bars"] != "none":
        lines.append(error_text(a, ascii_only=True))
    lines.extend(phase_status(a))
    bad = [r for r in res if r["kind"] == "ON" and r["value"] is None
           and not (a["fid_mode"] and r["fid"]["read"] and r["fid"]["g"] is None)]
    for r in bad[-3:]:
        lines.append("expno %d: %s" % (r["expno"], r["note"]))
    ax1.set_title("\n".join(lines), loc="left", fontsize=8, color="0.25", family="monospace")
    draw_latest(ax2, a)
    meta = a["meta"]
    status = "running" if a["ended"] is None else a["ended"]
    what = mode_label(a["mode"], a) if a["fid_mode"] else "%s, %s" % (window_text(a), a["mode"])
    fig.suptitle("%s  |  %s  |  %s\n%s  |  chirp grid, %s  |  %d records  |  %s"
                 % (meta.get("sample", ""), meta.get("conditions", ""),
                    os.path.basename(meta.get("dataset_dir", "")) or os.path.dirname(runpath),
                    run_label(runpath), what, len(res), status), fontsize=9)
    relayout(fig, 0.05 if p.with_text else 0.0, 0.92)


def decay_timing(a, ascii_only=False):
    """One line on how well the records met their target times ([] if there is nothing yet)."""
    recs = [r for r in a["results"] if r.get("t") is not None and r["kind"] == "OFF"
            and r.get("target") is not None]
    if not recs:
        return []
    dev = [r["t"] - r["target"] for r in recs]
    late = [r for r in recs if r["t"] - r["target"] > 2.0]
    txt = "record times: within %.1f s of their targets" % max(abs(d) for d in dev)
    if late:
        txt = ("record times: %d of %d later than their targets by more than 2 s (targets too close "
               "together; the actual times are used)" % (len(late), len(recs)))
    return [txt]


def decay_info(a, runpath):
    """Rows (key, text, warn) for a decay run, for the window."""
    rows = profile_info(a, runpath)[:1]
    model = a["fit_model"]
    if a["fid_mode"]:
        meas = [mode_label(a["mode"], a), grpdly_text(a["results"]), "per NS·RG"]
    else:
        proc = spectrum_status(a)
        meas = [window_text(a).replace("+/-", "±"), a["mode"],
                "; ".join(proc) if proc else "spectra as processed by TopSpin"]
    meas.append("fit: %s %s, %s, S_eq %s, corrected for the earlier %g° pulses; ± 1 standard error"
                % (DECAY_MODELS[model], DECAY_FORMULAS_UI[model], fit_weight_text(a),
                   "fixed at %g" % a["s_eq_fixed"] if a["s_eq_fixed"] is not None else "fitted",
                   a["flip_deg"]))
    if a["error_bars"] != "none":
        meas.append(error_text(a))
    rows.append(("Measure", " · ".join(meas), False))
    notes = []
    for key, f in a["fits"].items():
        name = decay_series_name(key, a["multi_set"]).capitalize()
        if "error" in f:
            rows.append((name, "no fit: %s" % f["error"], True))
            continue
        rows.append((name, decay_summary(f), not f["determined"]))
        notes += ["%s %s" % (name, ui_text(n)) for n in f["notes"]]
    if not a["fits"]:
        rows.append(("", "waiting for the first record", False))
    t = decay_timing(a)
    if t:
        rows.append(("Timing", t[0].replace("record times: ", ""), "later" in t[0]))
    if notes:
        rows.append(("Note", "; ".join(notes), True))
    for line in fid_status(a):
        if line.startswith("WARNING: "):
            rows.append(("Warning", line[len("WARNING: "):], True))
    bad = [r for r in a["results"] if r["value"] is None
           and not (a["fid_mode"] and r["fid"]["read"] and r["fid"]["g"] is None)]
    for r in bad[-3:]:
        rows.append(("Warning", "expno %d: %s" % (r["expno"], r["note"]), True))
    return rows


def write_decay_tsv(path, a):
    """values.tsv of a decay: one row per record with its time and the fitted value; the fits
    in the header."""
    if a["fid_mode"]:
        what = "mode %s (intensity_per_scan = FID(t0) / (NS*RG))" % mode_label(a["mode"], a)
    else:
        what = "%s, mode %s" % (window_text(a), a["mode"])
    fits, em = a["fits"], a["error_bars"]
    ct = math.cos(math.radians(a["flip_deg"]))
    view = decay_view(a["results"], em)
    with open(path, "w") as fh:
        fh.write("# decay; %s; t = time of the record's pulse after the microwaves went off "
                 "(the reference: t_s as measured, fitted at 0)\n" % what)
        st = phase_status(a)
        fh.write("# %s\n" % ("; ".join(st) if st else "phase: as processed by TopSpin"))
        fh.write("# fit: %s, %s; least squares %s; S_eq %s; each record corrected for the %g deg pulses "
                 "before it; +/- one standard error\n"
                 % (DECAY_MODELS[a["fit_model"]], DECAY_FORMULAS[a["fit_model"]], fit_weight_text(a, True),
                    "fixed at %g" % a["s_eq_fixed"] if a["s_eq_fixed"] is not None else "fitted", a["flip_deg"]))
        if em != "none":
            fh.write("# %s\n" % error_text(a, ascii_only=True))
        for key, f in fits.items():
            name = decay_series_name(key, a["multi_set"])
            if "error" in f:
                fh.write("# %s: no fit: %s\n" % (name, f["error"]))
            else:
                notes = f["notes"] + ([] if f["determined"] else ["not determined: " + f["why"]])
                fh.write("# %s: %s%s\n" % (name, decay_summary(f, ascii_only=True),
                                          "".join("; NOTE: " + n for n in notes)))
        for line in decay_timing(a, ascii_only=True):
            fh.write("# %s\n" % line)
        extra = {"none": "", "noise": "\tsigma_per_scan", "repeats": "\tmean_per_scan\tsem_per_scan\tn_repeats"}[em]
        fh.write("expno\tkind\tlabel\tset\tt_s\ttarget_s\td1_s\tns\tintensity_per_scan\tppm_of_point\t"
                 "fit_per_scan\tnote%s\n" % extra)
        for r in a["results"]:
            key = ("D", 0 if em == "repeats" else r["set"])
            f, fv = fits.get(key), ""
            if f is not None and "error" not in f and r.get("t") is not None and key in view:
                fv = "%.6g" % decay_value(f["model"], f["p"], [decay_t(r)], view[key]["pulses"], ct)[0]
            cols = ""
            if em == "noise":
                cols = "\t" + ("" if r["ey"] is None else "%.4g" % r["ey"])
            elif em == "repeats":
                vp = view_point(view, r)
                if vp is None:
                    cols = "\t\t\t"
                else:
                    v, i = view[vp[0]], vp[1]
                    cols = "\t%.6g\t%s\t%d" % (v["y"][i], "" if v["e"][i] is None else "%.4g" % v["e"][i], v["n"][i])
            fh.write("%d\t%s\t%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s%s\n" % (
                r["expno"], r["kind"], r["label"], r["set"],
                "" if r.get("t") is None else "%.3f" % r["t"],
                "" if r.get("target") is None else "%g" % r["target"],
                "" if r["d1"] is None else "%g" % r["d1"],
                r["ns"] if r["ns"] is not None else r["ns_run"],
                "" if r["value"] is None else "%.6g" % r["value"],
                "" if r["at"] is None else "%.2f" % r["at"], fv, r["note"], cols))


def write_decay_eps(path, a, aspect=None):
    """The decay as shown, for Adobe Illustrator as write_profile_eps."""
    from matplotlib.backends.backend_ps import FigureCanvasPS
    if not decay_view(a["results"], a["error_bars"]):
        raise ValueError("no record with a value yet")
    pts = [r for r in a["results"] if r.get("t") is not None and r["fid"] and r["fid"]["phase_rel"] is not None]
    with_ph = a["show_fid_phase"] and bool(pts)
    with matplotlib.rc_context(EPS_RC):
        h = min(5.0, max(2.0, EPS_WIDTH * aspect)) if aspect else (4.4 if with_ph else 3.2)
        fig = Figure(figsize=(EPS_WIDTH, h))
        FigureCanvasPS(fig)
        if with_ph:
            gs = fig.add_gridspec(2, 1, height_ratios=[2.6, 1])
            ax1 = fig.add_subplot(gs[0, 0])
            ax3 = fig.add_subplot(gs[1, 0], sharex=ax1)
        else:
            ax1, ax3 = fig.add_subplot(111), None
        lines, view, scales = plot_decay(ax1, a, ascii_only=True, ms=4)
        ax1.set_ylabel(decay_ylabel(a, ascii_only=True))
        lines.append(ax1.axhline(0.0, color="0.6", lw=0.6, zorder=0))
        ax1.legend(fontsize=8, frameon=False, loc="best")
        decay_xlim(ax1, a, view)
        if ax3 is not None:
            for i, (s, recs) in enumerate(decay_records(a["results"]).items()):
                q = [r for r in pts if r["set"] == s]
                if q:
                    lines += ax3.plot([max(decay_t(r), 1e-9) for r in q], [r["fid"]["phase_rel"] for r in q],
                                      ls="none", marker="o", color=SET_COLORS[i % len(SET_COLORS)], ms=3)
            lines.append(ax3.axhline(0.0, color="0.6", lw=0.6, zorder=0))
            ax3.set_ylabel("FID phase (deg)")
            ax3.set_xlabel(T_LABEL)
            ax1.tick_params(labelbottom=False)
        else:
            ax1.set_xlabel(T_LABEL)
        for ln in lines:
            ln.set_clip_on(False)
        fig.tight_layout()
        save_eps_for_illustrator(fig, path)


# --------------------------------------------------------------------------
# Power-dependence runs: the enhancement against the mm-wave power at one frequency
# --------------------------------------------------------------------------
POWDEP_FULL_V = 0.4                    # full drive (MAX_AWG_VOLTAGE in dnp_core.py)
POWDEP_MODELS = OrderedDict([("saturation", "saturation curve"), ("none", "no fit")])
POWDEP_SHORT = {"saturation": "saturation", "none": "none"}
POWDEP_H_RANGE = (1e-3, 1e3)           # P_half is searched in this range (fractions of full power)


def powdep_model(name):
    return name if name in POWDEP_MODELS else "saturation"


def powdep_formula(offset, ascii_only=False):
    if ascii_only:
        return ("y_0 + " if offset else "") + "A*P/(P + P_half)"
    return ("y₀ + " if offset else "") + "A·P/(P + P½)"


def mono_slopes(xs, ys):
    """Slopes at the points for a monotone piecewise-cubic (Fritsch-Carlson, as PCHIP)
    interpolation of increasing data; the same as in dnp_core.py."""
    n = len(xs)
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    if n == 2:
        return [d[0], d[0]]
    m = [d[0]] + [0.0] * (n - 2) + [d[-1]]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    return m


def mono_interp(xs, ys, m, x):
    """The interpolant through (xs, ys) with slopes m at x (xs[0] <= x <= xs[-1])."""
    i = 0
    while i < len(xs) - 2 and x > xs[i + 1]:
        i += 1
    h = xs[i + 1] - xs[i]
    t = (x - xs[i]) / h
    return ((2 * t ** 3 - 3 * t ** 2 + 1) * ys[i] + (t ** 3 - 2 * t ** 2 + t) * h * m[i]
            + (-2 * t ** 3 + 3 * t ** 2) * ys[i + 1] + (t ** 3 - t ** 2) * h * m[i + 1])


def read_power_cal(path):
    """(freq_GHz or None, [V], [mW]) from awg_power_cal.txt ('mV mW' per line, optionally
    'freq_GHz = <GHz>'; '#' starts a comment)."""
    freq, pts = None, []
    with open(path) as fh:
        for line in fh:
            body = line.split("#", 1)[0].strip()
            if not body:
                continue
            m = re.match(r"freq_GHz\s*=\s*(\S+)$", body)
            if m:
                freq = float(m.group(1))
                continue
            parts = body.replace(",", " ").split()
            if len(parts) != 2:
                raise ValueError("line '%s' is not 'mV mW'" % body)
            pts.append((float(parts[0]) / 1000.0, float(parts[1])))
    pts.sort()
    return freq, [p[0] for p in pts], [p[1] for p in pts]


def power_cal(meta):
    """The source calibration of a power-dependence run: {"freq", "v", "p", "m", "p_full",
    "full_v", "source"} from cal_mV and cal_mW in run.txt, else from awg_power_cal.txt next
    to this file; None if neither can be used."""
    try:
        full_v = float(meta.get("full_power_V", POWDEP_FULL_V))
    except ValueError:
        full_v = POWDEP_FULL_V
    try:
        pts = sorted(zip([float(x) / 1000.0 for x in meta["cal_mV"].split(",")],
                         [float(x) for x in meta["cal_mW"].split(",")]))
        f = meta.get("cal_freq_GHz", "none").strip()
        freq = None if f in ("", "none") else float(f)
        source = "run.txt"
    except (KeyError, ValueError):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "awg_power_cal.txt")
        try:
            freq, vs, ps = read_power_cal(path)
        except (OSError, ValueError):
            return None
        pts, source = list(zip(vs, ps)), path
    vs, ps = [p[0] for p in pts], [p[1] for p in pts]
    if len(vs) < 2 or vs[-1] < full_v - 1e-9 or any(
            not (vs[i] > vs[i - 1] and ps[i] > ps[i - 1]) for i in range(1, len(vs))):
        return None
    cal = {"freq": freq, "v": vs, "p": ps, "m": mono_slopes(vs, ps), "full_v": full_v, "source": source}
    cal["p_full"] = mono_interp(vs, ps, cal["m"], full_v)
    return cal


def cal_power(cal, v):
    """Source power (mW, at the calibration frequency) at drive voltage v; None outside the
    calibration."""
    if v is None or not cal["v"][0] - 1e-9 <= v <= cal["v"][-1] + 1e-9:
        return None
    return mono_interp(cal["v"], cal["p"], cal["m"], min(max(v, cal["v"][0]), cal["v"][-1]))


def cal_text(cal, ascii_only=False):
    """'0.4 V = 59.6 mW at 526.012 GHz'."""
    return "%g V = %.3g mW%s" % (cal["full_v"], cal["p_full"],
                                 (" at %.3f GHz" % cal["freq"]) if cal["freq"] is not None else "")


def fit_saturation(x, y, w, offset=False, absolute=False):
    """Least-squares fit of y = [y_0 +] A*x/(x + h) with weights w (x: fraction of full
    power). A and y_0 are linear; h is searched on a log grid within POWDEP_H_RANGE and then
    refined. Standard errors from the Jacobian, scaled by the residual variance (or not, if
    absolute: w = 1/sigma^2). Returns a dict (see the end)."""
    x, y, w = np.asarray(x, float), np.asarray(y, float), np.asarray(w, float)
    n, npar = x.size, (3 if offset else 2)
    if n < npar + 1:
        raise ValueError("%d points; the fit needs at least %d" % (n, npar + 1))
    if np.min(x) <= 0:
        raise ValueError("a power of zero or below")
    sw = np.sqrt(w)

    def amps(h):
        f = x / (x + h)
        B = np.column_stack(([np.ones(n)] if offset else []) + [f])
        coef = np.linalg.lstsq(B * sw[:, None], y * sw, rcond=None)[0]
        r = y - B.dot(coef)
        return coef, float(np.sum(w * r * r))
    lo, hi = math.log(POWDEP_H_RANGE[0]), math.log(POWDEP_H_RANGE[1])
    grid = np.linspace(lo, hi, 121)
    costs = [amps(math.exp(g))[1] for g in grid]
    i = int(np.argmin(costs))
    a_, b_ = grid[max(i - 1, 0)], grid[min(i + 1, grid.size - 1)]
    g = 0.5 * (math.sqrt(5.0) - 1.0)
    c_, d_ = b_ - g * (b_ - a_), a_ + g * (b_ - a_)
    fc, fd = amps(math.exp(c_))[1], amps(math.exp(d_))[1]
    for _ in range(80):
        if fc < fd:
            b_, d_, fd = d_, c_, fc
            c_ = b_ - g * (b_ - a_)
            fc = amps(math.exp(c_))[1]
        else:
            a_, c_, fc = c_, d_, fd
            d_ = a_ + g * (b_ - a_)
            fd = amps(math.exp(d_))[1]
    lh = 0.5 * (a_ + b_)
    h = math.exp(lh)
    coef, cost = amps(h)
    y0 = float(coef[0]) if offset else 0.0
    A = float(coef[-1])
    J = np.column_stack(([np.ones(n)] if offset else []) + [x / (x + h), -A * x / (x + h) ** 2])
    dof = n - npar
    chi2 = cost / dof if dof > 0 else None
    s2 = 1.0 if absolute else (chi2 if chi2 else 0.0)
    try:
        cov = np.linalg.inv((J * w[:, None]).T.dot(J)) * s2
        err = [math.sqrt(v) if v >= 0 else float("nan") for v in np.diag(cov)]
    except np.linalg.LinAlgError:
        err = [float("nan")] * npar
    e_y0 = err[0] if offset else None
    eA, eh = err[-2], err[-1]
    notes, why = [], ""
    if lh <= lo + 0.05:
        why = "already level at the lowest power (P_half below %g of full power)" % POWDEP_H_RANGE[0]
    elif lh >= hi - 0.05:
        why = "no levelling off within the powers measured (linear in P)"
    elif not (np.isfinite(eh) and np.isfinite(eA)):
        why = "the standard errors could not be computed"
    elif eh > h:
        notes.append("P_half poorly determined (error larger than the value)")
    if h > np.max(x) and not why:
        notes.append("P_half above the highest power measured: the asymptote is an extrapolation")
    return {"offset": offset, "A": A, "eA": eA, "h": h, "eh": eh, "y0": y0, "ey0": e_y0,
            "full_frac": 1.0 / (1.0 + h), "e_full_frac": eh / (1.0 + h) ** 2 if np.isfinite(eh) else None,
            "determined": not why, "why": why, "notes": notes, "chi2_red": chi2,
            "absolute": absolute, "n": n}


def powdep_value(f, x):
    """The fitted curve at fractions x."""
    x = np.asarray(x, float)
    return f["y0"] + f["A"] * x / (x + f["h"])


def powdep_view(results, errm):
    """{(name, set): {"x" (fraction of full power), "y", "e", "ns", "n", "recs"}} of the ON
    records with a power; with errm 'repeats' one series ('mean', 0) of the means over the
    records at the same drive voltage."""
    on = [r for r in results if r["kind"] == "ON" and r["y"] is not None and r.get("pfrac") is not None]
    out = OrderedDict()
    if errm == "repeats":
        g = repeat_means(on, "pfrac", "y")
        if g:
            out[("mean", 0)] = {"x": [q["x"] for q in g], "y": [q["y"] for q in g], "e": [q["e"] for q in g],
                                "ns": [q["ns"] for q in g], "n": [q["n"] for q in g],
                                "recs": [q["recs"] for q in g]}
        return out
    for s in sorted(set(r["set"] for r in on)):
        pts = sorted([r for r in on if r["set"] == s], key=lambda r: r["pfrac"])
        out[("set", s)] = {"x": [r["pfrac"] for r in pts], "y": [r["y"] for r in pts],
                           "e": [r.get("ey") for r in pts],
                           "ns": [r["ns"] if r["ns"] else r["ns_run"] for r in pts],
                           "n": [1] * len(pts), "recs": [[r] for r in pts]}
    return out


def powdep_fits(view, model, fit_sigma, offset):
    """{key: fit_saturation result, or {"error": text}}; weights as for buildup_fits."""
    fits = OrderedDict()
    if model == "none":
        return fits
    for key, v in view.items():
        e = v["e"]
        use_sigma = fit_sigma and all(x is not None and x > 0 for x in e)
        rough = key[1] == 0 and min(v["n"]) < 3
        try:
            if use_sigma and not rough:
                f = fit_saturation(v["x"], v["y"], [1.0 / x ** 2 for x in e], offset, absolute=True)
                if f["chi2_red"] is not None and f["chi2_red"] > 3:
                    f["notes"].append("scatter about %.2g times the error bars (chi2/dof %.3g)"
                                      % (math.sqrt(f["chi2_red"]), f["chi2_red"]))
            else:
                f = fit_saturation(v["x"], v["y"], v["ns"], offset)
                if fit_sigma:
                    f["notes"].append("weighted by NS: %s" % (
                        "fewer than 3 records at some power, too few for weights from their spread" if rough
                        else "not every point has an error bar"))
            fits[key] = f
        except (ValueError, np.linalg.LinAlgError, FloatingPointError, OverflowError) as ex:
            fits[key] = {"error": str(ex)}
    return fits


def powdep_series_name(key, multi):
    if key[1] == 0:
        return "mean"
    return ("set %d" % key[1]) if multi else "fit"


def powdep_summary(f, cal, ascii_only=False):
    """One line: asymptote, P_half (fraction and mW), the share reached at full power."""
    pm = (lambda v, e: fmt_pm(v, e).replace("±", "+/-")) if ascii_only else fmt_pm
    if not f["determined"]:
        return "not determined: " + f["why"]
    parts = []
    if f["offset"]:
        parts.append("%s %s" % ("y_0" if ascii_only else "y₀", pm(f["y0"], f["ey0"])))
    parts.append("A %s" % pm(f["A"], f["eA"]))
    half = "%s %s of full power" % ("P_half" if ascii_only else "P½", pm(f["h"], f["eh"]))
    if cal is not None:
        half += " (%s mW%s)" % (pm(f["h"] * cal["p_full"], f["eh"] * cal["p_full"] if f["eh"] == f["eh"] else None),
                                (" at %.3f GHz" % cal["freq"]) if cal["freq"] is not None else "")
    parts.append(half)
    parts.append("full power reaches %.0f%% of A" % (100.0 * f["full_frac"]))
    if f.get("absolute") and f["chi2_red"] is not None:
        parts.append("%s %.3g" % ("chi2/dof" if ascii_only else "χ²/dof", f["chi2_red"]))
    return ("; " if ascii_only else " · ").join(parts)


def powdep_xlabel(a, compact=False):
    cal = a.get("power_cal")
    if cal is None:
        return "AWG drive voltage (V)"
    where = (" at %.3f GHz" % cal["freq"]) if cal["freq"] is not None else ""
    first = "sqrt(P / P_full)" if a.get("sqrt_power") else "fraction of full power, P / P_full"
    return "%s;  below: P in mW (calibration%s)" % (first, where)


def powdep_axes(ax, a, bottom_ax=None, compact=False, ascii_only=False):
    """Axes of a power-dependence plot: the drive voltage of each point along the top of ax
    (a secondary axis, returned in a list), and the power in mW under each tick of the
    bottom axis (bottom_ax, default ax)."""
    cal = a.get("power_cal")
    if cal is None:
        return []
    bottom_ax = bottom_ax or ax
    sq = a.get("sqrt_power")

    def tick(x, pos=None):
        p = (x * x if sq else x) * cal["p_full"]
        return "%g\n%.3g mW" % (round(x, 6), p) if x > 0 else "%g\n0 mW" % round(x, 6)
    bottom_ax.xaxis.set_major_locator(MaxNLocator(nbins=6))
    bottom_ax.xaxis.set_major_formatter(FuncFormatter(tick))
    out = []
    pts = sorted(set((round(r["px"], 6), r["volt"]) for r in a["results"]
                     if r["kind"] == "ON" and r.get("px") is not None and r.get("volt") is not None))
    if pts:
        top = ax.secondary_xaxis("top", functions=(lambda x: x, lambda x: x))
        top.xaxis.set_major_locator(FixedLocator([p[0] for p in pts]))
        top.xaxis.set_major_formatter(FixedFormatter(["%.3f" % p[1] for p in pts]))
        top.xaxis.set_minor_locator(NullLocator())
        top.tick_params(labelsize=7 if compact else 8, rotation=90 if len(pts) > 8 else 0)
        top.set_xlabel("AWG drive (V)", fontsize=8 if compact else 9)
        out.append(top)
    return out


def plot_powdep_fits(ax, a, lw=1.2, ascii_only=False):
    """The fitted curves (in the axis units: fraction or its square root). Returns the artists."""
    arts = []
    fits = a.get("fits") or {}
    if not fits:
        return arts
    multi = len(fits) > 1
    xmax = max([1.0] + [r["pfrac"] for r in a["results"] if r.get("pfrac") is not None])
    xf = np.linspace(0.0, xmax * 1.02, 300)
    xp = np.sqrt(xf) if a.get("sqrt_power") else xf
    for i, (key, f) in enumerate(fits.items()):
        if "error" in f:
            continue
        col = SET_COLORS[(i if key[1] else 0) % len(SET_COLORS)]
        label = ("%s, %s %.2g" % (powdep_series_name(key, multi) if multi or key[1] == 0 else "fit",
                                  "P_half" if ascii_only else "P½", f["h"])
                 if f["determined"] else None)
        arts += ax.plot(xp, powdep_value(f, xf), "-" if f["determined"] else ":", color=col, lw=lw,
                        label=label, zorder=1.5)
    return arts


def powdep_info_rows(a, ascii_only=False):
    """Rows (key, text, warn) for the window (ascii_only: for the lines above plot.png): the
    power axis and the fits."""
    rows = []
    cal = a.get("power_cal")
    meta = a["meta"]
    if cal is None:
        rows.append(("Warning", "no usable power calibration (cal_mV/cal_mW in run.txt or awg_power_cal.txt): "
                     "plotted against the drive voltage, no fit", True))
        return rows
    txt = ["x: %s of the power at %s" % ("square root of the fraction" if a.get("sqrt_power") else "fraction",
                                          cal_text(cal)),
           "calibration from %s" % ("the run file" if cal["source"] == "run.txt" else cal["source"])]
    try:
        f_run = float(meta.get("freq_GHz", "nan"))
    except ValueError:
        f_run = float("nan")
    if cal["freq"] is not None and f_run == f_run and abs(f_run - cal["freq"]) > 5e-4:
        txt.append("run at %.3f GHz: the fraction is taken to hold there, the mW only at %.3f GHz"
                   % (f_run, cal["freq"]))
    rows.append(("Power", ("; " if ascii_only else " · ").join(txt), False))
    unc = [r for r in a["results"] if r["kind"] == "ON" and r.get("volt") is not None and r.get("pfrac") is None]
    if unc:
        rows.append(("Warning", "%d record(s) outside the calibration (e.g. expno %d, %.3f V): not plotted"
                     % (len(unc), unc[0]["expno"], unc[0]["volt"]), True))
    model = a.get("fit_model")
    if model == "none":
        return rows
    fits = a.get("fits") or {}
    multi = len(fits) > 1
    for key, f in fits.items():
        name = "Fit" if not multi else "Fit %s" % powdep_series_name(key, multi)
        if "error" in f:
            rows.append((name, "no fit: %s" % f["error"], True))
            continue
        line = powdep_summary(f, cal, ascii_only)
        if f["notes"]:
            notes = "; ".join(f["notes"])
            line += "; " + notes if ascii_only else " · " + notes.replace("P_half", "P½").replace("chi2/dof", "χ²/dof")
        rows.append((name, line if ascii_only else line.replace("P_half", "P½"), not f["determined"]))
    return rows


# --------------------------------------------------------------------------
# Chirp grids: the enhancement against chirp width and chirp time at one frequency
# --------------------------------------------------------------------------
CHIRP_Z = OrderedDict([("ratio", "ε_chirp/ε_CW"), ("enh", "I_on/I_off − 1")])
CHIRP_SHAPE_NAMES = {"I": "increasing", "D": "decreasing", "V": "V-shaped", "IV": "inverted V"}
CHIRP_RATE_LINES = (1.0, 3.0, 10.0, 30.0, 100.0)    # MHz/us, guides on the map
CHIRP_EPS_SIZE = (4.6, 3.6)                         # in


def chirp_factor(shape):
    """Sweeps of the width per chirp: 2 for the V shapes."""
    return 2.0 if shape in ("V", "IV") else 1.0


def chirp_rate_of(a, w, t):
    return chirp_factor(a["meta"].get("shape", "I")) * w / t


def chirp_grid(meta, results):
    """(widths, times) of the planned grid in run.txt, else of the chirp records so far."""
    def nums(key):
        try:
            return sorted(float(x) for x in meta[key].split(","))
        except (KeyError, ValueError):
            return []
    ws, ts = nums("grid_widths_MHz"), nums("grid_times_us")
    if not ws or not ts:
        ws = sorted(set(r["width"] for r in results if r.get("width")))
        ts = sorted(set(r["ctime"] for r in results if r.get("ctime")))
    return ws, ts


def chirp_planned(meta):
    """[(width, time)] of the chirps in the plan (run.txt '# chirps'), None if not given."""
    try:
        return [tuple(float(x) for x in p.split("x")) for p in meta["chirps"].split(",")]
    except (KeyError, ValueError):
        return None


def chirp_value(r, zk):
    return r.get("ratio") if zk == "ratio" else r.get("y")


def chirp_cells(a):
    """{(width, time): {"z", "e", "n", "recs"}}: the map's quantity of the chirp records,
    the mean over the sets; e from the noise floor or (error bars 'repeats') the standard
    error over the sets."""
    zk = a["chirp_z"]
    groups = OrderedDict()
    for r in a["results"]:
        if r["kind"] != "ON" or r.get("label") != "chirp" or not r.get("width") or not r.get("ctime"):
            continue
        if chirp_value(r, zk) is None:
            continue
        groups.setdefault((r["width"], r["ctime"]), []).append(r)
    out = {}
    for key, rs in groups.items():
        zs = [chirp_value(r, zk) for r in rs]
        es = [r.get("eratio") if zk == "ratio" else r.get("ey") for r in rs]
        n = len(zs)
        e = None
        if a["error_bars"] == "repeats" and n > 1:
            e = float(np.std(zs, ddof=1) / math.sqrt(n))
        elif a["error_bars"] == "noise" and all(x is not None for x in es):
            e = math.sqrt(sum(x * x for x in es)) / n
        out[key] = {"z": float(np.mean(zs)), "e": e, "n": n, "recs": rs}
    return out


def chirp_zlabel(a, ascii_only=False):
    """What the colour shows."""
    if a["chirp_z"] == "ratio":
        return "I_chirp / I_CW" if ascii_only else "I_chirp / I_CW  (= ε_chirp/ε_CW)"
    if a["use_enh"]:
        return "FID(t0)_on / FID(t0)_off - 1" if a["fid_mode"] else "I_on / I_off - 1"
    return "FID(t0) / (NS*RG)" if a["fid_mode"] else "intensity per scan"


def chirp_edges(vals, log):
    """Cell edges around the sorted values: midpoints (geometric if log)."""
    v = np.log(np.asarray(vals, float)) if log else np.asarray(vals, float)
    if v.size == 1:
        half = math.log(1.5) if log else 0.5 * max(abs(v[0]), 1.0)
        e = np.array([v[0] - half, v[0] + half])
    else:
        mid = (v[1:] + v[:-1]) / 2.0
        e = np.concatenate(([2 * v[0] - mid[0]], mid, [2 * v[-1] - mid[-1]]))
    return np.exp(e) if log else e


def grid_index(vals, x):
    """Index of x in the sorted grid values (nearest, relative tolerance 1e-6); None if absent."""
    for i, v in enumerate(vals):
        if abs(v - x) <= 1e-6 * max(abs(v), 1e-12):
            return i
    return None


def chirp_norm(a, zs):
    """Colour scale: symmetric about 1 for I_chirp/I_CW, the data range otherwise."""
    from matplotlib.colors import Normalize
    if a["chirp_z"] == "ratio":
        v = max([abs(z - 1.0) for z in zs] + [0.02])
        return Normalize(1.0 - v * 1.05, 1.0 + v * 1.05), "RdBu_r"
    lo, hi = (min(zs), max(zs)) if zs else (0.0, 1.0)
    if hi - lo <= 1e-12 * max(abs(hi), 1.0):
        lo, hi = lo - max(abs(lo) * 0.01, 1e-9), hi + max(abs(hi) * 0.01, 1e-9)
    return Normalize(lo, hi), "viridis"


def plot_chirp_map(ax, a, compact=False, ascii_only=False, latest=True):
    """The map: chirp width across (log if a['log_width']), chirp time up (log), one cell per
    chirp of the grid coloured by the map's quantity (empty: not measured yet), its value
    written in it, lines of constant sweep rate, and the latest record outlined. Returns
    (colourbar axes or None, cells)."""
    from matplotlib.patches import Rectangle
    import matplotlib.cm as mcm
    ws, ts = chirp_grid(a["meta"], a["results"])
    cells = chirp_cells(a)
    if not ws or not ts:
        ax.text(0.5, 0.5, "waiting for the first chirp record", transform=ax.transAxes,
                ha="center", va="center", color="0.4")
        return None, cells
    logw = a["log_width"] and min(ws) > 0
    ax.set_xscale("log" if logw else "linear")
    ax.set_yscale("log")
    xe, ye = chirp_edges(ws, logw), chirp_edges(ts, True)
    Z = np.full((len(ts), len(ws)), np.nan)
    for (w, t), c in cells.items():
        i, j = grid_index(ts, t), grid_index(ws, w)
        if i is not None and j is not None:
            Z[i, j] = c["z"]
    zs = [c["z"] for c in cells.values()]
    norm, cmap_name = chirp_norm(a, zs)
    cmap = mcm.get_cmap(cmap_name)
    plan = chirp_planned(a["meta"])
    plan_ij = None if plan is None else set((grid_index(ts, t), grid_index(ws, w)) for w, t in plan)
    for i in range(len(ts)):                     # the grid, so that cells still to come show;
        for j in range(len(ws)):                 # cells not in the plan (RATE_RANGE) hatched
            out = plan_ij is not None and (i, j) not in plan_ij
            ax.add_patch(Rectangle((xe[j], ye[i]), xe[j + 1] - xe[j], ye[i + 1] - ye[i], fill=out,
                                   fc="0.93", hatch="//" if out else None, ec="0.8", lw=0.6, zorder=0.5))
    mesh = ax.pcolormesh(xe, ye, np.ma.masked_invalid(Z), cmap=cmap, norm=norm, zorder=1)
    fs_val = 7 if compact else 8
    for (w, t), c in cells.items():
        i, j = grid_index(ts, t), grid_index(ws, w)
        if i is None or j is None:
            continue
        xc = math.sqrt(xe[j] * xe[j + 1]) if logw else 0.5 * (xe[j] + xe[j + 1])
        yc = math.sqrt(ye[i] * ye[i + 1])
        rgba = cmap(norm(c["z"]))
        lum = 0.299 * rgba[0] + 0.587 * rgba[1] + 0.114 * rgba[2]
        txt = ("%.2f" if a["chirp_z"] == "ratio" else "%.3g") % c["z"]
        if c["e"] is not None:
            txt += "\n%s%.2g" % ("+/-" if ascii_only else "±", c["e"])
        if c["n"] > 1:
            txt += "\n(n=%d)" % c["n"]
        ax.text(xc, yc, txt, ha="center", va="center", fontsize=fs_val, color="white" if lum < 0.5 else "black",
                zorder=3, bbox=dict(fc=rgba, ec="none", pad=0.6))    # the rate lines stop at the text
    f = chirp_factor(a["meta"].get("shape", "I"))
    wl = np.geomspace(xe[0], xe[-1], 200) if logw else np.linspace(max(xe[0], 1e-6), xe[-1], 200)

    def fx(x):                                  # data to axes fraction
        x = np.asarray(x, float)
        if logw:
            return (np.log(x) - math.log(xe[0])) / (math.log(xe[-1]) - math.log(xe[0]))
        return (x - xe[0]) / (xe[-1] - xe[0])

    def fy(y):
        return (np.log(np.asarray(y, float)) - math.log(ye[0])) / (math.log(ye[-1]) - math.log(ye[0]))
    cu = np.array([fx(w) for w in ws for t in ts])
    cv = np.array([fy(t) for w in ws for t in ts])
    used = []
    for rate in CHIRP_RATE_LINES:               # time = f * width / rate
        tl = f * wl / rate
        inside = (tl >= ye[0]) & (tl <= ye[-1])
        if inside.sum() < 2:
            continue
        ax.plot(wl[inside], tl[inside], "--", color="0.3", lw=0.8, zorder=2)
        # the label where the line is farthest from the cell values (cell centres), in axes units
        u, v = fx(wl[inside]), fy(tl[inside])
        n = len(u)
        lo, hi = int(0.1 * n), max(int(0.1 * n) + 1, int(0.9 * n))
        edge = (np.minimum(np.minimum(u[lo:hi], 1 - u[lo:hi]), np.minimum(v[lo:hi], 1 - v[lo:hi])) < 0.05) * 10.0
        d = -edge + np.min(np.hypot(u[lo:hi, None] - cu[None, :], (v[lo:hi, None] - cv[None, :]) * 1.6), axis=1)
        if used:
            d = np.minimum(d, np.min(np.hypot(u[lo:hi, None] - np.array(used)[None, :, 0],
                                              v[lo:hi, None] - np.array(used)[None, :, 1]), axis=1) * 0.7)
        kk = lo + int(np.argmax(d))
        used.append((u[kk], v[kk]))
        ax.text(wl[inside][kk], tl[inside][kk], "%g MHz/%s" % (rate, "us" if ascii_only else "µs"), fontsize=7,
                color="0.2", ha="center", va="center", zorder=3.5,
                bbox=dict(fc="white", ec="none", alpha=None if ascii_only else 0.8, pad=0.8))
    last = [r for r in a["results"] if r["kind"] == "ON" and r.get("label") == "chirp" and r.get("width")
            and r.get("ctime") and r["value"] is not None] if latest else []
    if last:
        r = max(last, key=lambda q: q["expno"])
        i, j = grid_index(ts, r["ctime"]), grid_index(ws, r["width"])
        if i is not None and j is not None:
            ax.add_patch(Rectangle((xe[j], ye[i]), xe[j + 1] - xe[j], ye[i + 1] - ye[i], fill=False,
                                   ec="#c0392b", lw=2.0, zorder=4))
    ax.set_xlim(xe[0], xe[-1])
    ax.set_ylim(ye[0], ye[-1])
    ax.xaxis.set_major_locator(FixedLocator(ws))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, pos=None: "%g" % x))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_major_locator(FixedLocator(ts))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, pos=None: "%g" % x))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_xlabel("chirp width (MHz)")
    ax.set_ylabel("chirp time (us)" if ascii_only else "chirp time (µs)")
    cax = ax.inset_axes([1.02, 0.0, 0.035, 1.0])
    cb = ax.figure.colorbar(mesh, cax=cax)
    cb.ax.tick_params(labelsize=8)
    cb.set_label(chirp_zlabel(a, ascii_only), fontsize=8 if compact else 9)
    return cax, cells


def chirp_info_rows(a, ascii_only=False):
    """Rows (key, text, warn): the chirps, the CW record(s), and the largest value."""
    meta, res = a["meta"], a["results"]
    sep = "; " if ascii_only else " · "
    shape = meta.get("shape", "I")
    rows = []
    try:
        freq = "%.3f GHz" % float(meta.get("freq_GHz", "nan"))
    except ValueError:
        freq = "?"
    ws, ts = chirp_grid(meta, res)
    plan = chirp_planned(meta)
    planned = len(plan) if plan is not None else len(ws) * len(ts)
    chirps = [r for r in res if r["kind"] == "ON" and r.get("label") == "chirp"]
    rows.append(("Chirps", sep.join([
        "centre %s, %s (%s), AWG %s V" % (freq, shape, CHIRP_SHAPE_NAMES.get(shape, "?"), meta.get("power", "?")),
        "rate = %swidth/time" % ("2 x " if chirp_factor(shape) == 2 else ""),
        "%d of %d chirp record(s)%s" % (len(chirps), planned * max(1, int(meta.get("repeats", "1") or 1)),
                                        "" if plan is None or len(plan) == len(ws) * len(ts) else
                                        " (hatched: not in the plan)")]), False))
    cells = chirp_cells(a)
    mp = [("I_chirp/I_CW with the CW record of the set" if ascii_only else
           "I_chirp/I_CW = ε_chirp/ε_CW, with the CW record of the set")
          if a["chirp_z"] == "ratio" else chirp_zlabel(a, ascii_only)]
    if cells:
        (w, t), c = max(cells.items(), key=lambda kv: kv[1]["z"])
        mu = "us" if ascii_only else "µs"
        mp.append("largest %.4g at %g MHz, %g %s (%.3g MHz/%s)" % (c["z"], w, t, mu, chirp_rate_of(a, w, t), mu))
    rows.append(("Map", sep.join(mp), False))
    unit = "per NS*RG" if a["fid_mode"] else "per scan"
    cws = [r for r in res if r["kind"] == "ON" and r.get("label") == "cw"]
    for r in cws[-3:]:
        pre = ("set %d: " % r["set"]) if a["multi_set"] else ""
        if r["value"] is None:
            rows.append(("CW", "%sexpno %d: %s" % (pre, r["expno"], r["note"]), True))
            continue
        txt = "%sexpno %d: %.4g %s" % (pre, r["expno"], r["value"], unit)
        if a["use_enh"] and r.get("y") is not None:
            txt += "%sI_on/I_off - 1 = %.4g" % (sep, r["y"])
        rows.append(("CW", txt, False))
    if a["chirp_z"] == "enh" and not a["use_enh"]:
        rows.append(("Warning", "no OFF record or OFF reference: the map shows the intensity, not I_on/I_off - 1",
                     True))
    if a["chirp_z"] == "ratio" and chirps and not [r for r in cws if r["value"]]:
        rows.append(("Warning", "no CW record with a value: the map cannot show I_chirp/I_CW", True))
    return rows


def write_chirp_eps(path, a, aspect=None):
    """The chirp map as shown, for Adobe Illustrator as write_profile_eps."""
    from matplotlib.backends.backend_ps import FigureCanvasPS
    if not chirp_cells(a):
        raise ValueError("no chirp record with a value yet")
    with matplotlib.rc_context(EPS_RC):
        fig = Figure(figsize=(CHIRP_EPS_SIZE))        # the window's aspect does not suit a map
        FigureCanvasPS(fig)
        ax = fig.add_subplot(111)
        plot_chirp_map(ax, a, compact=False, ascii_only=True, latest=False)
        fig.subplots_adjust(left=0.13, right=0.80, bottom=0.14, top=0.96)
        save_eps_for_illustrator(fig, path)


def planned_records(runpath):
    """[(expno, expected s)] of a build-up from settings.txt in the run folder, or None."""
    if not is_run_folder_layout(runpath):
        return None
    out = []
    try:
        with open(os.path.join(os.path.dirname(runpath), "settings.txt")) as fh:
            for line in fh:
                m = re.match(r"#\s*record:\s*(\d+)\s+\d+\s+\w+\s+\S+\s+\d+\s+(\d+)", line)
                if m:
                    out.append((int(m.group(1)), int(m.group(2))))
    except Exception:
        return None
    return out or None


# --------------------------------------------------------------------------
# Analysis of the whole run
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# On/off loops: temperatures and spin rates from the DNP monitor's logs
# --------------------------------------------------------------------------
MONITOR_DIR = "/home/nmrsu/dnp_monitor"      # dnp_monitor.py's folder; run.txt's monitor_dir wins
TEMPS_NAME = "temps.tsv"                     # the values per record and cycle, in the run folder
END_LOOP_NAME = "end_loop.request"           # written by 'End loop'; dnp_core.py ends the loop on it
MON_FINAL_AFTER_S = 600                      # a window this old is final even without later readings
MON_SLACK_S = 60                             # log files are read this far around the run
LS_FILE_RE = re.compile(r"^lakeshore336_(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)_\d{6}Z(_fast)?\.csv(\.gz)?$")
STAT_FIELDS = ("mean", "min", "max", "sd", "n")
ONOFF_TIME_KEY = "time"
ONOFF_DEFAULT_X = "bearing_K"
_MON_CACHE = {}                              # path -> (size, mtime, (times, {column: values}))


def mas_file_re(name):
    return re.compile(r"^" + re.escape(name) + r"_(\d{4})-(\d\d)-(\d\d)_(\d\d)(\d\d)(\d\d)\.csv(\.gz)?$")


def mon_quantities(base):
    """[(key, label, short label)] that the monitor logs in base: bearing and drive
    temperature, and the spin rate of each MAS3 controller (in the order of
    dnp_monitor.conf, then any other folder in mas_logs)."""
    out = [("bearing_K", "bearing temperature (Lake Shore A, K)", "bearing T"),
           ("drive_K", "drive temperature (Lake Shore B, K)", "drive T")]
    names = []
    try:
        import configparser
        cp = configparser.ConfigParser(interpolation=None)
        cp.read(os.path.join(base, "dnp_monitor.conf"))
        names = [s for s in cp.sections() if s.lower() not in ("lakeshore336", "ami1700", "amc527")]
    except Exception:
        pass
    try:
        names += sorted(n for n in os.listdir(os.path.join(base, "mas_logs"))
                        if os.path.isdir(os.path.join(base, "mas_logs", n)) and n not in names)
    except OSError:
        pass
    for n in names:
        out.append(("spin_%s_Hz" % n,) + quantity_labels("spin_%s_Hz" % n))
    return out


def quantity_labels(key):
    """(label, short label) of a quantity key, also for a controller no longer logged."""
    if key == "bearing_K":
        return "bearing temperature (Lake Shore A, K)", "bearing T"
    if key == "drive_K":
        return "drive temperature (Lake Shore B, K)", "drive T"
    if key == ONOFF_TIME_KEY:
        return "time from the start of the run (min)", "time"
    m = re.match(r"spin_(.+)_Hz$", key)
    if m:
        return "spin rate, %s (Hz)" % m.group(1), "spin, %s" % m.group(1)
    return key, key


def _open_log(path):
    import gzip
    if path.endswith(".gz"):
        return gzip.open(path, "rt", newline="", encoding="utf-8", errors="replace")
    return open(path, "r", newline="", encoding="utf-8", errors="replace")


def _log_files(folder, name_re, local_names, t0, t1):
    """[(path, size, mtime)] of the log files in folder that may hold rows in [t0, t1]."""
    import calendar
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return []
    found = {}
    for e in entries:
        m = name_re.match(e.name)
        if not m:
            continue
        try:
            st = e.stat()
        except OSError:
            continue
        y, mo, d, hh, mi, ss = (int(v) for v in m.groups()[:6])
        t_name = (time.mktime((y, mo, d, hh, mi, ss, 0, 0, -1)) if local_names
                  else calendar.timegm((y, mo, d, hh, mi, ss, 0, 0, 0)))
        stem = e.name[:-3] if e.name.endswith(".gz") else e.name
        if stem in found and not e.name.endswith(".gz"):
            continue                          # being compressed: either copy will do
        found[stem] = (t_name, e.path, st.st_size, st.st_mtime)
    # A file's rows run from the time in its name to its last write (gzip keeps that time);
    # an hour of slack for local-time names around a daylight-saving change.
    return [(p, size, mt) for t_name, p, size, mt in sorted(found.values())
            if t_name <= t1 + 3660 and mt >= t0 - 60]


def _iso_epoch(text):
    """Epoch of the monitor's UTC time stamps ('2026-10-28T04:27:35.486+00:00'); None if unreadable."""
    import calendar
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d):(\d\d)(?:\.(\d{1,6}))?(Z|[+-]\d\d:?\d\d)?$", text.strip())
    if not m:
        return None
    y, mo, d, hh, mi, ss, frac, zone = m.groups()
    t = calendar.timegm((int(y), int(mo), int(d), int(hh), int(mi), int(ss), 0, 0, 0))
    t += int((frac or "0").ljust(6, "0")) / 1e6
    if zone and zone != "Z":
        digits = zone[1:].replace(":", "")
        t -= (int(digits[:2]) * 3600 + int(digits[2:]) * 60) * (1 if zone[0] == "+" else -1)
    return t


def _num(text):
    try:
        v = float(text)
    except (TypeError, ValueError):
        return float("nan")
    return v


def _log_spec(kind, idx):
    """(time column index, [(quantity, value column index, status column index)])."""
    if kind == "mas":
        tcol, spec = idx.get("unix_time"), [("spin", "spin_rate_hz", None)]
    elif kind == "ls":
        tcol, spec = idx.get("timestamp_utc"), [("bearing_K", "temp_A_K", "status_A"),
                                                 ("drive_K", "temp_B_K", "status_B")]
    else:
        tcol, spec = idx.get("timestamp_utc"), [("bearing_K", "bearing_temperature_K", "bearing_status"),
                                                 ("drive_K", "drive_temperature_K", "drive_status")]
    return tcol, [(q, idx.get(c), idx.get(s) if s else None) for q, c, s in spec]


def _parse_rows(lines, kind, header):
    """(times, {quantity: values}) as lists, from CSV lines of a monitor log."""
    idx = dict((n, i) for i, n in enumerate(header))
    tcol, spec = _log_spec(kind, idx)
    ts, cols = [], dict((q, []) for q, _, _ in spec)
    if tcol is None:
        return ts, cols
    width = len(header)
    for row in csv.reader(line.replace("\0", "") if "\0" in line else line for line in lines):
        if len(row) != width:
            continue                          # a damaged line
        t = _num(row[tcol]) if kind == "mas" else _iso_epoch(row[tcol])
        if t is None or t != t:
            continue
        ts.append(t)
        for q, ci, si in spec:
            v = _num(row[ci]) if ci is not None else float("nan")
            if si is not None and row[si].strip() not in ("", "0"):
                v = float("nan")              # Lake Shore reading status not OK
            cols[q].append(v)
    return ts, cols


def _read_log(path, size, mtime, kind):
    """(times, {quantity: values}) of one log file, as numpy arrays. Cached: an unchanged file
    is not read again, and of a plain file that has grown only the new lines are read."""
    hit = _MON_CACHE.get(path)
    if hit and hit["size"] == size and hit["mtime"] == mtime:
        return hit["out"]
    try:
        if hit and not path.endswith(".gz") and size > hit["size"]:
            with open(path, "rb") as fh:
                fh.seek(hit["offset"])
                chunk = fh.read(size - hit["offset"])
            cut = chunk.rfind(b"\n") + 1     # complete lines only; the rest next time
            ts, cols = _parse_rows(chunk[:cut].decode("utf-8", "replace").splitlines(), kind, hit["header"])
            t_old, c_old = hit["out"]
            out = (np.concatenate([t_old, np.array(ts, dtype=float)]),
                   dict((q, np.concatenate([c_old[q], np.array(cols[q], dtype=float)])) for q in c_old))
            hit.update(size=size, mtime=mtime, out=out, offset=hit["offset"] + cut)
            return out
        if path.endswith(".gz"):
            with _open_log(path) as fh:
                text = fh.read()
            offset = None
        else:
            with open(path, "rb") as fh:
                raw = fh.read()
            cut = raw.rfind(b"\n") + 1
            text, offset = raw[:cut].decode("utf-8", "replace"), cut
        lines = text.splitlines()
        header = next(csv.reader(lines[:1]), []) if lines else []
        ts, cols = _parse_rows(lines[1:], kind, header)
        if not cols:
            raise ValueError("unexpected header")
    except (OSError, ValueError, csv.Error, EOFError) as ex:
        print("[%s] could not read %s: %s" % (time.strftime("%H:%M:%S"), path, ex))
        sys.stdout.flush()
        return np.array([]), {}
    out = (np.array(ts, dtype=float), dict((q, np.array(v, dtype=float)) for q, v in cols.items()))
    _MON_CACHE[path] = {"size": size, "mtime": mtime, "out": out, "offset": offset, "header": header}
    if len(_MON_CACHE) > 60:
        for k in list(_MON_CACHE)[:20]:
            _MON_CACHE.pop(k, None)
    return out


def monitor_series(base, t0, t1):
    """{quantity: (times, values)} logged by the monitor in base between t0 and t1 (epoch s):
    bearing_K and drive_K from the Lake Shore files (full and _fast, merged), and
    spin_<controller>_Hz from mas_logs. Missing readings are left out. {} if nothing."""
    out = {}
    ls_dir = os.path.join(base, "lakeshore336_logs")
    parts = {"bearing_K": [], "drive_K": []}
    for path, size, mt in _log_files(ls_dir, LS_FILE_RE, False, t0, t1):
        kind = "ls_fast" if "_fast.csv" in os.path.basename(path) else "ls"
        t, cols = _read_log(path, size, mt, kind)
        for q in parts:
            if q in cols and len(t):
                parts[q].append((t, cols[q]))
    for q, lst in parts.items():
        if lst:
            t = np.concatenate([x[0] for x in lst])
            v = np.concatenate([x[1] for x in lst])
            keep = np.isfinite(v) & (t >= t0) & (t <= t1)
            t, v = t[keep], v[keep]
            if len(t):
                t, i = np.unique(t, return_index=True)   # full and fast rows share time stamps
                out[q] = (t, v[i])
    mas_dir = os.path.join(base, "mas_logs")
    try:
        names = sorted(n for n in os.listdir(mas_dir) if os.path.isdir(os.path.join(mas_dir, n)))
    except OSError:
        names = []
    for n in names:
        lst = []
        for path, size, mt in _log_files(os.path.join(mas_dir, n), mas_file_re(n), True, t0, t1):
            t, cols = _read_log(path, size, mt, "mas")
            if len(t):
                lst.append((t, cols["spin"]))
        if lst:
            t = np.concatenate([x[0] for x in lst])
            v = np.concatenate([x[1] for x in lst])
            keep = np.isfinite(v) & (t >= t0) & (t <= t1)
            if keep.any():
                t, i = np.unique(t[keep], return_index=True)
                out["spin_%s_Hz" % n] = (t, v[keep][i])
    return out


def window_stats(series, a, b):
    """{quantity: {mean, min, max, sd, n}} of the readings in [a, b]; quantities without any
    reading there are left out."""
    out = {}
    for q, (t, v) in series.items():
        sel = v[(t >= a) & (t <= b)]
        if len(sel):
            out[q] = {"mean": float(np.mean(sel)), "min": float(np.min(sel)), "max": float(np.max(sel)),
                      "sd": float(np.std(sel, ddof=1)) if len(sel) > 1 else 0.0, "n": int(len(sel))}
    return out


def local_epoch(text):
    """Epoch of a local 'YYYY-mm-dd HH:MM:SS' (run.txt, log.txt); None if unreadable."""
    try:
        return time.mktime(time.strptime(text.strip(), "%Y-%m-%d %H:%M:%S"))
    except (ValueError, OverflowError, AttributeError):
        return None


def zg_times_from_log(runpath):
    """{expno: epoch} of the 'expno N: zg' lines of log.txt in the run folder (runs from before
    the zg time was written to run.txt)."""
    out = {}
    try:
        with open(os.path.join(os.path.dirname(runpath), "log.txt")) as fh:
            for line in fh:
                m = re.match(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] expno (\d+): zg\b", line)
                if m:
                    out[int(m.group(2))] = local_epoch(m.group(1))
    except OSError:
        pass
    return out


def fmt_local(t):
    return "-" if t is None else time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def read_temps(path):
    """{(what, id): {"start", "end", "start_from", "stats": {quantity: stats}}} from temps.tsv."""
    out = {}
    try:
        with open(path) as fh:
            header = None
            for line in fh:
                line = line.rstrip("\n")
                if not line or line.startswith("#"):
                    continue
                f = line.split("\t")
                if header is None:
                    header = f
                    continue
                d = dict(zip(header, f))
                stats = {}
                for col, val in d.items():
                    m = re.match(r"(.+)_(mean|min|max|sd|n)$", col)
                    if m and val not in ("", "-"):
                        stats.setdefault(m.group(1), {})[m.group(2)] = int(val) if m.group(2) == "n" else float(val)
                stats = dict((q, s) for q, s in stats.items() if all(k in s for k in STAT_FIELDS))
                out[(d.get("what"), d.get("id"))] = {"start": local_epoch(d.get("start", "")),
                                                     "end": local_epoch(d.get("end", "")),
                                                     "start_from": d.get("start_from", ""), "stats": stats}
    except (OSError, ValueError):
        pass
    return out


def write_temps(path, entries, run_id, base):
    """Writes temps.tsv: one row per record and per cycle (final values only)."""
    qs = []
    for e in entries.values():
        for q in e["stats"]:
            if q not in qs:
                qs.append(q)
    order = {"bearing_K": 0, "drive_K": 1}
    qs.sort(key=lambda q: (order.get(q, 2), q))
    cols = ["what", "id", "start", "end", "start_from"] + ["%s_%s" % (q, f) for q in qs for f in STAT_FIELDS]
    lines = ["# bearing and drive temperatures (K, Lake Shore 336 inputs A and B: the gas sensors, not the sample)",
             "# and spin rates (Hz, per MAS3 controller) over each record and each cycle of the on/off run %s," % run_id,
             "# from the DNP monitor's logs in %s; written by dnp_viewer.py, which reads it back and adds" % base,
             "# only what is missing (a copy of the dataset keeps the values without the logs).",
             "# record: from zg (start) to the end of its acquisition (end); cycle: from the start of its first",
             "# record to the end of its last. sd: standard deviation of the readings; n: number of readings.",
             "\t".join(cols)]

    def key(k):
        return (0 if k[0] == "record" else 1, int(k[1]) if str(k[1]).isdigit() else 0)
    for k in sorted(entries, key=key):
        e = entries[k]
        row = [k[0], str(k[1]), fmt_local(e["start"]), fmt_local(e["end"]), e.get("start_from", "")]
        for q in qs:
            s = e["stats"].get(q)
            row += ["-"] * 5 if s is None else ["%.6g" % s["mean"], "%.6g" % s["min"], "%.6g" % s["max"],
                                                 "%.4g" % s["sd"], "%d" % s["n"]]
        lines.append("\t".join(row))
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(tmp, path)


class MonitorValues:
    """The monitor's values over each record and cycle of an on/off run: read back from
    temps.tsv, the rest from the logs; final values are written to temps.tsv."""

    def __init__(self, runpath, base_override=None):
        self.runpath = runpath
        self.override = base_override
        self.path = os.path.join(os.path.dirname(runpath), TEMPS_NAME) if is_run_folder_layout(runpath) else \
            (runpath[:-4] if runpath.endswith(".txt") else runpath) + "_temps.tsv"
        self.saved = read_temps(self.path)    # final entries
        self.zg_log = None
        self.trace_span = None

    def base(self, meta):
        return self.override or meta.get("monitor_dir") or MONITOR_DIR

    def windows(self, results):
        """Fills r["t0"], r["t1"], r["t_from"] of each record; returns {cycle: (start, end, [records])}."""
        cyc = OrderedDict()
        for r in results:
            t1 = local_epoch(r.get("finished") or "")
            t0, src = (local_epoch(r["zg"]), "zg") if r.get("zg") else (None, "")
            if t0 is None:
                if self.zg_log is None:
                    self.zg_log = zg_times_from_log(self.runpath)
                t0, src = self.zg_log.get(r["expno"]), "log.txt"
            if t0 is None or t1 is None or t1 < t0:
                t0, t1, src = None, None, ""
            r["t0"], r["t1"], r["t_from"] = t0, t1, src
            if t0 is not None:
                c = cyc.setdefault(r["set"], [t0, t1, []])
                c[0], c[1] = min(c[0], t0), max(c[1], t1)
                c[2].append(r)
        return cyc

    def update(self, meta, results, ended):
        """Stats for every record (r["mon"]) and cycle; returns (cycles, notes, series) with
        cycles {set: {"start", "end", "stats", "final"}}, notes [text] and the logged series
        over the run (for the time plot; {} without logs)."""
        base = self.base(meta)
        cyc = self.windows(results)
        notes = []
        wins = [(("record", str(r["expno"])), r["t0"], r["t1"], r.get("t_from")) for r in results if r["t0"]]
        wins += [(("cycle", str(s)), c[0], c[1], "") for s, c in cyc.items()]
        missing = [w for w in wins if not self._final_ok(w)]
        series, have_logs = {}, os.path.isdir(base)
        span = (min(w[1] for w in wins) - MON_SLACK_S, max(w[2] for w in wins) + MON_SLACK_S) if wins else None
        if have_logs and span is not None:
            series = monitor_series(base, span[0], span[1] if ended is not None else time.time() + MON_SLACK_S)
        elif missing:
            notes.append("no DNP monitor logs at %s: temperatures and spin rates only from %s"
                         % (base, TEMPS_NAME) if self.saved else
                         "no DNP monitor logs at %s: no temperatures or spin rates (set the folder with "
                         "--monitor-dir)" % base)
        last = dict((q, float(t[-1])) for q, (t, v) in series.items() if len(t))
        changed = False
        now = time.time()
        live = {}
        for key, a, b, src in wins:
            if self._final_ok((key, a, b, src)):
                live[key] = self.saved[key]
                continue
            stats = window_stats(series, a, b) if series else {}
            # final once every logged quantity has a reading after the window, or the window is old
            final = bool(series) and (now - b > MON_FINAL_AFTER_S or
                                      (last and all(t_last > b for t_last in last.values())))
            e = {"start": a, "end": b, "start_from": src, "stats": stats}
            live[key] = e
            if final:
                self.saved[key] = e
                changed = True
        if changed and is_run_folder_layout(self.runpath):
            try:
                write_temps(self.path, self.saved, run_label(self.runpath), base)
            except OSError as ex:
                notes.append("could not write %s (%s)" % (self.path, ex))
        for r in results:
            r["mon"] = live.get(("record", str(r["expno"])), {}).get("stats", {}) if r["t0"] else {}
        cycles = OrderedDict()
        for s, c in cyc.items():
            e = live.get(("cycle", str(s)))
            cycles[s] = {"start": c[0], "end": c[1], "stats": e["stats"] if e else {},
                         "final": ("cycle", str(s)) in self.saved, "records": c[2]}
        return cycles, notes, series

    def _final_ok(self, w):
        """True if temps.tsv has this window, with the same start and end (to the second)."""
        e = self.saved.get(w[0])
        return (e is not None and e["start"] is not None and e["end"] is not None
                and abs(e["start"] - w[1]) < 1.5 and abs(e["end"] - w[2]) < 1.5)


def onoff_points(a):
    """The ON records of an on/off run with an enhancement and an x value, in cycle order."""
    return sorted([r for r in a["results"] if r["kind"] == "ON" and r.get("y") is not None
                   and r.get("px") is not None], key=lambda r: r["set"])


def onoff_xlabel(a, compact=False):
    label, short = quantity_labels(a["onoff_x"])
    if a["onoff_x"] == ONOFF_TIME_KEY:
        return label
    return ("%s, mean over the cycle (bars: min to max)" % label) if not compact else "%s, cycle mean" % label


def onoff_ylabel(a):
    fidm = a["fid_mode"]
    if a["use_enh"]:
        return "FID(t0) on/off - 1" if fidm else "I_on / I_off - 1"
    return "FID(t0) / (NS*RG)" if fidm else "ON intensity per scan"


def onoff_colors(n):
    try:
        cmap = matplotlib.colormaps["viridis"]      # matplotlib 3.5 and newer
    except AttributeError:
        import matplotlib.cm as cm                   # 3.3 (the spectrometer PC)
        cmap = cm.get_cmap("viridis")
    return [cmap(0.05 + 0.85 * (i / float(max(1, n - 1)))) for i in range(n)]


def plot_onoff(ax, a, ms=6, latest=True):
    """Enhancement (ON over the OFF of its cycle, - 1) against the chosen x, one point per
    cycle, coloured from the first cycle (dark) to the last (yellow) and joined in time order;
    horizontal bars from the minimum to the maximum over the cycle; with 'noise floor' also
    vertical bars. Returns the points."""
    pts = onoff_points(a)
    if not pts:
        return pts
    xs, ys = [r["px"] for r in pts], [r["y"] for r in pts]
    ax.plot(xs, ys, "-", color="0.75", lw=0.8, zorder=1)
    cols = onoff_colors(len(pts))
    xerr = None
    if all(r.get("xlo") is not None for r in pts):
        xerr = [[r["xlo"] for r in pts], [r["xhi"] for r in pts]]
    yerr = [r["ey"] if r.get("ey") is not None else 0.0 for r in pts] if a["error_bars"] == "noise" else None
    if xerr is not None or yerr is not None:
        ax.errorbar(xs, ys, xerr=xerr, yerr=yerr, fmt="none", ecolor="0.45", elinewidth=0.9, capsize=2.5,
                    zorder=2)
    ax.scatter(xs, ys, c=cols, s=ms * ms, zorder=3, edgecolors="0.2", linewidths=0.4)
    if latest:
        r = pts[-1]
        ax.plot([r["px"]], [r["y"]], "o", ms=ms + 5, mfc="none", mec="#c0392b", mew=1.8, zorder=4)
    return pts


def plot_onoff_time(ax, a, compact=False):
    """Bottom panel: the enhancement per cycle against the time (left axis) and the logged
    temperatures, or the chosen spin rate, against the time (right axis); the cycles shaded."""
    import matplotlib.dates as mdates
    from datetime import datetime
    ax.clear()
    twin = getattr(ax, "_onoff_twin", None)
    if twin is None:
        twin = ax.twinx()
        ax._onoff_twin = twin
    twin.clear()
    cycles, series = a["cycles"], a.get("series") or {}

    def dn(t):
        return mdates.date2num(datetime.fromtimestamp(t))
    for s, c in cycles.items():
        ax.axvspan(dn(c["start"]), dn(c["end"]), color="0.9", lw=0, zorder=0)
    pts = onoff_points(a) if a["onoff_x"] != ONOFF_TIME_KEY else \
        [r for r in a["results"] if r["kind"] == "ON" and r.get("y") is not None and r["set"] in cycles]
    if pts:
        cols = onoff_colors(len(pts))
        tx = [dn(0.5 * (cycles[r["set"]]["start"] + cycles[r["set"]]["end"])) for r in pts]
        ax.plot(tx, [r["y"] for r in pts], "-", color="0.75", lw=0.8, zorder=1)
        ax.scatter(tx, [r["y"] for r in pts], c=cols, s=25, zorder=3, edgecolors="0.2", linewidths=0.4)
    ax.set_ylabel("on/off - 1" if a["use_enh"] else "ON int.", fontsize=8)
    xk = a["onoff_x"]
    keys = [xk] if xk.startswith("spin_") else ["bearing_K", "drive_K"]
    colors = {"bearing_K": "#0072B2", "drive_K": "#D55E00"}
    drawn = False
    for q in keys:
        col = colors.get(q, "#5b2a86")
        if q in series:
            t, v = series[q]
            if len(t) > 4000:
                k = int(math.ceil(len(t) / 4000.0))
                t, v = t[::k], v[::k]
            twin.plot([dn(x) for x in t], v, "-", color=col, lw=0.9, alpha=0.85, label=quantity_labels(q)[1])
            drawn = True
        else:                                    # no logs (a copy): the cycle values from temps.tsv
            cs = [(c, c["stats"][q]) for c in cycles.values() if q in c["stats"]]
            if cs:
                twin.errorbar([dn(0.5 * (c["start"] + c["end"])) for c, st in cs], [st["mean"] for c, st in cs],
                              yerr=[[st["mean"] - st["min"] for c, st in cs], [st["max"] - st["mean"] for c, st in cs]],
                              fmt="s", ms=3, color=col, capsize=2, lw=0.8, label=quantity_labels(q)[1])
                drawn = True
    if drawn:
        twin.yaxis.set_label_position("right")
        twin.set_ylabel("K" if not xk.startswith("spin_") else "Hz", fontsize=8)
        twin.legend(fontsize=7, loc="best", framealpha=0.7)
        twin.yaxis.set_major_locator(MaxNLocator(3))
    else:
        twin.set_yticks([])
    loc = mdates.AutoDateLocator(minticks=3, maxticks=7)
    ax.xaxis.set_major_locator(loc)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax.yaxis.set_major_locator(MaxNLocator(3))
    ax.tick_params(labelsize=8)
    twin.tick_params(labelsize=8)
    ax.grid(True, color="0.92")
    ax.set_xlabel("local time (grey: the cycles)", fontsize=8)
    return twin


def onoff_info_rows(a):
    """Rows (key, text, warn) of an on/off run for the window and the lines above the plot."""
    meta, cycles = a["meta"], a["cycles"]
    rows = []
    try:
        period = float(meta.get("period_min", "nan"))
    except ValueError:
        period = float("nan")
    order = {"on_then_off": "ON then OFF", "off_then_on": "OFF then ON",
             "alternate": "ON-OFF and OFF-ON alternately"}.get(meta.get("order", ""), meta.get("order", "?"))
    n_done = len([s for s in cycles if any(r["kind"] == "ON" for r in cycles[s]["records"])
                  and any(r["kind"] == "OFF" for r in cycles[s]["records"])])
    loop = "a cycle every %g min, %s, %d cycle(s) done of %s" % (
        period, order, n_done, ("at most %s (until End loop)" % meta.get("n_cycles", "?"))
        if meta.get("open_ended") == "yes" else meta.get("n_cycles", "?"))
    if meta.get("loop_end"):
        loop += "; " + meta["loop_end"]
    rows.append(("Loop", loop, False))
    label, short = quantity_labels(a["onoff_x"])
    if a["onoff_x"] == ONOFF_TIME_KEY:
        rows.append(("x", "time of the middle of each cycle, from the start of the first", False))
    else:
        rows.append(("x", "%s: mean over each cycle (start of its first record to end of its last), "
                     "bars min to max; from %s%s" % (label, a["monitor_dir"],
                                                    " and %s" % TEMPS_NAME if a.get("temps_saved") else ""), False))
    for n in a.get("mon_notes", []):
        rows.append(("Monitor", n, True))
    pts = onoff_points(a)
    if pts:
        r = pts[-1]
        c = cycles.get(r["set"], {})
        bits = ["cycle %d: %s %.4g" % (r["set"], "on/off - 1 =" if a["use_enh"] else "ON", r["y"])]
        for q in ("bearing_K", "drive_K"):
            st = c.get("stats", {}).get(q)
            if st:
                bits.append("%s %.2f K (%.2f to %.2f)" % (quantity_labels(q)[1], st["mean"], st["min"], st["max"]))
        for q, st in sorted(c.get("stats", {}).items()):
            if q.startswith("spin_"):
                bits.append("%s %.0f Hz" % (quantity_labels(q)[1], st["mean"]))
        rows.append(("Latest", " · ".join(bits), False))
    return rows


def draw_onoff(p, a, runpath):
    """The enhancement against the chosen x (ax1) and the time panel below it (ax4); for
    plot.png also the latest spectrum (ax2) and the lines above the plot."""
    p.layout_onoff()
    ax1, ax2, ax4 = p.ax1, p.ax2, p.ax4
    fig = p.fig
    ax1.clear()
    p.ax1b.clear()
    p.ax1b.set_visible(False)
    if ax2 is not None:
        ax2.clear()
    pts = plot_onoff(ax1, a)
    if not pts:
        ax1.text(0.5, 0.5, "waiting for the first cycle with ON, OFF and monitor readings"
                 if a["onoff_x"] != ONOFF_TIME_KEY else "waiting for the first cycle",
                 transform=ax1.transAxes, ha="center", va="center", color="0.4")
    if a["use_enh"]:
        ax1.axhline(0.0, color="0.6", lw=0.8)
    ax1.set_ylabel(onoff_ylabel(a))
    ax1.set_xlabel(onoff_xlabel(a, p.compact), fontsize=9)
    ax1.ticklabel_format(axis="x", useOffset=False)
    ax1.grid(True, color="0.9")
    plot_onoff_time(ax4, a, p.compact)
    if p.compact:
        p.fit_layout()
        return
    lines = ["%s: %s" % (k, t) for k, t, w in onoff_info_rows(a) if k != "Latest"]
    lines.append("y: I_on/I_off - 1 per %s, ON and OFF of the same cycle; colour: cycle 1 (dark) to the "
                 "latest (yellow)" % ("NS*RG" if a["fid_mode"] else "scan"))
    if a["error_bars"] != "none":
        lines.append(error_text(a, ascii_only=True))
    lines.extend(phase_status(a))
    bad = [r for r in a["results"] if r["value"] is None]
    for r in bad[-3:]:
        lines.append("expno %d: %s" % (r["expno"], r["note"]))
    ax1.set_title("\n".join(lines), loc="left", fontsize=8, color="0.25", family="monospace")
    draw_latest(ax2, a)
    meta = a["meta"]
    status = "running" if a["ended"] is None else a["ended"]
    what = mode_label(a["mode"], a) if a["fid_mode"] else "%s, %s" % (window_text(a), a["mode"])
    fig.suptitle("%s  |  %s  |  %s\n%s  |  on/off loop, %s  |  %d cycles  |  %s"
                 % (meta.get("sample", ""), meta.get("conditions", ""),
                    os.path.basename(meta.get("dataset_dir", "")) or os.path.dirname(runpath),
                    run_label(runpath), what, len(a["cycles"]), status), fontsize=9)
    relayout(fig, 0.05 if p.with_text else 0.0, 0.92)


def write_onoff_tsv(path, a):
    """values.tsv of an on/off run: one row per cycle."""
    qs = []
    for c in a["cycles"].values():
        for q in c["stats"]:
            if q not in qs:
                qs.append(q)
    order = {"bearing_K": 0, "drive_K": 1}
    qs.sort(key=lambda q: (order.get(q, 2), q))
    noise = a["error_bars"] == "noise"
    on = dict((r["set"], r) for r in a["results"] if r["kind"] == "ON")
    off = dict((r["set"], r) for r in a["results"] if r["kind"] == "OFF")
    with open(path, "w") as fh:
        fh.write("# on/off loop %s; %s, mode %s; y = %s (ON and OFF of the same cycle)\n"
                 % (a["meta"].get("run_id", ""), window_text(a), a["mode"],
                    "I_on/I_off - 1" if a["use_enh"] else "ON intensity per scan"))
        fh.write("# per quantity: mean, min, max, standard deviation and number of the monitor's readings over\n"
                 "# the cycle (start of its first record to end of its last); temperatures in K (Lake Shore\n"
                 "# A = bearing, B = drive: gas sensors), spin rates in Hz\n")
        cols = ["cycle", "on_expno", "off_expno", "start", "end", "I_on_per_scan", "I_off_per_scan", "y"]
        if noise:
            cols.append("sigma_y")
        cols += ["%s_%s" % (q, f) for q in qs for f in STAT_FIELDS]
        fh.write("\t".join(cols) + "\n")
        for s, c in a["cycles"].items():
            r_on, r_off = on.get(s), off.get(s)

            def g(r, k, fmt="%.6g"):
                return "-" if r is None or r.get(k) is None else fmt % r[k]
            row = [str(s), g(r_on, "expno", "%d"), g(r_off, "expno", "%d"), fmt_local(c["start"]), fmt_local(c["end"]),
                   g(r_on, "value"), g(r_off, "value"), g(r_on, "y")]
            if noise:
                row.append(g(r_on, "ey"))
            for q in qs:
                st = c["stats"].get(q)
                row += ["-"] * 5 if st is None else ["%.6g" % st["mean"], "%.6g" % st["min"], "%.6g" % st["max"],
                                                     "%.4g" % st["sd"], "%d" % st["n"]]
            fh.write("\t".join(row) + "\n")


def write_onoff_eps(path, a, aspect=None):
    """The enhancement against the chosen x as EPS for Adobe Illustrator (no time panel)."""
    from matplotlib.backends.backend_ps import FigureCanvasPS
    if not onoff_points(a):
        raise ValueError("no cycle with an enhancement and an x value yet")
    h = min(5.0, max(2.0, EPS_WIDTH * (aspect or 0.6)))
    fig = Figure(figsize=(EPS_WIDTH, h))
    FigureCanvasPS(fig)
    ax = fig.add_subplot(111)
    plot_onoff(ax, a, ms=5, latest=False)
    if a["use_enh"]:
        ax.axhline(0.0, color="0.6", lw=0.8)
    ax.set_ylabel(onoff_ylabel(a))
    ax.set_xlabel(onoff_xlabel(a))
    ax.ticklabel_format(axis="x", useOffset=False)
    fig.tight_layout()
    save_eps_for_illustrator(fig, path)


class Analyzer:
    """Reads the run, the spectra and the phase file; keeps the caches."""
    RAW_CACHE = 6

    def __init__(self, runpath, args):
        self.runpath = runpath
        self.args = args
        self.phase_path = phase_file_path(runpath)
        self.phase = default_phase()
        self.phase_mtime = None
        self.values = {}
        self.raw = OrderedDict()
        self.fids = {}               # expdir -> (fid_file_key, read_fid result)
        self.fid_warned = set()
        self.csv_cache, self.csv_tag = {}, None
        self.sigmas = {}             # noise-floor sigmas per record and settings
        self.fid_sigmas = {}         # expdir -> (fid_file_key, noise of one fid point)
        self.monitor = MonitorValues(runpath, getattr(args, "monitor_dir", None))   # on/off loops
        # --ppm/--width/--mode take precedence over a window in the settings file
        # until a window is applied from the spectrum pane
        self.cli_window = (args.ppm is not None or args.width is not None
                           or args.mode is not None)

    def load_phase(self):
        """Reads the phase file if it has changed. Returns True if the settings changed."""
        try:
            m = os.path.getmtime(self.phase_path)
        except OSError:
            m = None
        if m == self.phase_mtime:
            return False
        if m is None:
            new = default_phase()
        else:
            try:
                new = read_phase_file(self.phase_path)
            except Exception as ex:      # e.g. read while being written: retry next time
                print("[%s] could not read %s: %s" % (time.strftime("%H:%M:%S"), self.phase_path, ex))
                sys.stdout.flush()
                return False
        self.phase_mtime = m
        if phase_key(new) != phase_key(self.phase):
            proc_changed = proc_key(new) != proc_key(self.phase)
            self.phase = new
            if proc_changed:
                self.values.clear()
                return "proc"
            return "display"
        return False

    def set_display(self, **flags):
        """Sets display-only settings (show_integral, show_fid_phase; for build-ups fit_model,
        log_d1, normalize) and saves them. Returns an error text or ''."""
        bools = ("show_integral", "show_fid_phase", "log_d1", "normalize", "fit_sigma", "sqrt_power", "log_width")
        self.phase = dict(self.phase, **dict((k, bool(v) if k in bools else v) for k, v in flags.items()))
        try:
            write_phase_file(self.phase_path, self.phase, self.runpath)
            self.phase_mtime = os.path.getmtime(self.phase_path)
            return ""
        except Exception as ex:
            return "could not write %s (%s); the setting applies to this window only" % (
                self.phase_path, ex)

    def set_phase(self, ph):
        """Applies ph to all records and writes the phase file. Returns an error text or ''."""
        self.phase = dict(ph)
        self.values.clear()
        if ph["win_set"]:
            self.cli_window = False
        try:
            write_phase_file(self.phase_path, ph, self.runpath)
            self.phase_mtime = os.path.getmtime(self.phase_path)
            return ""
        except Exception as ex:
            return "could not write %s (%s); the settings apply to this window only" % (
                self.phase_path, ex)

    def spectrum(self, ds_dir, expno, files):
        key = (ds_dir, expno, files)
        if key in self.raw:
            self.raw.move_to_end(key)
            return self.raw[key]
        spec = read_spectrum(os.path.join(ds_dir, str(expno)))
        self.raw[key] = spec
        while len(self.raw) > self.RAW_CACHE:
            self.raw.popitem(last=False)
        return spec

    def fid(self, ds_dir, expno):
        """read_fid of the expno, read again only when the fid or acqus changes."""
        expdir = os.path.join(ds_dir, str(expno))
        key = fid_file_key(expdir)
        hit = self.fids.get(expdir)
        if hit is not None and hit[0] == key:
            return hit[1]
        fid = read_fid(expdir)
        self.fids[expdir] = (key, fid)
        return fid

    def _fid_info(self, ds_dir, expno, n):
        info = {"mean": None, "fit": None, "line": None, "phase": None, "phase_rel": None,
                "grpdly": None, "g": None, "ns": None, "rg": None, "date": None, "note": "",
                "read": False}
        try:
            fid = self.fid(ds_dir, expno)
        except Exception as ex:
            info["note"] = "fid: %s" % ex
            return info
        info.update(grpdly=fid["grpdly"], g=fid["g"], ns=fid["ns"], rg=fid["rg"],
                    date=fid["date"], read=True)
        try:
            info.update(fid_t0(fid, n))
        except Exception as ex:
            info["note"] = str(ex)
            if fid["g"] is None and (ds_dir, expno) not in self.fid_warned:
                self.fid_warned.add((ds_dir, expno))
                print("[%s] WARNING expno %d: %s" % (time.strftime("%H:%M:%S"), expno, ex))
                sys.stdout.flush()
        return info

    def _add_fid(self, res, ds_dir, ph, fid_mode):
        """Adds res['fid']; in FID(t0) mode the value is FID(t0) instead of the spectrum's."""
        info = self._fid_info(ds_dir, res["expno"], int(ph["fid_n"]))
        res["fid"] = info
        if res["ns"] is None:
            res["ns"] = info["ns"]
        if fid_mode:
            v = info["fit"] if ph["fid_fit"] else info["mean"]
            note = info["note"]
            if v is None and not note:
                note = "the linear fit needs N >= 2"
            spec_note = ("spectrum: " + res["note"]) if res["note"] else ""
            res["value"], res["at"] = v, None
            res["note"] = "; ".join([x for x in (note, spec_note) if x])

    def _value(self, ds_dir, expno, files, ph, center, width, mode):
        out = {"value": None, "at": None, "ns": None, "note": "", "readable": False,
               "phase_skipped": False, "integral": None}
        try:
            spec = self.spectrum(ds_dir, expno, files)
        except Exception as ex:
            out["note"] = str(ex)
            return out
        out["readable"] = True
        out["ns"] = spec["ns"]
        try:
            y, notes, ok = corrected(spec, ph, center, width)
            if mode == FID_MODE:         # the value comes from the fid; the spectrum gives the integral
                val, at = None, None
            else:
                val, at = measure(spec["ppm"], y, center, width, mode)
            out.update(value=None if val is None else val / spec["ns"], at=at, note="; ".join(notes),
                       phase_skipped=not ok,
                       integral=integrate(spec["ppm"], y, center, width) / spec["ns"])
        except Exception as ex:          # one bad record must not stop the viewer
            out["note"] = str(ex)
        return out

    def _noise(self, ds_dir, r, ph, center, width, mode, region):
        """{"err": sigma of the value, "err_int": of the integral, "noise": of one point (all
        per scan, FID(t0) per NS*RG), "note"} from the noise floor of the record."""
        key = (r["expno"], r["files"], proc_key(ph), center, width, mode, region,
               int(ph["fid_n"]), bool(ph["fid_fit"]))
        hit = self.sigmas.get(key)
        if hit is not None:
            return hit
        out = {"err": None, "err_int": None, "noise": None, "note": ""}
        try:
            spec = self.spectrum(ds_dir, r["expno"], r["files"])
            y, _, _ = corrected(spec, ph, center, width)
            ns = float(spec["ns"])
            ev, ei, sd = measure_noise(spec["ppm"], y, center, width,
                                       "sum" if mode == FID_MODE else mode, region)
            out.update(err=None if mode == FID_MODE else ev / ns, err_int=ei / ns, noise=sd / ns)
        except Exception as ex:
            out["note"] = "noise: %s" % ex
        if mode == FID_MODE:
            try:
                expdir = os.path.join(ds_dir, str(r["expno"]))
                fkey = fid_file_key(expdir)
                hit = self.fid_sigmas.get(expdir)
                if hit is None or hit[0] != fkey:
                    hit = (fkey, fid_noise_sigma(read_fid_tail(expdir)))
                    self.fid_sigmas[expdir] = hit
                fid = self.fid(ds_dir, r["expno"])
                if fid["g"] is not None:
                    out["err"] = fid_t0_sigma(fid, ph["fid_n"], ph["fid_fit"], hit[1])
            except Exception as ex:
                out["note"] = "; ".join([x for x in (out["note"], "fid noise: %s" % ex) if x])
        if len(self.sigmas) > 20000:
            self.sigmas.clear()
        self.sigmas[key] = out
        return out

    def run(self, force_fid=False):
        """force_fid: also read the fids when neither the mode nor the phase panel needs them
        (CSV export)."""
        meta, rows, ended = read_run(self.runpath)
        apply_run_edits(meta, self.runpath)
        ds_dir = dataset_dir(self.runpath, meta)
        args = self.args
        ph = self.phase
        center = parse_center(meta.get("peak_ppm", "0"))
        width = float(meta.get("window_ppm", "20"))
        mode = meta.get("mode", "extreme")
        if self.cli_window:
            if args.ppm is not None:
                center = args.ppm
            if args.width is not None:
                width = args.width
            if args.mode is not None:
                mode = args.mode
        elif ph["win_set"]:
            center, width, mode = ph["center"], ph["width"], ph["mode"]
        skey = proc_key(ph)
        buildup = meta.get("type") == "buildup"
        decay = meta.get("type") == "decay"
        powdep = meta.get("type") == "powdep"
        onoff = meta.get("type") == "onoff"
        errm = ph.get("error_bars", "none")
        if onoff and errm == "repeats":           # no repeats in an on/off loop
            errm = "none"
        region = None
        if ph.get("noise_from") is not None and ph.get("noise_to") is not None \
                and ph["noise_from"] != ph["noise_to"]:
            region = (float(ph["noise_from"]), float(ph["noise_to"]))
        fid_mode = mode == FID_MODE
        need_fid = force_fid or fid_mode or bool(ph.get("show_fid_phase"))

        chirp2d = meta.get("type") == "chirp2d"

        def process(r, ds):
            res = dict(r)
            res.update(value=None, at=None, ns=None, note="", readable=False,
                       phase_skipped=False, files=None, integral=None, fid=None)
            try:
                files = file_key(os.path.join(ds, str(r["expno"])))
            except Exception as ex:
                files = None
                res["note"] = str(ex)
            if files is not None:
                key = (r["expno"], files, skey, center, width, mode, None if ds == ds_dir else ds)
                v = self.values.get(key)
                if v is None:
                    v = self._value(ds, r["expno"], files, ph, center, width, mode)
                    self.values[key] = v
                res.update(v)
                res["files"] = files
            if need_fid:
                self._add_fid(res, ds, ph, fid_mode)
            return res
        results = [process(r, ds_dir) for r in rows]
        # OFF reference from another run (OFF_REF; not for build-ups and decays), processed
        # like the records of this run
        ref, ref_path, ref_ds = None, meta.get("off_ref"), None
        if ref_path and not (buildup or decay):
            ref_ds, ref_expno = off_ref_location(ref_path, ds_dir)
            if ref_expno is None:
                ref = {"expno": None, "kind": "OFF", "label": "reference", "value": None, "integral": None,
                       "err": None, "err_int": None, "files": None, "fid": None,
                       "note": "not an expno folder: %s" % ref_path}
            else:
                ref = process({"expno": ref_expno, "kind": "OFF", "label": "reference", "freq": None, "ns_run": 0,
                               "finished": "", "set": 0, "d1": None, "t": None, "target": None, "volt": None,
                               "width": None, "ctime": None}, ref_ds)
            ref["path"] = os.path.join(ref_ds, str(ref_expno)) if ref_expno is not None else ref_path

        # FID phase relative to the median over the ON records
        fid_ref, latest_fid = None, None
        if need_fid:
            on_ph = [r["fid"]["phase"] for r in results
                     if r["kind"] == "ON" and r["fid"]["phase"] is not None]
            if buildup and not on_ph:            # a build-up of OFF records only
                on_ph = [r["fid"]["phase"] for r in results if r["fid"]["phase"] is not None]
            if on_ph:
                fid_ref = phase_reference(on_ph)
                for r in results + ([ref] if ref is not None and ref["fid"] else []):
                    if r["fid"]["phase"] is not None:
                        r["fid"]["phase_rel"] = float(wrap_pm180(r["fid"]["phase"] - fid_ref))
            have = [r for r in results if r["fid"]["read"]]
            if have:
                r = max(have, key=lambda q: q["expno"])
                try:
                    latest_fid = {"row": r, "fid": self.fid(ds_dir, r["expno"])}
                except Exception:
                    latest_fid = None

        for r in results + ([ref] if ref is not None else []):
            r.update(err=None, err_int=None, noise=None, err_note="")
            if errm == "noise" and r["files"] is not None:
                n = self._noise(ds_dir if r is not ref else ref_ds, r, ph, center, width, mode, region)
                r.update(err=n["err"], err_int=n["err_int"], noise=n["noise"], err_note=n["note"])
                for k, v in (("err", r["value"]), ("err_int", r["integral"])):
                    if r[k] is not None and v is not None and not r[k] > 1e-9 * abs(v):
                        r[k] = None                  # no measurable noise (e.g. simulated data)
                        r["err_note"] = r["err_note"] or "noise: none measurable"

        off_mode = meta.get("off_mode", "none")
        starts = {}
        for r in results:
            if r["kind"] == "OFF" and (r["label"] == "start" or onoff) and r["set"] not in starts:
                starts[r["set"]] = r             # on/off loops: the OFF of the same cycle
        valid = dict((s, o) for s, o in starts.items() if o["value"] not in (None, 0.0))
        use_enh = (off_mode in ("start", "both") or onoff) and len(valid) > 0
        valid_i = dict((s, o) for s, o in starts.items() if o["integral"] not in (None, 0.0))
        ref_used = ref is not None and ref["value"] not in (None, 0.0)
        if ref_used:                             # the reference for every set; start/end OFFs are checks
            set_ids = set(r["set"] for r in results) or set([1])
            valid = dict((s, ref) for s in set_ids)
            valid_i = dict((s, ref) for s in set_ids) if ref["integral"] not in (None, 0.0) else {}
            use_enh = True
        for r in results:
            r["yi"] = None
            if r["kind"] != "ON" or r["integral"] is None:
                continue
            if not use_enh:
                r["yi"] = r["integral"]
            elif r["set"] in valid_i:
                r["yi"] = r["integral"] / valid_i[r["set"]]["integral"] - 1.0
        for r in results:
            r["y"] = None
            if r["kind"] != "ON" or r["value"] is None:
                continue
            if not use_enh:
                r["y"] = r["value"]
            elif r["set"] in valid:
                r["y"] = r["value"] / valid[r["set"]]["value"] - 1.0
            else:
                r["note"] = (r["note"] + "; " if r["note"] else "") + \
                    (("no OFF of cycle %d (yet)" % r["set"]) if onoff else "no usable start OFF in set %d" % r["set"])
        if chirp2d:                              # chirp records relative to the CW record of their set
            cw = OrderedDict()
            for r in results:
                if r["kind"] == "ON" and r.get("label") == "cw" and r["value"] not in (None, 0.0) \
                        and r["set"] not in cw:
                    cw[r["set"]] = r
            for r in results:
                r["ratio"] = r["eratio"] = r["cw_ref"] = None
                if r["kind"] != "ON" or r["value"] is None or not cw:
                    continue
                c = cw.get(r["set"]) or cw[min(cw, key=lambda s: abs(s - r["set"]))]   # else the nearest set's
                r["ratio"], r["cw_ref"] = r["value"] / c["value"], c["expno"]
                if errm == "noise" and r is not c:
                    r["eratio"] = ratio_sigma(r["value"], r.get("err"), c["value"], c.get("err"))

        if buildup:                              # ON and OFF are both series, against D1
            for r in results:
                r["y"] = r["value"] if r["d1"] is not None else None
                r["yi"] = None
        if decay:                                # one series per set, against the time
            for r in results:
                r["y"] = r["value"] if r.get("t") is not None else None
                r["yi"] = None
        # x of the profile plot: the frequency, or for a power dependence the fraction of full
        # power (or its square root) from the calibration (the drive voltage without one)
        cal = power_cal(meta) if powdep else None
        if powdep and ph.get("fit_model") not in POWDEP_MODELS:     # e.g. the default 'mono'
            ph["fit_model"] = self.phase["fit_model"] = "saturation"
        sqrt_p = powdep and cal is not None and bool(ph.get("sqrt_power"))
        for r in results:
            r["pmw"] = r["pfrac"] = None
            if chirp2d or onoff:                 # the map, no profile; on/off: set below
                r["px"] = None
                continue
            if not powdep:
                r["px"] = r["freq"]
                continue
            if cal is None:
                r["px"] = r.get("volt")
                continue
            r["pmw"] = cal_power(cal, r.get("volt"))
            if r["pmw"] is not None:
                r["pfrac"] = r["pmw"] / cal["p_full"]
            r["px"] = None if r["pfrac"] is None else (math.sqrt(r["pfrac"]) if sqrt_p else r["pfrac"])
        # sigma of y and yi from the noise floor (ratio to the start OFF of the set)
        for r in results:
            r["ey"] = r["eyi"] = None
            if errm != "noise":
                continue
            if r["y"] is not None:
                if buildup or decay or not use_enh:
                    r["ey"] = r["err"]
                elif r["set"] in valid:
                    o = valid[r["set"]]
                    r["ey"] = ratio_sigma(r["value"], r["err"], o["value"], o["err"])
            if r.get("yi") is not None:
                if not use_enh:
                    r["eyi"] = r["err_int"]
                elif r["set"] in valid_i:
                    o = valid_i[r["set"]]
                    r["eyi"] = ratio_sigma(r["integral"], r["err_int"], o["integral"], o["err_int"])
        fits = OrderedDict()
        if buildup:
            fits = buildup_fits(buildup_view(results, errm), ph.get("fit_model", "mono"),
                                bool(ph.get("fit_sigma")) and errm != "none")
        flip = ph.get("flip_deg")
        if flip is None:
            try:
                flip = float(meta.get("flip_deg", "5"))
            except ValueError:
                flip = 5.0
        if decay:
            fits = decay_fits(decay_view(results, errm), decay_model(ph.get("fit_model", "mono")),
                              bool(ph.get("fit_sigma")) and errm != "none", ph.get("s_eq"), flip)
        if powdep and cal is not None:
            fits = powdep_fits(powdep_view(results, errm), powdep_model(ph.get("fit_model")),
                               bool(ph.get("fit_sigma")) and errm != "none", not use_enh)

        onoff_a = {}
        if onoff:                                # x: the monitor's mean over each cycle
            cycles, mon_notes, series = self.monitor.update(meta, results, ended)
            xkey = ph.get("onoff_x") or ONOFF_DEFAULT_X
            base = self.monitor.base(meta)
            choices = mon_quantities(base) if os.path.isdir(base) else []
            have = set(q for c in cycles.values() for q in c["stats"])
            for q in sorted(have):
                if q not in [k for k, _, _ in choices]:
                    choices.append((q,) + quantity_labels(q))
            choices.append((ONOFF_TIME_KEY,) + quantity_labels(ONOFF_TIME_KEY))
            t_first = min([c["start"] for c in cycles.values()] or [0.0])
            missing = []
            for r in results:
                r["xlo"] = r["xhi"] = None
                c = cycles.get(r["set"])
                if r["kind"] != "ON" or c is None:
                    continue
                if xkey == ONOFF_TIME_KEY:
                    r["px"] = (0.5 * (c["start"] + c["end"]) - t_first) / 60.0
                    r["xlo"] = r["xhi"] = (c["end"] - c["start"]) / 120.0
                    continue
                st = c["stats"].get(xkey)
                if st is None:
                    missing.append(r["set"])
                    continue
                r["px"], r["xlo"], r["xhi"] = st["mean"], st["mean"] - st["min"], st["max"] - st["mean"]
            if missing and xkey != ONOFF_TIME_KEY:
                mon_notes = list(mon_notes) + ["no %s readings in cycle(s) %s (not plotted; is the monitor "
                                               "logging?)" % (quantity_labels(xkey)[1], ", ".join(
                                                   str(x) for x in missing[-6:]))]
            onoff_a = {"cycles": cycles, "mon_notes": mon_notes, "series": series, "onoff_x": xkey,
                       "x_choices": choices, "monitor_dir": base, "temps_saved": bool(self.monitor.saved),
                       "onoff_sig": tuple((s_, c_["final"], tuple(sorted((q, round(v["mean"], 4))
                                                                           for q, v in c_["stats"].items())))
                                          for s_, c_ in cycles.items())}

        latest = None
        readable = [r for r in results if r["readable"]]
        if readable:
            r = max(readable, key=lambda q: q["expno"])
            try:
                spec = self.spectrum(ds_dir, r["expno"], r["files"])
                y, _, _ = corrected(spec, ph, center, width)
                latest = {"row": r, "ppm": spec["ppm"], "y": y / spec["ns"]}
            except Exception:
                latest = None
        return {"meta": meta, "results": results, "ended": ended, "center": center,
                "width": width, "mode": mode, "off_mode": off_mode, "use_enh": use_enh,
                "starts": valid, "latest": latest, "phase": dict(ph), "ds_dir": ds_dir,
                "multi_set": len(set(r["set"] for r in results)) > 1,
                "show_integral": bool(ph.get("show_integral")) and mode != "sum" and not buildup and not chirp2d
                and not onoff,
                "off_ref": ref, "off_ref_used": ref_used, "chirp2d": chirp2d,
                "chirp_z": ph.get("chirp_z", "ratio") if ph.get("chirp_z") in CHIRP_Z else "ratio",
                "log_width": bool(ph.get("log_width", True)),
                "n_phase_skipped": len([q for q in results if q["phase_skipped"]]),
                "fid_mode": fid_mode, "fid_n": int(ph["fid_n"]), "fid_fit": bool(ph["fid_fit"]),
                "show_fid_phase": bool(ph.get("show_fid_phase")) and not chirp2d and not onoff, "need_fid": need_fid,
                "fid_ref": fid_ref, "latest_fid": latest_fid, "plan": run_plan(self.runpath),
                "buildup": buildup, "fits": fits, "set_cw": parse_set_cw(meta) if buildup else {},
                "fit_model": decay_model(ph.get("fit_model", "mono")) if decay else
                powdep_model(ph.get("fit_model")) if powdep else ph.get("fit_model", "mono"),
                "powdep": powdep, "power_cal": cal, "sqrt_power": sqrt_p,
                "decay": decay, "flip_deg": flip, "s_eq_fixed": ph.get("s_eq"),
                "error_bars": errm, "noise_region": region,
                "fit_sigma": bool(ph.get("fit_sigma")) and errm != "none",
                "log_d1": bool(ph.get("log_d1")), "normalize": bool(ph.get("normalize")),
                "planned": planned_records(self.runpath) if (buildup or decay) else None,
                "onoff": onoff, **onoff_a}

    # -- CSV ----------------------------------------------------------------------
    def window_integrals(self, ds_dir, r, ph, center, width):
        """(real integral, magnitude integral, note) per scan over the window, with the
        phase and baseline settings of ph."""
        tag = (proc_key(dict(ph, magnitude=False)), center, width)
        if tag != self.csv_tag:
            self.csv_cache, self.csv_tag = {}, tag
        key = (r["expno"], r["files"])
        hit = self.csv_cache.get(key)
        if hit is not None:
            return hit
        notes, re_i, mag_i = [], None, None
        try:
            spec = self.spectrum(ds_dir, r["expno"], r["files"])
            y, n1, _ = corrected(spec, dict(ph, magnitude=False), center, width)
            re_i = integrate(spec["ppm"], y, center, width) / spec["ns"]
            notes.extend(n1)
            if spec["im"] is None:
                notes.append("magnitude integral: %s" % spec["im_note"])
            else:
                y, n2, _ = corrected(spec, dict(ph, magnitude=True), center, width)
                mag_i = integrate(spec["ppm"], y, center, width) / spec["ns"]
                notes.extend("magnitude integral: " + x for x in n2)
        except Exception as ex:
            notes.append(str(ex))
        out = (re_i, mag_i, "; ".join(notes))
        self.csv_cache[key] = out
        return out

    def write_csv(self, path, a):
        """One row per record; a must come from run(force_fid=True)."""
        ph = a["phase"]

        def g6(x):
            return "" if x is None else "%.6g" % x
        rows = []
        for r in a["results"]:
            f = r["fid"] or {}
            if r["files"] is not None:
                re_i, mag_i, inote = self.window_integrals(a["ds_dir"], r, ph, a["center"], a["width"])
            else:
                re_i, mag_i, inote = None, None, r["note"]
            date = f.get("date")
            rows.append([
                r["expno"], r["set"], r["kind"], r["label"],
                "" if r["freq"] is None else "%.4f" % r["freq"],
                "" if date is None else time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(date)),
                "" if date is None else "%d" % date,
                f.get("ns") if f.get("ns") is not None else (r["ns"] if r["ns"] is not None else ""),
                g6(f.get("rg")), g6(f.get("grpdly")),
                g6(r.get("value")), "" if r.get("at") is None else "%.2f" % r["at"],
                g6(r.get("y")), g6(r.get("integral")), g6(r.get("yi")),
                g6(f.get("mean")), g6(f.get("fit")),
                "" if f.get("phase_rel") is None else "%.2f" % f["phase_rel"],
                "" if f.get("phase") is None else "%.2f" % f["phase"],
                g6(re_i), g6(mag_i),
                "; ".join([x for x in (f.get("note", ""), inote) if x])])
        n = a["fid_n"]
        fidm = a["fid_mode"]
        if a.get("off_ref_used"):
            ydef = "%s_on / %s_off - 1, I_off = the OFF reference of the run" % (("FID(t0)",) * 2 if fidm else ("I", "I"))
        elif a["use_enh"]:
            ydef = "%s_on / %s_off - 1, I_off = the start OFF of the set" % (("FID(t0)",) * 2 if fidm else ("I", "I"))
        else:
            ydef = "intensity_per_scan (no OFF reference)"
        st = phase_status(a)
        head = [
            ("file", "dnp_viewer.py records.csv, one row per record"),
            ("run", run_label(self.runpath)),
            ("written", time.strftime("%Y-%m-%d %H:%M:%S")),
            ("plotted_value", "intensity_per_scan, y: the values the viewer plots"),
            ("mode", mode_label(a["mode"], a) if fidm else a["mode"]),
            ("window", "not used (FID(t0))" if fidm else window_text(a)),
            ("intensity_per_scan", "FID(t0) / (NS*RG)" if fidm else
             {"extreme": "the point of largest |value| in the window / NS",
              "max": "the largest point in the window / NS",
              "sum": "the sum of the points in the window / NS"}.get(a["mode"], a["mode"] + " / NS")),
            ("ppm_of_point", "ppm of the point used (extreme, max); empty for sum and FID(t0)"),
            ("y", ydef),
            ("integral_per_scan", "integral over the %s (sum of the points times the ppm step) / NS, "
             "with the viewer's phase, magnitude and baseline settings" % window_text(a)),
            ("y_integral", "the same ratio as y for integral_per_scan; empty when not computed"),
            ("correction", "; ".join(st) if st else "phase as processed by TopSpin"),
            ("fid_t0", "|fid| at t0 divided by NS*RG, from the N = %d complex points c[g:g+N], "
             "g = ceil(GRPDLY); mean = mean |c|, fit = straight line fitted to |c| against the point "
             "index, evaluated at t = GRPDLY; the viewer uses %s" % (n, "fit" if a["fid_fit"] else "mean")),
            ("fid_phase_deg", "arg(mean c[g:g+N]) minus the median over the ON records (%s), wrapped to "
             "(-180, 180]; fid_phase_abs_deg: without that reference"
             % ("none" if a["fid_ref"] is None else "%.2f deg" % a["fid_ref"])),
            ("real_integral_per_scan", "integral over the %s / NS, real part; magnitude_integral_per_scan: "
             "of |1r + i*1i|; phase %s%s"
             % (window_text(a), describe_phase(dict(ph, magnitude=False, baseline=False), window=False),
                "; baseline polynomial order %d on both" % ph["order"] if ph["baseline"] else "; no baseline")),
            ("acq_time", "acqus DATE in the local time of the computer that wrote this file")]
        head = ["%s: %s" % kv for kv in head]
        cols = ["expno", "set", "kind", "label", "freq_GHz", "acq_time", "acq_epoch_s", "ns", "rg",
                "grpdly", "intensity_per_scan", "ppm_of_point", "y", "integral_per_scan",
                "y_integral", "fid_t0_mean_per_ns_rg", "fid_t0_fit_per_ns_rg", "fid_phase_deg",
                "fid_phase_abs_deg", "real_integral_per_scan", "magnitude_integral_per_scan", "note"]
        if a.get("buildup") or a.get("decay"):   # D1 after the frequency
            cols.insert(5, "d1_s")
            for row, r in zip(rows, a["results"]):
                row.insert(5, "" if r["d1"] is None else "%g" % r["d1"])
        if a.get("decay"):                       # then the time after the microwaves went off
            cols[6:6] = ["t_s", "target_s"]
            for row, r in zip(rows, a["results"]):
                row[6:6] = ["" if r.get("t") is None else "%.3f" % r["t"],
                            "" if r.get("target") is None else "%g" % r["target"]]
        if a.get("powdep"):                      # drive voltage and power after the frequency
            cols[5:5] = ["drive_V", "power_fraction", "power_mW_cal"]
            for row, r in zip(rows, a["results"]):
                row[5:5] = ["" if r.get("volt") is None else "%.3f" % r["volt"],
                            "" if r.get("pfrac") is None else "%.5f" % r["pfrac"],
                            "" if r.get("pmw") is None else "%.4g" % r["pmw"]]
            if a.get("power_cal") is not None:
                head.append("power_fraction: power at drive_V / power at %s; power_mW_cal: from the "
                            "calibration (%s)" % (cal_text(a["power_cal"]), a["power_cal"]["source"]))
        if a.get("chirp2d"):                     # chirp width, time, and sweep rate after the frequency
            cols[5:5] = ["width_MHz", "time_us", "rate_MHz_per_us"]
            for row, r in zip(rows, a["results"]):
                ok = r.get("width") is not None and r.get("ctime")
                row[5:5] = ["" if r.get("width") is None else "%g" % r["width"],
                            "" if r.get("ctime") is None else "%g" % r["ctime"],
                            "%.4g" % chirp_rate_of(a, r["width"], r["ctime"]) if ok else ""]
            head.append("rate_MHz_per_us: %swidth / time" % ("2 x " if chirp_factor(a["meta"].get("shape", "I")) == 2
                                                             else ""))
        if a.get("off_ref") is not None:
            head.append("off_reference: " + off_ref_text(a, True))
        if a.get("error_bars") == "noise":       # noise-floor sigmas at the end
            cols += ["noise_sigma_point_per_scan", "sigma_value", "sigma_integral"]
            head.append("noise_sigma_point_per_scan: noise of one spectrum point; sigma_value: of the "
                        "intensity measure (FID(t0): per NS*RG, from the fid tail); sigma_integral: of the "
                        "window integral with the viewer's settings (%s)" % error_text(a, ascii_only=True))
            for row, r in zip(rows, a["results"]):
                row += [g6(r.get("noise")), g6(r.get("err")), g6(r.get("err_int"))]
        tmp = path + ".tmp"
        with open(tmp, "w", newline="") as fh:
            for h in head:
                fh.write("# %s\n" % h)
            w = csv.writer(fh)
            w.writerow(cols)
            w.writerows(rows)
        os.replace(tmp, path)


def window_text(a):
    if a["center"] is None:
        return "whole spectrum"
    return "window %.1f +/- %.1f ppm" % (a["center"], a["width"] / 2.0)


def grpdly_text(res):
    grp = sorted(set(r["fid"]["grpdly"] for r in res if r["fid"] and r["fid"]["g"] is not None))
    if len(grp) == 1:
        return "GRPDLY %.4g, g = %d" % (grp[0], int(math.ceil(grp[0])))
    if grp:
        return "GRPDLY %.4g to %.4g (differs between records)" % (grp[0], grp[-1])
    return "no usable GRPDLY"


def fid_status(a):
    """Lines describing FID(t0) / the FID phase, with the records it could not be computed for."""
    lines = []
    if not (a["fid_mode"] or a["show_fid_phase"]):
        return lines
    res = a["results"]
    gtxt = grpdly_text(res)
    n = a["fid_n"]
    if a["fid_mode"]:
        how = ("line fitted to |fid[g..g+%d]|, at t = GRPDLY" % (n - 1) if a["fid_fit"]
               else "mean |fid[g..g+%d]|" % (n - 1))
        lines.append("FID(t0): %s / (NS*RG); %s" % (how, gtxt))
    if a["show_fid_phase"]:
        ref = "the ON records"
        if a.get("buildup") and not any(r["kind"] == "ON" for r in res):
            ref = "the records"
        lines.append("FID phase (lower panel): arg(mean fid[g..g+%d]) relative to the median of %s%s"
                     % (n - 1, ref, "" if a["fid_mode"] else "; " + gtxt))
    bad = OrderedDict()                  # reason -> expnos without a usable GRPDLY
    for r in res:
        if r["fid"] and r["fid"]["read"] and r["fid"]["g"] is None:
            bad.setdefault(r["fid"]["note"].replace(": FID(t0) not computed", ""), []).append(r["expno"])
    for why, ex in bad.items():
        lines.append("WARNING: FID(t0) not computed for %d record(s), %s: expno %s"
                     % (len(ex), why, ", ".join(str(e) for e in ex[:6]) + (", ..." if len(ex) > 6 else "")))
    return lines


def phase_status(a):
    """Lines describing the correction for the figure and the TSV; [] if nothing is corrected.
    In FID(t0) mode the spectrum settings are listed only when the window integral is shown."""
    lines = spectrum_status(a)
    if a["fid_mode"]:
        lines = ["window integral: " + x for x in lines] if a["show_integral"] else []
    return fid_status(a) + lines


def spectrum_status(a):
    ph = a["phase"]
    lines = []
    if ph.get("magnitude"):
        lines.append("magnitude spectra |1r + i*1i| (phase not used)")
        if a["n_phase_skipped"]:
            lines.append("magnitude not possible for %d record(s) without 1i (see the TSV)"
                         % a["n_phase_skipped"])
    elif phase_active(ph):
        lines.append("phase correction: " + describe_phase(dict(ph, baseline=False), window=False))
        if a["n_phase_skipped"]:
            lines.append("phase correction not applied to %d record(s) (see the TSV)"
                         % a["n_phase_skipped"])
    if ph["baseline"]:
        lines.append("baseline correction: polynomial order %d" % ph["order"])
    if ph.get("show_integral") and a["mode"] == "sum":
        lines.append("integral not plotted separately: the intensity mode is already 'sum'")
    return lines


def run_plan(runpath):
    """(first, last) planned expno from settings.txt in the run folder (written by dnp_core.py),
    or None (older run files have none)."""
    if not is_run_folder_layout(runpath):
        return None
    try:
        with open(os.path.join(os.path.dirname(runpath), "settings.txt")) as fh:
            for line in fh:
                m = re.match(r"#\s*expnos:\s*(\d+)\.\.(\d+)", line)
                if m:
                    return int(m.group(1)), int(m.group(2))
    except Exception:
        pass
    return None


def clock(t, now):
    """HH:MM, with the date if t is not today."""
    if time.strftime("%Y%m%d", time.localtime(t)) == time.strftime("%Y%m%d", time.localtime(now)):
        return time.strftime("%H:%M", time.localtime(t))
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))


def run_state(a, now=None):
    """State of the run for the window: kind ('running', 'stale', 'complete', 'stopped'),
    title and detail. 'stale': no end line, but no new record for much longer than usual."""
    now = time.time() if now is None else now
    rows = a["results"]
    times = []
    for r in rows:
        try:
            times.append(time.mktime(time.strptime(r["finished"], "%Y-%m-%d %H:%M:%S")))
        except Exception:
            pass
    plan = a.get("plan")
    last = max([r["expno"] for r in rows]) if rows else None
    meta = a.get("meta", {})
    if a.get("onoff"):                         # on/off loop: cycles, not records
        plan = None
        try:
            period = float(meta.get("period_min", "10")) * 60.0
            n_max = int(meta.get("n_cycles", "0"))
        except ValueError:
            period, n_max = 600.0, 0
        k = max([r["set"] for r in rows] or [0])
        parts = ["cycle %d of %s" % (k, ("at most %d, until End loop" % n_max) if meta.get("open_ended") == "yes"
                                     else str(n_max))]
        if a["ended"] is None and times and meta.get("open_ended") != "yes" and a.get("cycles"):
            t_first = min(c["start"] for c in a["cycles"].values())
            parts.append("ends ≈ %s" % clock(t_first + n_max * period, now))
        if a["ended"] is None and times and now - times[-1] > 2 * period + 600:
            return {"kind": "stale", "title": "No new record for %d min" % ((now - times[-1]) // 60),
                    "detail": " · ".join(parts + ["last record %s" % clock(times[-1], now),
                                                  "the run file has no end line: check TopSpin"])}
        if a["ended"] is None:
            if times:
                parts.append("last record %s" % clock(times[-1], now))
            return {"kind": "running", "title": "Loop running", "detail": " · ".join(parts)}
    if a.get("onoff"):
        pass
    elif plan is not None:
        done = 0 if last is None else last - plan[0] + 1
        total = plan[1] - plan[0] + 1
        parts = ["record %d of %d" % (done, total)]
    else:
        done, total = len(rows), None
        parts = ["%d record%s" % (done, "" if done == 1 else "s")]
    gaps = np.diff(times[-11:]) if len(times) >= 2 else np.array([])
    step = float(np.median(gaps)) if gaps.size else None
    ended = a["ended"]
    if ended is not None:
        if times:
            parts.append("last record %s" % clock(times[-1], now))
        if ended == "complete":
            return {"kind": "complete", "title": "Finished", "detail": " · ".join(parts)}
        return {"kind": "stopped", "title": "Stopped before the end",
                "detail": " · ".join([ended[len("stopped: "):] if ended.startswith("stopped: ") else ended]
                                     + parts)}
    planned = a.get("planned")                 # build-up: expected duration of each record
    if planned and last is not None:
        todo = [e for x, e in planned if x > last]
    else:
        todo = None
    if times:
        quiet = now - times[-1]
        limit = max(4 * step, 600) if step else 3600      # s without a new record
        if todo:                               # records differ in length: the next one is overdue
            limit = max(2 * todo[0], todo[0] + 600)
        if quiet > limit:
            return {"kind": "stale", "title": "No new record for %d min" % (quiet // 60),
                    "detail": " · ".join(parts + ["last record %s" % clock(times[-1], now),
                                                  "the run file has no end line: check TopSpin"])}
        if todo:
            parts.append("ends ≈ %s" % clock(times[-1] + sum(todo), now))
        elif step and total is not None and done < total and todo is None:
            parts.append("ends ≈ %s" % clock(times[-1] + (total - done) * step, now))
        parts.append("last record %s" % clock(times[-1], now))
    return {"kind": "running", "title": "Experiment running", "detail": " · ".join(parts)}


def profile_info(a, runpath):
    """Rows (key, text, warn) describing the run and the profile, for the window."""
    meta, res, fidm = a["meta"], a["results"], a["fid_mode"]
    rows = []
    started = meta.get("started", "")
    if "conditions_runtxt" in meta:
        run = [meta.get("sample", "") or "no sample",
               ("rotor %s" % meta["rotor"]) if meta.get("rotor") else "no rotor",
               ("%s kHz MAS" % meta["mas_khz"]) if meta.get("mas_khz") else "no MAS rate",
               meta.get("temp", "") or "no temperature",
               RUN_TYPE_NAME.get(meta.get("type", "fs"), meta.get("type", ""))]
        if meta.get("edited"):
            run[-1] += " (corrected in DNP runs)"
    else:
        run = [x for x in (meta.get("sample", ""), meta.get("conditions", "")) if x]
    run.append("run %s" % run_label(runpath))
    run.append("dataset %s" % (os.path.basename(meta.get("dataset_dir", "")) or "?"))
    if started:
        run.append("started %s" % started[:16])
    rows.append(("Run", " · ".join(run), False))
    win = window_text(a).replace("+/-", "±")
    if fidm:
        meas = [mode_label(a["mode"], a), grpdly_text(res), "divided by NS·RG"]
    else:
        meas = [win, "%s (%s)" % (a["mode"], MODE_HELP.get(a["mode"], ""))]
    proc = spectrum_status(a)
    proc_txt = " · ".join(proc) if proc else "spectra as processed by TopSpin"
    if fidm:
        if a["show_integral"]:
            meas.append("window integral: %s, %s" % (win, proc_txt))
    else:
        meas.append(proc_txt)
        if a["show_integral"] and a["mode"] != "sum":
            meas.append("window integral also plotted")
    if a.get("error_bars", "none") != "none":
        meas.append(error_text(a))
    if a.get("powdep") and a.get("power_cal") is not None and a.get("fit_model") != "none":
        meas.append("fit: %s, %s, ± 1 standard error" % (powdep_formula(not a["use_enh"]), fit_weight_text(a)))
    rows.append(("Measure", " · ".join(meas), False))
    if a.get("powdep"):
        rows += powdep_info_rows(a)
    if a.get("chirp2d"):
        rows += chirp_info_rows(a)
    if a.get("off_ref") is not None:
        rows.append(("OFF ref", off_ref_text(a, full=False).replace("OFF reference ", "", 1)
                     .replace("NS*RG", "NS·RG"), not a.get("off_ref_used")))
    ref = a.get("off_ref") if a.get("off_ref_used") else None
    unit = "per NS·RG" if fidm else "per scan"
    offs = [r for r in res if r["kind"] == "OFF"]
    set_ids = sorted(set(r["set"] for r in offs))
    for s in set_ids[-3:]:
        txt = []
        so = None
        for r in [q for q in offs if q["set"] == s]:
            if r["value"] is None:
                txt.append("%s (expno %d): %s" % (r["label"], r["expno"], r["note"]))
            else:
                txt.append("%s (expno %d) %.4g %s" % (r["label"], r["expno"], r["value"], unit)
                           + ((", %.3f × reference" % (r["value"] / ref["value"])) if ref is not None else ""))
            if r["label"] == "start" and so is None:
                so = r
        eo = [q for q in offs if q["set"] == s and q["label"] == "end"]
        if so is not None and so["value"] and eo and eo[0]["value"] is not None:
            txt.append("end/start %.3f" % (eo[0]["value"] / so["value"]))
        rows.append(("OFF" if len(set_ids) == 1 else "OFF set %d" % s, " · ".join(txt), False))
    if len(set_ids) > 3:
        rows.append(("", "(OFF records of the last 3 of %d sets)" % len(set_ids), False))
    if a["off_mode"] in ("start", "both") and not a["use_enh"]:
        rows.append(("Warning", "no usable start OFF: the %s shows the intensity per scan"
                     % ("map" if a.get("chirp2d") else "profile"), True))
    for line in fid_status(a):
        if line.startswith("WARNING: "):
            rows.append(("Warning", line[len("WARNING: "):], True))
    bad = [r for r in res if r["kind"] == "ON" and r["value"] is None
           and not (fidm and r["fid"]["read"] and r["fid"]["g"] is None)]
    for r in bad[-3:]:
        rows.append(("Warning", "expno %d: %s" % (r["expno"], r["note"]), True))
    return rows


def series_name(key, multi):
    kind, s = key
    if s == 0:                                   # mean over repeated records
        return "%s mean" % kind
    return ("%s set %d" % (kind, s)) if multi else kind


def bu_series_name(key, a):
    """Name of a build-up series: by its frequency for a build-up with several frequencies
    ('526.008 GHz', '526.008 GHz #2' for a repeat, '526.008 GHz mean'), else series_name."""
    cw = a.get("set_cw") or {}
    kind, s = key
    if not cw:
        return series_name(key, a["multi_set"])
    if s < 0:
        first = min([q for q in cw if cw[q][2] == -s] or [0])
        return ("%s mean" % cond_label(cw, first)) if first else "%s mean" % kind
    if s not in cw:
        return series_name(key, a["multi_set"])
    reps = len([q for q in cw if cw[q][2] == cw[s][2]])
    k = len([q for q in cw if cw[q][2] == cw[s][2] and q <= s])
    return cond_label(cw, s) + ((" #%d" % k) if reps > 1 else "")


def bu_fit_key(r, em):
    """The key of the fitted series that holds record r (see buildup_view)."""
    if em == "repeats":
        return (r["kind"], -r["cond"]) if r.get("cond") else (r["kind"], 0)
    return (r["kind"], r["set"])


def fit_ratios(a):
    """[(set, S_inf ratio, max S/sqrt(t) ratio)] for the sets with both ON and OFF fitted."""
    out = []
    fits = a["fits"]
    for (kind, s), f in fits.items():
        g = fits.get(("OFF", s))
        if kind != "ON" or g is None or "error" in f or "error" in g \
                or not (f["determined"] and g["determined"]):
            continue
        r1 = f["s_inf"] / g["s_inf"] if g["s_inf"] else None
        r2 = f["s_opt"] / g["s_opt"] if g["s_opt"] else None
        out.append((s, r1, r2))
    return out


def buildup_info(a, runpath):
    """Rows (key, text, warn) for a build-up run, for the window: run, measure and fit model,
    one row per fitted series, the ON/OFF ratios, and notes and warnings."""
    rows = profile_info(a, runpath)[:1]          # Run
    model = a["fit_model"]
    if a["fid_mode"]:
        meas = [mode_label(a["mode"], a), grpdly_text(a["results"]), "per NS·RG"]
    else:
        proc = spectrum_status(a)
        meas = [window_text(a).replace("+/-", "±"), a["mode"],
                "; ".join(proc) if proc else "spectra as processed by TopSpin"]
    meas.append("fit: %s %s, %s, ± 1 standard error" % (FIT_MODELS[model], FIT_FORMULAS_UI[model],
                                                         fit_weight_text(a)))
    if a["error_bars"] != "none":
        meas.append(error_text(a))
    rows.append(("Measure", " · ".join(meas), False))
    multi = a["multi_set"]
    notes = []
    for key, f in a["fits"].items():
        name = bu_series_name(key, a)
        if "error" in f:
            rows.append((name, "no fit: %s" % f["error"], True))
            continue
        rows.append((name, fit_summary_ui(f), not f["determined"]))
        notes += ["%s %s" % (name, ui_text(n)) for n in f["notes"]]
    for s, r1, r2 in fit_ratios(a):
        txt = []
        if r1 is not None:
            txt.append("S∞ %.4g" % r1)
        if r2 is not None:
            txt.append("max S/√t %.4g" % r2)
        rows.append(("ON/OFF" if (not multi or s == 0) else "ON/OFF %d" % s, " · ".join(txt), False))
    if not a["fits"]:
        rows.append(("", "waiting for the first record", False))
    if notes:
        rows.append(("Note", "; ".join(notes), True))
    for line in fid_status(a):
        if line.startswith("WARNING: "):
            rows.append(("Warning", line[len("WARNING: "):], True))
    bad = [r for r in a["results"] if r["value"] is None
           and not (a["fid_mode"] and r["fid"]["read"] and r["fid"]["g"] is None)]
    for r in bad[-3:]:
        rows.append(("Warning", "expno %d: %s" % (r["expno"], r["note"]), True))
    return rows


def write_buildup_tsv(path, a):
    """values.tsv of a build-up: one row per record, with D1 and the fitted value; the fits in
    the header."""
    if a["fid_mode"]:
        what = "mode %s (intensity_per_scan = FID(t0) / (NS*RG))" % mode_label(a["mode"], a)
    else:
        what = "%s, mode %s" % (window_text(a), a["mode"])
    fits = a["fits"]
    with open(path, "w") as fh:
        fh.write("# build-up; %s; y = %s against D1\n"
                 % (what, "FID(t0) per NS*RG" if a["fid_mode"] else "intensity per scan"))
        st = phase_status(a)
        fh.write("# %s\n" % ("; ".join(st) if st else "phase: as processed by TopSpin"))
        fh.write("# fit: %s, %s; least squares %s; +/- one standard error\n"
                 % (FIT_MODELS[a["fit_model"]], FIT_FORMULAS[a["fit_model"]], fit_weight_text(a, True)))
        em = a["error_bars"]
        if em != "none":
            fh.write("# %s\n" % error_text(a, ascii_only=True))
        cw = a.get("set_cw") or {}
        if cw:
            fh.write("# sets: %s\n" % "; ".join(["%d = %.4f GHz, power %g" % (q, cw[q][0], cw[q][1])
                                                  for q in sorted(cw)]))
        for key, f in fits.items():
            name = bu_series_name(key, a)
            if "error" in f:
                fh.write("# %s: no fit: %s\n" % (name, f["error"]))
            else:
                notes = f["notes"] + ([] if f["determined"] else ["not determined: " + f["why"]])
                fh.write("# %s: %s%s\n" % (name, fit_summary(f, ascii_only=True),
                                          "".join("; NOTE: " + n for n in notes)))
        for s, r1, r2 in fit_ratios(a):
            fh.write("# ON/OFF%s: S_inf ratio %s; max S/sqrt(t) ratio %s\n"
                     % (" set %d" % s if (a["multi_set"] and s) else "",
                        "-" if r1 is None else "%.4g" % r1, "-" if r2 is None else "%.4g" % r2))
        view = buildup_view(a["results"], em)
        extra = {"none": "", "noise": "\tsigma_per_scan", "repeats": "\tmean_per_scan\tsem_per_scan\tn_repeats"}[em]
        fh.write("expno\tkind\tlabel\tset\td1_s\tns\tintensity_per_scan\tppm_of_point\tfit_per_scan\tnote%s\n"
                 % extra)
        for r in a["results"]:
            f = fits.get(bu_fit_key(r, em))
            fv = ""
            if f is not None and "error" not in f and r["d1"] is not None:
                fv = "%.6g" % fit_model_value(f["model"], f["p"], [r["d1"]])[0]
            cols = ""
            if em == "noise":
                cols = "\t" + ("" if r["ey"] is None else "%.4g" % r["ey"])
            elif em == "repeats":
                vp = view_point(view, r)
                if vp is None:
                    cols = "\t\t\t"
                else:
                    v, i = view[vp[0]], vp[1]
                    cols = "\t%.6g\t%s\t%d" % (v["y"][i], "" if v["e"][i] is None else "%.4g" % v["e"][i], v["n"][i])
            fh.write("%d\t%s\t%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s%s\n" % (
                r["expno"], r["kind"], r["label"], r["set"],
                "" if r["d1"] is None else "%g" % r["d1"],
                r["ns"] if r["ns"] is not None else r["ns_run"],
                "" if r["value"] is None else "%.6g" % r["value"],
                "" if r["at"] is None else "%.2f" % r["at"], fv, r["note"], cols))


def write_tsv(path, a):
    if a.get("onoff"):
        return write_onoff_tsv(path, a)
    if a.get("buildup"):
        return write_buildup_tsv(path, a)
    if a.get("decay"):
        return write_decay_tsv(path, a)
    if a["fid_mode"]:
        what = "mode %s (intensity_per_scan = FID(t0) / (NS*RG)); integral columns: %s" % (
            mode_label(a["mode"], a), window_text(a))
    else:
        what = "%s, mode %s" % (window_text(a), a["mode"])
    with open(path, "w") as fh:
        fh.write("# %s; y = %s\n"
                 % (what,
                    "I_on/I_off - 1 (OFF reference)" if a.get("off_ref_used") else
                    "I_on/I_off - 1 (start OFF of the set)" if a["use_enh"] else "intensity per scan"))
        if a.get("off_ref") is not None:
            fh.write("# %s\n" % off_ref_text(a, True))
        chirp = a.get("chirp2d")
        if chirp:
            for key, row, warn in chirp_info_rows(a, ascii_only=True):
                if key in ("Chirps", "Map"):
                    fh.write("# %s: %s\n" % (key.lower(), row))
            fh.write("# ratio_to_cw: intensity_per_scan / intensity_per_scan of the CW record (cw_expno) of the set\n")
        st = phase_status(a)
        fh.write("# %s\n" % ("; ".join(st) if st else "phase: as processed by TopSpin"))
        em = a.get("error_bars", "none")
        if em != "none":
            fh.write("# %s\n" % error_text(a, ascii_only=True))
        powdep = a.get("powdep")
        cal = a.get("power_cal")
        if powdep:
            if cal is not None:
                fh.write("# power_fraction: power at drive_V / power at %s; power_mW_cal: from the calibration "
                         "(%s)\n" % (cal_text(cal), cal["source"]))
            if a.get("fits"):
                fh.write("# fit: y = %s, P = power_fraction, %s; +/- 1 standard error\n"
                         % (powdep_formula(not a["use_enh"], True), fit_weight_text(a, True)))
            for key, f in (a.get("fits") or {}).items():
                name = powdep_series_name(key, len(a["fits"]) > 1) if (len(a["fits"]) > 1 or key[1] == 0) else "result"
                fh.write("# fit %s: %s\n" % (name, ("no fit: " + f["error"]) if "error" in f else
                                             powdep_summary(f, cal, True) + "".join("; " + n for n in f["notes"])))
        extra = {"none": "", "noise": "\tsigma_per_scan\ty_sigma\tintegral_sigma\ty_integral_sigma",
                 "repeats": "\ty_mean\ty_sem\tn_repeats"}[em]
        if chirp:
            extra = extra.replace("y_mean\ty_sem", "map_mean\tmap_sem")
            extra += "\twidth_MHz\ttime_us\trate_MHz_per_us\tratio_to_cw\tcw_expno"
            extra += "\tratio_sigma" if em == "noise" else ""
            cells = chirp_cells(a)
        fh.write("expno\tkind\tlabel\tfreq_GHz\t%sns\tintensity_per_scan\tppm_of_point\ty\tnote\tset"
                 "\tintegral_per_scan\ty_integral%s%s\n"
                 % ("drive_V\tpower_fraction\tpower_mW_cal\t" if powdep else "", extra,
                    "\ty_fit" if powdep and a.get("fits") else ""))
        fitted = {}
        for key, f in (a.get("fits") or {}).items():
            if "error" in f or not powdep:
                continue
            for r in a["results"]:
                if r["kind"] == "ON" and r.get("pfrac") is not None and (key[1] == 0 or r["set"] == key[1]):
                    fitted[r["expno"]] = float(powdep_value(f, [r["pfrac"]])[0])
        groups = profile_means(dict(a, show_integral=False))[0] if em == "repeats" else []
        for r in a["results"]:
            extra = ""
            if em == "noise":
                vals = [r.get("err"), r.get("ey"), r.get("err_int"), r.get("eyi")]
                extra = "".join("\t" + ("" if v is None else "%.4g" % v) for v in vals)
            elif em == "repeats" and chirp:      # the mean of the map's cell
                m = [c for c in cells.values() if r in c["recs"]]
                extra = ("\t%.6g\t%s\t%d" % (m[0]["z"], "" if m[0]["e"] is None else "%.4g" % m[0]["e"],
                                              m[0]["n"])) if m else "\t\t\t"
            elif em == "repeats":
                m = [q for q in groups if r in q["recs"]]
                extra = ("\t%.6g\t%s\t%d" % (m[0]["y"], "" if m[0]["e"] is None else "%.4g" % m[0]["e"],
                                              m[0]["n"])) if m else "\t\t\t"
            if chirp:
                ok = r.get("width") is not None and r.get("ctime")
                extra += "\t%s\t%s\t%s\t%s\t%s" % (
                    "" if r.get("width") is None else "%g" % r["width"],
                    "" if r.get("ctime") is None else "%g" % r["ctime"],
                    "%.4g" % chirp_rate_of(a, r["width"], r["ctime"]) if ok else "",
                    "" if r.get("ratio") is None else "%.6g" % r["ratio"],
                    "" if r.get("cw_ref") is None else "%d" % r["cw_ref"])
                if em == "noise":
                    extra += "\t" + ("" if r.get("eratio") is None else "%.4g" % r["eratio"])
            pcols = ""
            if powdep:
                pcols = "%s\t%s\t%s\t" % ("" if r.get("volt") is None else "%.3f" % r["volt"],
                                           "" if r.get("pfrac") is None else "%.5f" % r["pfrac"],
                                           "" if r.get("pmw") is None else "%.4g" % r["pmw"])
                if a.get("fits"):
                    extra += "\t" + ("%.6g" % fitted[r["expno"]] if r["expno"] in fitted else "")
            fh.write("%d\t%s\t%s\t%s\t%s%s\t%s\t%s\t%s\t%s\t%d\t%s\t%s%s\n" % (
                r["expno"], r["kind"], r["label"],
                "-" if r["freq"] is None else "%.4f" % r["freq"], pcols,
                r["ns"] if r["ns"] is not None else r["ns_run"],
                "" if r["value"] is None else "%.6g" % r["value"],
                "" if r["at"] is None else "%.2f" % r["at"],
                "" if r["y"] is None else "%.6g" % r["y"],
                r["note"], r["set"],
                "" if r["integral"] is None else "%.6g" % r["integral"],
                "" if r.get("yi") is None else "%.6g" % r["yi"], extra))


# --------------------------------------------------------------------------
# Plot
# --------------------------------------------------------------------------
SET_COLORS = ["#1f5fa8", "#2a9d5c", "#8e44ad", "#d68910", "#17a2b8", "#7f8c8d"]


class Panels:
    """The main figure: the profile (ax1, with the right-hand axis ax1b for the integral),
    the latest spectrum or FID (ax2), and the FID phase below the profile (ax3, same x
    axis; None while the phase panel is not shown). with_right=False: the profile only
    (ax2 None), as shown in the window next to the spectrum pane; reopen None: no
    reopen command along the bottom; compact: shorter labels (the window)."""

    def __init__(self, reopen, with_right=True, figsize=(12, 5), compact=False):
        self.fig = Figure(figsize=figsize)
        self.with_right = with_right
        self.compact = compact
        self.ax1 = self.ax2 = self.ax1b = self.ax3 = None
        self.show_phase = None
        self.layout(False)
        self.with_text = reopen is not None
        if self.with_text:
            self.fig.text(0.008, 0.012, "To reopen this plot from a terminal:  " + reopen,
                          ha="left", va="bottom", fontsize=8, family="monospace", color="0.3")

    def layout(self, show_phase):
        """Makes the axes for the phase panel shown or not. Returns True if they changed."""
        show_phase = bool(show_phase)
        if show_phase == self.show_phase:
            return False
        for ax in (self.ax1, self.ax1b, self.ax2, self.ax3):
            if ax is not None:
                self.fig.delaxes(ax)
        if not self.with_right:
            self.ax2 = None
            if show_phase:
                gs = self.fig.add_gridspec(2, 1, height_ratios=[2.6, 1])
                self.ax1 = self.fig.add_subplot(gs[0, 0])
                self.ax3 = self.fig.add_subplot(gs[1, 0], sharex=self.ax1)
            else:
                self.ax1 = self.fig.add_subplot(111)
                self.ax3 = None
        elif show_phase:
            gs = self.fig.add_gridspec(2, 2, width_ratios=[2, 1], height_ratios=[2.6, 1])
            self.ax1 = self.fig.add_subplot(gs[0, 0])
            self.ax2 = self.fig.add_subplot(gs[:, 1])
            self.ax3 = self.fig.add_subplot(gs[1, 0], sharex=self.ax1)
        else:
            self.ax1, self.ax2 = self.fig.subplots(1, 2, gridspec_kw={"width_ratios": [2, 1]})
            self.ax3 = None
        self.ax1b = self.ax1.twinx()
        self.ax1b.set_visible(False)
        self.show_phase = show_phase
        return True

    def layout_onoff(self):
        """Axes of an on/off loop: the enhancement against x (ax1) over the time panel (ax4);
        with_right: the latest spectrum (ax2) on the right."""
        if self.show_phase == "onoff":
            return False
        for ax in (self.ax1, self.ax1b, self.ax2, self.ax3, getattr(self, "ax4", None)):
            if ax is not None:
                try:
                    self.fig.delaxes(ax)
                except (KeyError, ValueError):
                    pass
        if self.with_right:
            gs = self.fig.add_gridspec(2, 2, width_ratios=[2, 1], height_ratios=[2.4, 1])
            self.ax2 = self.fig.add_subplot(gs[:, 1])
        else:
            gs = self.fig.add_gridspec(2, 1, height_ratios=[2.4, 1])
            self.ax2 = None
        self.ax1 = self.fig.add_subplot(gs[0, 0])
        self.ax4 = self.fig.add_subplot(gs[1, 0])
        self.ax3 = None
        self.ax1b = self.ax1.twinx()
        self.ax1b.set_visible(False)
        self.show_phase = "onoff"
        return True

    def fit_layout(self):
        """The window's figure (no title): the axes fill the canvas."""
        relayout(self.fig, 0.0, 1.0)


def record_what(r, multi):
    """'ON 526.050 GHz' or 'OFF start' (build-ups: 'ON, D1 30 s'), with the set if there are
    several."""
    if r.get("t") is not None:
        what = "reference (MW on)" if r["kind"] == "ON" else "t %.0f s" % r["t"]
    elif r.get("d1") is not None:
        what = "%s, D1 %g s" % (r["kind"], r["d1"])
    elif r.get("volt") is not None and r["kind"] == "ON":
        what = "ON %.3f V" % r["volt"] + ((", %.2f of full power" % r["pfrac"]) if r.get("pfrac") is not None else "")
    elif r["kind"] == "ON" and r.get("label") == "cw":
        what = "CW"
    elif r["kind"] == "ON" and r.get("width") is not None and r.get("ctime") is not None:
        what = "chirp %g MHz, %g us" % (r["width"], r["ctime"])
    else:
        what = ("ON %.3f GHz" % r["freq"]) if r["kind"] == "ON" else ("OFF %s" % r["label"])
    return ("set %d, %s" % (r["set"], what)) if multi else what


def draw_fid_start(ax, a):
    """Right-hand panel in FID(t0) mode: the start of the latest FID."""
    lf = a["latest_fid"]
    if lf is None:
        ax.text(0.5, 0.5, "no fid yet", transform=ax.transAxes, ha="center", va="center", color="0.4")
        return
    r = lf["row"]
    draw_fid_record(ax, lf["fid"], a["fid_n"], a["fid_fit"],
                    "latest: expno %d, %s, start of the FID" % (r["expno"], record_what(r, a["multi_set"])))


def draw_fid_record(ax, fid, n, fit, title):
    """|fid| / (NS*RG) against the point index, from a little before GRPDLY, with GRPDLY,
    the N points used, and FID(t0) (mean, or the fitted line at t = GRPDLY if fit)."""
    g, c = fid["g"], fid["c"]
    norm = float(fid["ns"]) * fid["rg"]
    start = max(0, (g if g is not None else 0) - 24)      # some points before GRPDLY, to see the onset
    stop = min(c.size, (g if g is not None else 0) + max(48, 3 * n))
    k = np.arange(start, stop)
    ax.plot(k, np.abs(c[start:stop]) / norm, ".-", color="0.15", lw=0.8, ms=4)
    if g is not None:
        ax.axvline(fid["grpdly"], color="#e67e22", ls="--", lw=1.0, label="GRPDLY %.3f" % fid["grpdly"])
        ax.axvspan(g - 0.5, g + n - 0.5, color="#1f5fa8", alpha=0.15, label="N = %d points from g = %d" % (n, g))
        try:
            m = fid_t0(fid, n)
            if fit and m["line"] is not None:
                kk = np.array([fid["grpdly"], g + n - 1.0])
                ax.plot(kk, m["line"][1] + m["line"][0] * kk, "-", color="#c0392b", lw=1.2)
                ax.plot([fid["grpdly"]], [m["fit"]], "o", color="#c0392b", ms=6, label="FID(t0) %.4g" % m["fit"])
            else:
                ax.plot([g, g + n - 1], [m["mean"], m["mean"]], "-", color="#c0392b", lw=2.0,
                        label="FID(t0) %.4g" % m["mean"])
        except ValueError as ex:
            ax.text(0.02, 0.95, str(ex), transform=ax.transAxes, va="top", fontsize=8, color="#8a1c1c")
        ax.legend(fontsize=7, loc="best")
    else:
        ax.text(0.02, 0.95, "%s: FID(t0) not computed" % fid["warn"], transform=ax.transAxes,
                va="top", fontsize=8, color="#8a1c1c")
    ax.set_xlim(start - 0.5, stop - 0.5)
    if title:
        ax.set_title(title, fontsize=9)
    ax.set_xlabel("fid point (complex)")
    ax.set_ylabel("|fid| / (NS*RG)")


def draw_fid_phase(ax3, a, compact=False):
    """Phase panel: FID phase of the ON records relative to their median, against frequency
    (or power)."""
    on = [r for r in a["results"] if r["kind"] == "ON" and r.get("px") is not None
          and r["fid"] and r["fid"]["phase_rel"] is not None]
    if on:
        sets = sorted(set(r["set"] for r in on))
        for i, s in enumerate(sets):
            pts = sorted([r for r in on if r["set"] == s], key=lambda r: r["px"])
            ax3.plot([r["px"] for r in pts], [r["fid"]["phase_rel"] for r in pts], "-o",
                     color=SET_COLORS[i % len(SET_COLORS)], ms=4 if len(pts) < 150 else 2.5, lw=1.0)
        latest = max(on, key=lambda r: r["expno"])
        ax3.plot([latest["px"]], [latest["fid"]["phase_rel"]], "o", color="#c0392b", ms=7, zorder=3)
    else:
        ax3.text(0.5, 0.5, "no FID phase (see the lines above the profile)", transform=ax3.transAxes,
                 ha="center", va="center", color="0.4")
    ax3.axhline(0.0, color="0.6", lw=0.8)
    if compact:
        ax3.set_title("FID phase (deg), relative to the median of the ON records", loc="left", fontsize=8)
    else:
        ax3.set_ylabel("FID phase (deg)", fontsize=9)
    ax3.set_xlabel(powdep_xlabel(a, compact) if a.get("powdep") else "mm-wave frequency (GHz)")
    ax3.grid(True, color="0.9")


def error_bars(ax, recs, xkey, ykey, ekey, color, lw=0.9, scale=1.0):
    """Error bars (no markers) at the records that have a sigma; returns the artists."""
    pts = [r for r in recs if r.get(ekey) is not None and r.get(ykey) is not None]
    if not pts:
        return []
    c = ax.errorbar([r[xkey] for r in pts], [r[ykey] * scale for r in pts],
                    yerr=[r[ekey] * scale for r in pts], fmt="none", ecolor=color, elinewidth=lw,
                    capsize=2.5, zorder=2.5)
    return [x for x in [c.lines[0]] + list(c.lines[1]) + list(c.lines[2]) if x is not None]


def profile_means(a):
    """Means over the sets at each frequency (power, for a power dependence): (peak or FID(t0)
    groups, integral groups)."""
    on = [r for r in a["results"] if r["kind"] == "ON" and r["y"] is not None and r.get("px") is not None]
    g = repeat_means(on, "px", "y", nd=4)
    gi = repeat_means([r for r in on if r.get("yi") is not None], "px", "yi", nd=4) \
        if a["show_integral"] else []
    return g, gi


def draw_profile_repeats(ax1, ax_int, a, ms=5, lw=1.2, latest=True):
    """The profile as the mean over the sets at each frequency with its standard error
    (and the window integral on ax_int). Returns the artists."""
    g, gi = profile_means(a)
    if not g:
        return []
    col = SET_COLORS[0]
    nsets = max(q["n"] for q in g)
    what = ("FID(t0)" if a["fid_mode"] else "peak") if a["show_integral"] else ""
    label = "mean of %d sets%s" % (nsets, (", " + what) if what else "")
    arts = error_bars(ax1, [{"x": q["x"], "y": q["y"], "e": q["e"]} for q in g], "x", "y", "e", col)
    arts += ax1.plot([q["x"] for q in g], [q["y"] for q in g], "o" if a.get("powdep") and a.get("fits") else "-o",
                     color=col, ms=ms if len(g) < 150 else 3, lw=lw, label=label)
    on = [r for q in g for r in q["recs"]]
    if latest and on:
        r = max(on, key=lambda q: q["expno"])
        m = [q for q in g if r in q["recs"]][0]
        ax1.plot([m["x"]], [m["y"]], "o", color="#c0392b", ms=8, zorder=3)
    if gi:
        if ax_int is not ax1:
            ax_int.set_visible(True)
            ax_int.set_ylabel("integral per scan (a.u. x ppm)")
        arts += error_bars(ax_int, [{"x": q["x"], "y": q["y"], "e": q["e"]} for q in gi], "x", "y", "e", col)
        arts += ax_int.plot([q["x"] for q in gi], [q["y"] for q in gi], "--s", color=col, mfc="none",
                            ms=4, lw=1.0, label="mean of %d sets, integral" % nsets)
    h, l = ax1.get_legend_handles_labels()
    if ax_int is not ax1 and ax_int.get_visible():
        h2, l2 = ax_int.get_legend_handles_labels()
        h, l = h + h2, l + l2
    ax1.legend(h, l, fontsize=8, loc="best")
    return arts


def draw_latest(ax2, a):
    """Right-hand panel of plot.png: the latest spectrum with the window, or the start of
    the latest FID (ax2 None: nothing)."""
    fidm, multi = a["fid_mode"], a["multi_set"]
    lt = a["latest"]
    if ax2 is None:
        return
    elif fidm:
        draw_fid_start(ax2, a)
    elif lt is not None:
        r, ppm, d = lt["row"], lt["ppm"], lt["y"]
        if a["center"] is None:
            lo, hi = float(ppm.min()), float(ppm.max())
            ax2.plot(ppm, d, color="0.15", lw=0.8)
        else:
            half = a["width"] / 2.0
            lo, hi = a["center"] - 4 * half, a["center"] + 4 * half
            sel = (ppm >= lo) & (ppm <= hi)
            if np.any(sel):
                ax2.plot(ppm[sel], d[sel], color="0.15", lw=0.8)
            ax2.axvspan(a["center"] - half, a["center"] + half, color="#1f5fa8", alpha=0.12)
        if r["at"] is not None and r["value"] is not None:
            ax2.plot([r["at"]], [r["value"]], "o", color="#c0392b", ms=6)
        ax2.set_xlim(hi, lo)
        ax2.set_title("latest: expno %d, %s" % (r["expno"], record_what(r, multi)), fontsize=9)
    else:
        ax2.text(0.5, 0.5, "no spectrum yet", transform=ax2.transAxes,
                 ha="center", va="center", color="0.4")
    if not fidm:
        ax2.set_xlabel("ppm")
        ax2.set_ylabel("intensity per scan")
    ax2.axhline(0.0, color="0.8", lw=0.6)


def off_ref_name(a, full=False):
    """The OFF reference as '<dataset>/<expno>' (full: its path)."""
    ref = a["off_ref"]
    path = ref.get("path") or a["meta"].get("off_ref", "?")
    if full:
        return path
    return "/".join(path.rstrip("/").split("/")[-2:])


def off_ref_text(a, ascii_only=False, full=True):
    """One line on the OFF reference of the run (OFF_REF): its value, or why it is not used."""
    ref = a["off_ref"]
    name = off_ref_name(a, full)
    if a.get("off_ref_used"):
        extra = ""
        if a["show_integral"] and ref.get("integral") is not None:
            extra += ", integral %.4g" % ref["integral"]
        if (a["fid_mode"] or a["show_fid_phase"]) and ref.get("fid") and ref["fid"].get("phase_rel") is not None:
            extra += ", FID phase %+.1f deg" % ref["fid"]["phase_rel"]
        return "OFF reference %s: %.4g per %s%s (the I_off of every set)" % (
            name, ref["value"], "NS*RG" if a["fid_mode"] else "scan", extra)
    why = ref.get("note") or ("zero" if ref.get("value") == 0.0 else "no value")
    return "OFF reference %s not usable (%s): %s" % (
        name, why, "the start OFF of each set is used instead" if a["use_enh"] else "intensities are plotted")


def off_lines(a):
    """Lines on the OFF records of the last 3 sets (and the OFF reference), above the plot."""
    res, multi, fidm, show_i = a["results"], a["multi_set"], a["fid_mode"], a["show_integral"]
    ref = a.get("off_ref") if a.get("off_ref_used") else None
    lines = []
    if a.get("off_ref") is not None:
        lines.append(off_ref_text(a, True, full=False))
    offs = [r for r in res if r["kind"] == "OFF"]
    set_ids = sorted(set(r["set"] for r in offs))
    if len(set_ids) > 3:
        lines.append("(OFF records of the last 3 of %d sets)" % len(set_ids))
        set_ids = set_ids[-3:]
    show_ph = fidm or a["show_fid_phase"]
    for s in set_ids:
        pre = ("set %d  " % s) if multi else ""
        so = None
        for r in [q for q in offs if q["set"] == s]:
            if r["value"] is None:
                lines.append("%sOFF %s (expno %d): %s" % (pre, r["label"], r["expno"], r["note"]))
            else:
                extra = (", integral %.4g" % r["integral"]) if show_i and r["integral"] is not None else ""
                if show_ph and r["fid"] and r["fid"]["phase_rel"] is not None:
                    extra += ", FID phase %+.1f deg" % r["fid"]["phase_rel"]
                if ref is not None:
                    extra += ", %.3f x the reference" % (r["value"] / ref["value"])
                lines.append("%sOFF %s (expno %d): %.4g per %s%s"
                             % (pre, r["label"], r["expno"], r["value"], "NS*RG" if fidm else "scan", extra))
            if r["label"] == "start" and so is None:
                so = r
        eo = [q for q in offs if q["set"] == s and q["label"] == "end"]
        if so is not None and so["value"] and eo and eo[0]["value"] is not None:
            extra = ""
            if show_i and so["integral"] and eo[0]["integral"] is not None:
                extra = " (integral %.3f)" % (eo[0]["integral"] / so["integral"])
            lines.append("%send OFF / start OFF = %.3f%s" % (pre, eo[0]["value"] / so["value"], extra))
    if a["off_mode"] in ("start", "both") and not a["use_enh"]:
        lines.append("start OFF not available: plotting intensity per scan")
    return lines


def draw(p, a, runpath):
    """p: Panels. ax1b, the twin of ax1 (right-hand axis), takes the integral when
    intensities are plotted."""
    for ax in getattr(p, "sec_axes", []):        # secondary axes of a power dependence
        try:
            ax.remove()
        except (ValueError, AttributeError, KeyError):
            pass
    p.sec_axes = []
    if a.get("buildup"):
        return draw_buildup(p, a, runpath)
    if a.get("decay"):
        return draw_decay(p, a, runpath)
    if a.get("chirp2d"):
        return draw_chirp2d(p, a, runpath)
    if a.get("onoff"):
        return draw_onoff(p, a, runpath)
    p.layout(a["show_fid_phase"])
    ax1, ax2, ax1b, ax3 = p.ax1, p.ax2, p.ax1b, p.ax3
    fig = p.fig
    ax1.clear()
    if ax2 is not None:
        ax2.clear()
    ax1b.clear()
    ax1b.set_visible(False)
    if ax3 is not None:
        ax3.clear()
    res = a["results"]
    multi = a["multi_set"]
    show_i = a["show_integral"]
    fidm = a["fid_mode"]
    powdep = a.get("powdep")
    on = [r for r in res if r["kind"] == "ON" and r["y"] is not None and r.get("px") is not None]

    # Profile, one series per set; with show_i also the integral of the window
    errm = a.get("error_bars", "none")
    if on and powdep:                            # fitted curves first, so that the legend has them
        plot_powdep_fits(ax1, a)
    if on and errm == "repeats":                 # the mean over the sets, with its standard error
        draw_profile_repeats(ax1, ax1 if a["use_enh"] else ax1b, a)
    elif on:
        sets = sorted(set(r["set"] for r in on))
        for i, s in enumerate(sets):
            pts = sorted([r for r in on if r["set"] == s], key=lambda r: r["px"])
            if multi:
                label = ("set %d, %s" % (s, "FID(t0)" if fidm else "peak")) if show_i else ("set %d" % s)
            elif fidm:
                label = "FID(t0)" if show_i else None
            else:
                label = ("peak (%s)" % a["mode"]) if show_i else None
            ax1.plot([r["px"] for r in pts], [r["y"] for r in pts], "o" if powdep and a.get("fits") else "-o",
                     color=SET_COLORS[i % len(SET_COLORS)], ms=5 if len(pts) < 150 else 3, lw=1.2,
                     label=label)
            if errm == "noise":
                error_bars(ax1, pts, "px", "y", "ey", SET_COLORS[i % len(SET_COLORS)])
        latest = max(on, key=lambda r: r["expno"])
        ax1.plot([latest["px"]], [latest["y"]], "o", color="#c0392b", ms=8, zorder=3)
        if show_i:
            target = ax1 if a["use_enh"] else ax1b
            if target is ax1b:
                ax1b.set_visible(True)
                ax1b.set_ylabel("integral per scan (a.u. x ppm)")
            ion = [r for r in on if r.get("yi") is not None]
            for i, s in enumerate(sets):
                pts = sorted([r for r in ion if r["set"] == s], key=lambda r: r["px"])
                if pts:
                    target.plot([r["px"] for r in pts], [r["yi"] for r in pts], "--s",
                                color=SET_COLORS[i % len(SET_COLORS)], mfc="none", ms=4, lw=1.0,
                                label=("set %d, integral" % s) if multi else "integral")
                    if errm == "noise":
                        error_bars(target, pts, "px", "yi", "eyi", SET_COLORS[i % len(SET_COLORS)])
            if ion:
                li = max(ion, key=lambda r: r["expno"])
                target.plot([li["px"]], [li["yi"]], "s", color="#c0392b", mfc="none", ms=8, zorder=3)
        xs = set(r["px"] for r in on)
        if len(xs) == 1 and not powdep:
            x0 = xs.pop()
            ax1.set_xlim(x0 - 0.005, x0 + 0.005)
        if multi or show_i or (powdep and a.get("fits")):
            h, l = ax1.get_legend_handles_labels()
            if ax1b.get_visible():
                h2, l2 = ax1b.get_legend_handles_labels()
                h, l = h + h2, l + l2
            ax1.legend(h, l, fontsize=8, loc="best")
    else:
        ax1.text(0.5, 0.5, "waiting for the first ON record", transform=ax1.transAxes,
                 ha="center", va="center", color="0.4")
    if a["use_enh"]:
        ax1.axhline(0.0, color="0.6", lw=0.8)
        if a.get("off_ref_used"):
            ax1.set_ylabel("%s\n(per %s; OFF = reference %s)" % (
                "FID(t0)_on / FID(t0)_off - 1" if fidm else "I_on / I_off - 1", "NS*RG" if fidm else "scan",
                off_ref_name(a)), linespacing=1.6)
        elif len(a["starts"]) == 1 and not multi:
            off_expno = list(a["starts"].values())[0]["expno"]
            if fidm:
                ax1.set_ylabel("FID(t0)_on / FID(t0)_off - 1\n(per NS*RG; OFF = expno %d)" % off_expno)
            else:
                ax1.set_ylabel("I_on / I_off - 1   (per scan; OFF = expno %d)" % off_expno)
        elif fidm:
            ax1.set_ylabel("FID(t0)_on / FID(t0)_off - 1\n(per NS*RG; start OFF of each set)")
        else:
            ax1.set_ylabel("I_on / I_off - 1   (per scan; start OFF of each set)")
    elif fidm:
        ax1.set_ylabel("FID(t0) / (NS*RG) (a.u.)")
    else:
        ax1.set_ylabel(("peak " if show_i else "") + "intensity per scan (a.u.)")
    if p.compact or powdep:                  # the window: short labels (the OFF expno is above the plot)
        if a["use_enh"]:
            ax1.set_ylabel("FID(t0) on/off - 1" if fidm else "I_on / I_off - 1")
        else:
            ax1.set_ylabel("FID(t0) / (NS*RG)" if fidm else "intensity per scan")
    if ax3 is not None:
        if not p.compact:                    # shorter profile axes: label on two lines
            lab = ax1.get_ylabel().replace("   (", "\n(")
            if powdep:                       # shorter still, under the drive-voltage axis
                lab = lab.split("\n")[0]
            ax1.set_ylabel(lab, fontsize=9)
        draw_fid_phase(ax3, a, p.compact)
        ax1.tick_params(labelbottom=False)
        fig.align_ylabels([ax1, ax3])
    else:
        ax1.set_xlabel(powdep_xlabel(a, p.compact) if powdep else "mm-wave frequency (GHz)")
    ax1.ticklabel_format(axis="x", useOffset=False)
    ax1.grid(True, color="0.9")
    if powdep:                                   # from zero power; the voltages on top, mW below
        xmax = max([1.0 if a.get("power_cal") is not None else POWDEP_FULL_V] + [r["px"] for r in on])
        ax1.set_xlim(0.0, xmax * 1.04)
        if on:
            p.sec_axes = powdep_axes(ax1, a, bottom_ax=ax3, compact=p.compact)

    # OFF records, phase and problems, shown above the profile
    lines = off_lines(a)
    offs = [r for r in res if r["kind"] == "OFF"]
    if errm != "none":
        lines.append(error_text(a, ascii_only=True))
    if powdep:
        if a["use_enh"]:
            lines.append("y: I_on/I_off - 1 per %s, with %s"
                         % ("NS*RG" if fidm else "scan", "the OFF reference" if a.get("off_ref_used") else
                            "the start OFF of each set" if multi else "the start OFF of the set"))
        for key, row, warn in powdep_info_rows(a, ascii_only=True):
            lines.append("%s: %s" % (key, row))
    lines.extend(phase_status(a))
    bad = [r for r in res if r["kind"] == "ON" and r["value"] is None
           and not (fidm and r["fid"]["read"] and r["fid"]["g"] is None)]   # listed by fid_status
    for r in bad[-3:]:
        lines.append("expno %d: %s" % (r["expno"], r["note"]))
    if lines and not p.compact:              # the window shows them above the plot instead
        ax1.set_title("\n".join(lines), loc="left", fontsize=8, color="0.25", family="monospace")

    draw_latest(ax2, a)

    if p.compact:                            # the window: no title either
        p.fit_layout()
        return
    meta = a["meta"]
    status = "running" if a["ended"] is None else a["ended"]
    if fidm:
        what = mode_label(a["mode"], a) + (("; integral: " + window_text(a)) if show_i else "")
    else:
        what = "%s, %s" % (window_text(a), a["mode"])
    fig.suptitle("%s  |  %s  |  %s\n%s  |  %s  |  %d ON, %d OFF  |  %s"
                           % (meta.get("sample", ""), meta.get("conditions", ""),
                              os.path.basename(meta.get("dataset_dir", "")) or os.path.dirname(runpath),
                              run_label(runpath), what,
                              len([q for q in res if q["kind"] == "ON"]), len(offs), status),
                           fontsize=9)
    relayout(fig, 0.05 if p.with_text else 0.0, 0.92)    # bottom 5 %: the reopen command


OFF_COLORS = ["#d68910", "#8e44ad", "#7f8c8d", "#17a2b8", "#2a9d5c", "#1f5fa8"]
D1_LABEL = "D1, build-up time (s)"


def buildup_style(kind, index):
    """(color, marker, marker face) of a build-up series: ON filled circles, OFF open squares."""
    if kind == "ON":
        c = SET_COLORS[index % len(SET_COLORS)]
        return c, "o", c
    return OFF_COLORS[index % len(OFF_COLORS)], "s", "none"


def fit_label(f, name, ascii_only=False):
    """Legend entry of a fitted curve, e.g. 'ON fit, T_B 29.6 s'."""
    P = f["params"]
    if f["model"] == "biexp":
        t = ("T1 %.3g s, T2 %.3g s" if ascii_only else "T₁ %.3g s, T₂ %.3g s") % (P["T_1"][0], P["T_2"][0])
    else:
        t = "T_B %.3g s" % P["T_B"][0]
        if f["model"] == "stretched":
            t += (", beta %.2f" if ascii_only else ", β %.2f") % P["beta"][0]
    return ("%s fit, %s" % (name, t)) if name else ("fit, %s" % t)


def plot_buildup(ax1, ax1b, a, ascii_only=False, ms=5):
    """The build-up series of a with their error bars (if any) and fitted curves, on ax1;
    OFF on ax1b when ON and OFF are both shown and not normalized. Returns (artists, sep,
    view, scales)."""
    view = buildup_view(a["results"], a["error_bars"])
    fits, norm, multi = a["fits"], a["normalize"], a["multi_set"]
    kinds = set(k for k, s in view)
    sep = len(kinds) == 2 and not norm
    xs = [x for v in view.values() for x in v["x"]]
    tt = None
    if xs:
        if a["log_d1"]:
            tt = np.exp(np.linspace(math.log(min(xs) / 2.0), math.log(max(xs) * 1.5), 300))
        else:
            tt = np.linspace(0.0, max(xs) * 1.05, 300)
    arts, scales, count = [], {}, {"ON": 0, "OFF": 0}
    named = multi or len(kinds) > 1 or a["error_bars"] == "repeats"
    for key, v in view.items():
        kind = key[0]
        col, mk, mfc = buildup_style(kind, count[kind])
        count[kind] += 1
        ax = ax1b if (sep and kind == "OFF") else ax1
        f = fits.get(key)
        ok = f is not None and "error" not in f
        scale = 1.0
        if norm:
            if not ok or not f["determined"] or not f["s_inf"]:
                continue                       # nothing to normalize to
            scale = 1.0 / f["s_inf"]
        scales[key] = scale
        name = bu_series_name(key, a)
        withe = [(x, y, e) for x, y, e in zip(v["x"], v["y"], v["e"]) if e is not None]
        if withe:
            c = ax.errorbar([q[0] for q in withe], [q[1] * scale for q in withe],
                            yerr=[q[2] * scale for q in withe], fmt="none", ecolor=col,
                            elinewidth=0.9, capsize=2.5, zorder=2.5)
            arts += [c.lines[0]] if c.lines[0] is not None else []
            arts += list(c.lines[1]) + list(c.lines[2])
        arts += ax.plot(v["x"], [y * scale for y in v["y"]], ls="none", marker=mk,
                        color=col, mfc=mfc, ms=ms, label=name, zorder=3)
        if ok:
            lab = fit_label(f, name if named else None, ascii_only)
            if not f["determined"]:
                lab = ("%s fit: not determined" % name) if named else "fit: not determined"
            arts += ax.plot(tt, fit_model_value(f["model"], f["p"], tt) * scale,
                            "-" if f["determined"] else "--", color=col, lw=1.1, label=lab, zorder=2)
    return arts, sep, view, scales


def view_point(view, rec):
    """(key, index) of the point of the view that holds the record, or None."""
    for key, v in view.items():
        for i, rs in enumerate(v["recs"]):
            if any(r["expno"] == rec["expno"] for r in rs):
                return key, i
    return None


def buildup_xlim(ax1, a, view):
    """Linear D1 axis from 0, or a log axis around the D1 values."""
    d1 = [x for v in view.values() for x in v["x"]]
    if a["log_d1"] and d1:
        ax1.set_xscale("log")
        ax1.set_xlim(min(d1) / 2.2, max(d1) * 1.6)
        # 0.1, 1, 10 rather than powers of ten (mathtext, which is not text in the EPS)
        ax1.xaxis.set_major_formatter(FuncFormatter(lambda v, pos: "%g" % v))
    elif d1:
        ax1.set_xlim(0.0, max(d1) * 1.07)


def buildup_ylabels(ax1, ax1b, a, view, sep, ascii_only=False):
    unit = "FID(t0) / (NS*RG)" if a["fid_mode"] else "intensity per scan"
    if a["normalize"]:
        ax1.set_ylabel("S / S_inf (fitted)" if ascii_only else "S / S∞ (fitted)")
    elif sep:
        ax1.set_ylabel("ON: " + unit, color=SET_COLORS[0])
        ax1b.set_ylabel("OFF: " + unit, color=OFF_COLORS[0])
    else:
        kinds = sorted(set(k for k, s in view))
        ax1.set_ylabel(unit + (" (%s)" % kinds[0] if len(kinds) == 1 else ""))


def draw_buildup(p, a, runpath):
    """The build-up: intensity against D1 with the fits (ax1, OFF on ax1b if separate), the
    FID phase below it if shown (ax3), and for plot.png the latest spectrum (ax2)."""
    p.layout(a["show_fid_phase"])
    ax1, ax2, ax1b, ax3 = p.ax1, p.ax2, p.ax1b, p.ax3
    fig = p.fig
    if ax1.get_xscale() != "linear":          # a log axis would warn about the limits of clear()
        ax1.set_xscale("linear")
    ax1.clear()
    if ax2 is not None:
        ax2.clear()
    ax1b.clear()
    ax1b.yaxis.tick_right()                    # clear() puts the twin's ticks and label on the left
    ax1b.yaxis.set_label_position("right")
    ax1b.set_visible(False)
    if ax3 is not None:
        ax3.clear()
    res, multi = a["results"], a["multi_set"]
    lines, sep, view, scales = plot_buildup(ax1, ax1b, a)
    allpts = [r for key, v in view.items() if key in scales for rs in v["recs"] for r in rs]
    if allpts:
        if sep:
            ax1b.set_visible(True)
        r = max(allpts, key=lambda q: q["expno"])
        key, i = view_point(view, r)
        ax = ax1b if (sep and key[0] == "OFF") else ax1
        ax.plot([view[key]["x"][i]], [view[key]["y"][i] * scales[key]], "o", color="#c0392b", ms=8,
                mfc="none", mew=1.8, zorder=4)
        h, l = ax1.get_legend_handles_labels()
        if sep:
            h2, l2 = ax1b.get_legend_handles_labels()
            h, l = h + h2, l + l2
        ax1.legend(h, l, fontsize=8, loc="best")
    else:
        ax1.text(0.5, 0.5, "waiting for the first record" if not view else
                 "no fit to normalize to (see the lines above)", transform=ax1.transAxes,
                 ha="center", va="center", color="0.4")
    buildup_ylabels(ax1, ax1b, a, view, sep)
    ax1.axhline(0.0, color="0.6", lw=0.8)
    buildup_xlim(ax1, a, view)
    if ax3 is not None:
        on = [r for r in res if r["d1"] is not None and r["fid"] and r["fid"]["phase_rel"] is not None]
        count = {"ON": 0, "OFF": 0}
        for key in [k for k in buildup_series(res)] or []:
            pts = sorted([r for r in on if (r["kind"], r["set"]) == key], key=lambda q: q["d1"])
            col, mk, mfc = buildup_style(key[0], count[key[0]])
            count[key[0]] += 1
            if pts:
                ax3.plot([r["d1"] for r in pts], [r["fid"]["phase_rel"] for r in pts], ls="none",
                         marker=mk, color=col, mfc=mfc, ms=4)
        if on:
            r = max(on, key=lambda q: q["expno"])
            ax3.plot([r["d1"]], [r["fid"]["phase_rel"]], "o", color="#c0392b", ms=7, mfc="none", mew=1.5)
        else:
            ax3.text(0.5, 0.5, "no FID phase (see the lines above the plot)", transform=ax3.transAxes,
                     ha="center", va="center", color="0.4")
        ax3.axhline(0.0, color="0.6", lw=0.8)
        if p.compact:
            ax3.set_title("FID phase (deg), relative to the median of the ON records", loc="left", fontsize=8)
        else:
            ax3.set_ylabel("FID phase (deg)", fontsize=9)
        ax3.set_xlabel(D1_LABEL)
        ax3.grid(True, color="0.9")
        ax1.tick_params(labelbottom=False)
        fig.align_ylabels([ax1, ax3])
    else:
        ax1.set_xlabel(D1_LABEL)
    ax1.grid(True, color="0.9")

    if p.compact:                            # the window: fit results above the plot, no title
        p.fit_layout()
        return
    lines = ["fit: %s, %s (%s; +/- one standard error)"
             % (FIT_MODELS[a["fit_model"]], FIT_FORMULAS[a["fit_model"]], fit_weight_text(a, True))]
    if a["error_bars"] != "none":
        lines.append(error_text(a, ascii_only=True))
    for key, f in a["fits"].items():
        name = bu_series_name(key, a)
        lines.append("%s: %s" % (name, ("no fit: " + f["error"]) if "error" in f
                                 else fit_summary(f, ascii_only=True)))
        if "error" not in f:
            lines += ["%s: NOTE: %s" % (name, n) for n in
                      f["notes"] + ([] if f["determined"] else ["not determined: " + f["why"]])]
    for s, r1, r2 in fit_ratios(a):
        lines.append("ON/OFF%s: S_inf ratio %s; max S/sqrt(t) ratio %s"
                     % (" set %d" % s if (multi and s) else "", "-" if r1 is None else "%.4g" % r1,
                        "-" if r2 is None else "%.4g" % r2))
    lines.extend(phase_status(a))
    bad = [r for r in res if r["value"] is None
           and not (a["fid_mode"] and r["fid"]["read"] and r["fid"]["g"] is None)]
    for r in bad[-3:]:
        lines.append("expno %d: %s" % (r["expno"], r["note"]))
    ax1.set_title("\n".join(lines), loc="left", fontsize=8, color="0.25", family="monospace")
    draw_latest(ax2, a)
    meta = a["meta"]
    status = "running" if a["ended"] is None else a["ended"]
    if a["fid_mode"]:
        what = mode_label(a["mode"], a)
    else:
        what = "%s, %s" % (window_text(a), a["mode"])
    fig.suptitle("%s  |  %s  |  %s\n%s  |  build-up, %s  |  %d ON, %d OFF  |  %s"
                 % (meta.get("sample", ""), meta.get("conditions", ""),
                    os.path.basename(meta.get("dataset_dir", "")) or os.path.dirname(runpath),
                    run_label(runpath), what, len([q for q in res if q["kind"] == "ON"]),
                    len([q for q in res if q["kind"] == "OFF"]), status), fontsize=9)
    relayout(fig, 0.05 if p.with_text else 0.0, 0.92)


EPS_RC = {
    "ps.useafm": True,                 # text as text in the standard PostScript fonts (Helvetica),
    "font.family": "sans-serif",       # editable in Illustrator; nothing embedded
    "font.sans-serif": ["Helvetica"],
    "font.size": 9,
    "axes.unicode_minus": False,       # '-' (Helvetica has no Unicode minus in matplotlib's metrics)
    "axes.linewidth": 0.8,
}


# PostScript glyph names of printable ASCII in Helvetica's standard encoding (' and ` are
# excluded: the standard encoding has curly quotes there)
PS_CHARS = dict(zip(
    "space exclam quotedbl numbersign dollar percent ampersand parenleft parenright asterisk plus "
    "comma hyphen period slash zero one two three four five six seven eight nine colon semicolon "
    "less equal greater question at bracketleft backslash bracketright asciicircum underscore "
    "braceleft bar braceright asciitilde".split(),
    " !\"#$%&()*+,-./0123456789:;<=>?@[\\]^_{|}~"))
PS_CHARS.update((c, c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")


def eps_for_illustrator(ps):
    """matplotlib writes text one glyph at a time (x y m /name glyphshow), which Illustrator
    turns into one text object per character; this writes each label as one string
    instead (x y m (text) show; labels with other characters stay as they are), and
    leaves out the clip around the whole page (matplotlib 3.3)."""
    glyph = re.compile(r"^\s*(-?[\d.]+) (-?[\d.]+) m /(\w+) glyphshow\s*$")
    out, run = [], []                         # run: (line, x, y, glyph name)

    def flush():
        if run:
            chars = [PS_CHARS.get(g[3]) for g in run]
            if None in chars or len(set(g[2] for g in run)) > 1:
                out.extend(g[0] for g in run)
            else:
                s = "".join(chars).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                out.append("%s %s m (%s) show" % (run[0][1], run[0][2], s))
            del run[:]
    for line in ps.split("\n"):
        m = glyph.match(line)
        if m:
            run.append((line, m.group(1), m.group(2), m.group(3)))
            continue
        flush()
        if re.match(r"^[\d.]+ [\d.]+ 0 0 clipbox$", line.strip()):
            continue
        out.append(line)
    flush()
    return "\n".join(out)


EPS_WIDTH = 7.0     # in: full page width (two columns) of ACS journals; Elsevier's is 190 mm


def write_profile_eps(path, a, aspect=None):
    """The frequency profile as EPS for editing in Adobe Illustrator: the profile (and the
    window integral and the FID phase when they are shown), without the lines above the
    plot, the grid or the marker of the latest record. Each trace is one path and each
    marker its own path; the data are not clipped to the axes (no clipping masks); the
    text is Helvetica text. The axes span the whole profile. Width EPS_WIDTH; height
    EPS_WIDTH * aspect (height/width of the profile in the window), 2 to 5 in."""
    if a.get("buildup"):
        return write_buildup_eps(path, a, aspect)
    if a.get("decay"):
        return write_decay_eps(path, a, aspect)
    if a.get("chirp2d"):
        return write_chirp_eps(path, a, aspect)
    if a.get("onoff"):
        return write_onoff_eps(path, a, aspect)
    from matplotlib.backends.backend_ps import FigureCanvasPS
    on = [r for r in a["results"] if r["kind"] == "ON" and r["y"] is not None and r.get("px") is not None]
    if not on:
        raise ValueError("no ON record with a value yet")
    powdep = a.get("powdep")
    multi, show_i, fidm = a["multi_set"], a["show_integral"], a["fid_mode"]
    with_ph = a["show_fid_phase"] and any(r["fid"] and r["fid"]["phase_rel"] is not None for r in on)
    with matplotlib.rc_context(EPS_RC):
        h = min(5.0, max(2.0, EPS_WIDTH * aspect)) if aspect else (4.4 if with_ph else 3.2)
        fig = Figure(figsize=(EPS_WIDTH, h))
        FigureCanvasPS(fig)
        if with_ph:
            gs = fig.add_gridspec(2, 1, height_ratios=[2.6, 1])
            ax1 = fig.add_subplot(gs[0, 0])
            ax3 = fig.add_subplot(gs[1, 0], sharex=ax1)
        else:
            ax1, ax3 = fig.add_subplot(111), None
        ax_i = ax1.twinx() if show_i and not a["use_enh"] else ax1
        lines = []
        errm = a.get("error_bars", "none")
        if powdep:
            lines += plot_powdep_fits(ax1, a, lw=1.0, ascii_only=True)
        if errm == "repeats":
            lines += draw_profile_repeats(ax1, ax_i, a, ms=4, lw=1.0, latest=False)
            ax1.get_legend().remove()
        for i, s in enumerate(sorted(set(r["set"] for r in on)) if errm != "repeats" else []):
            col = SET_COLORS[i % len(SET_COLORS)]
            pts = sorted([r for r in on if r["set"] == s], key=lambda r: r["px"])
            name = ("FID(t0)" if fidm else "peak") if show_i else None
            label = (("set %d, %s" % (s, name)) if name else ("set %d" % s)) if multi else name
            lines += ax1.plot([r["px"] for r in pts], [r["y"] for r in pts],
                              "o" if powdep and a.get("fits") else "-o", color=col, ms=4, lw=1.0, label=label)
            if errm == "noise":
                lines += error_bars(ax1, pts, "px", "y", "ey", col, lw=0.8)
            if show_i:
                ip = [r for r in pts if r.get("yi") is not None]
                lines += ax_i.plot([r["px"] for r in ip], [r["yi"] for r in ip], "--s", color=col, mfc="none",
                                   ms=4, lw=0.8, label=("set %d, integral" % s) if multi else "integral")
                if errm == "noise":
                    lines += error_bars(ax_i, ip, "px", "yi", "eyi", col, lw=0.8)
            if ax3 is not None:
                pp = [r for r in pts if r["fid"] and r["fid"]["phase_rel"] is not None]
                lines += ax3.plot([r["px"] for r in pp], [r["fid"]["phase_rel"] for r in pp], "-o",
                                  color=col, ms=3, lw=0.8)
        if a["use_enh"]:
            lines.append(ax1.axhline(0.0, color="0.6", lw=0.6, zorder=0))
            ax1.set_ylabel("FID(t0)_on / FID(t0)_off - 1" if fidm else "I_on / I_off - 1")
        else:
            ax1.set_ylabel("FID(t0) / (NS*RG) (a.u.)" if fidm else "intensity per scan (a.u.)")
        if ax_i is not ax1:
            ax_i.set_ylabel("integral per scan (a.u. x ppm)")
        if multi or show_i or errm == "repeats" or (powdep and a.get("fits")):
            h, l = ax1.get_legend_handles_labels()
            if ax_i is not ax1:
                h2, l2 = ax_i.get_legend_handles_labels()
                h, l = h + h2, l + l2
            ax1.legend(h, l, fontsize=8, frameon=False, loc="best")
        ax1.ticklabel_format(axis="x", useOffset=False)
        ax1.xaxis.set_major_locator(MaxNLocator(nbins=8))     # frequencies have 6-7 characters
        xlab = powdep_xlabel(a) if powdep else "mm-wave frequency (GHz)"
        if ax3 is not None:
            lines.append(ax3.axhline(0.0, color="0.6", lw=0.6, zorder=0))
            ax3.set_ylabel("FID phase (deg)")
            ax3.set_xlabel(xlab)
            ax1.tick_params(labelbottom=False)
        else:
            ax1.set_xlabel(xlab)
        if powdep:
            ax1.set_xlim(0.0, max([1.0 if a.get("power_cal") is not None else POWDEP_FULL_V]
                                  + [r["px"] for r in on]) * 1.04)
            powdep_axes(ax1, a, bottom_ax=ax3, ascii_only=True)
        for ln in lines:
            ln.set_clip_on(False)
        fig.tight_layout()
        save_eps_for_illustrator(fig, path)


FIGURE_RC = {
    "pdf.use14corefonts": True,        # PDF: Helvetica as text, nothing embedded (as the EPS)
    "svg.fonttype": "none",            # SVG: text as text
}


def save_eps_for_illustrator(fig, path):
    """Writes fig to path in the format of its extension: .eps for Adobe Illustrator (below),
    .pdf and .svg with the text as text, .png at PNG_DPI on white."""
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext in ("png", "pdf", "svg"):
        tmp = path + ".tmp"
        with matplotlib.rc_context(dict(EPS_RC, **FIGURE_RC)), warnings.catch_warnings():
            warnings.simplefilter("ignore")      # PNG without Helvetica installed: a similar font
            fm_log = logging.getLogger("matplotlib.font_manager")
            level = fm_log.level
            fm_log.setLevel(logging.ERROR)
            try:
                fig.savefig(tmp, format=ext, dpi=PNG_DPI if ext == "png" else None, facecolor="white")
            finally:
                fm_log.setLevel(level)
        os.replace(tmp, path)
        return
    tmp = path + ".tmp"
    fig.savefig(tmp, format="eps")
    with open(tmp, encoding="latin-1") as fh:
        ps = fh.read()
    with open(tmp, "w", encoding="latin-1") as fh:
        fh.write(eps_for_illustrator(ps))
    os.replace(tmp, path)


def write_buildup_eps(path, a, aspect=None):
    """The build-up as shown (data, fitted curves, the FID phase if shown, OFF on its own axis
    or normalized, linear or log D1), for Adobe Illustrator as write_profile_eps: Helvetica
    text, one path per curve and per marker, nothing clipped; EPS_WIDTH wide."""
    from matplotlib.backends.backend_ps import FigureCanvasPS
    if not buildup_series(a["results"]):
        raise ValueError("no record with a value yet")
    pts = [r for r in a["results"] if r["d1"] is not None and r["fid"] and r["fid"]["phase_rel"] is not None]
    with_ph = a["show_fid_phase"] and bool(pts)
    with matplotlib.rc_context(EPS_RC):
        h = min(5.0, max(2.0, EPS_WIDTH * aspect)) if aspect else (4.4 if with_ph else 3.2)
        fig = Figure(figsize=(EPS_WIDTH, h))
        FigureCanvasPS(fig)
        if with_ph:
            gs = fig.add_gridspec(2, 1, height_ratios=[2.6, 1])
            ax1 = fig.add_subplot(gs[0, 0])
            ax3 = fig.add_subplot(gs[1, 0], sharex=ax1)
        else:
            ax1, ax3 = fig.add_subplot(111), None
        ax1b = ax1.twinx()
        lines, sep, view, scales = plot_buildup(ax1, ax1b, a, ascii_only=True, ms=4)
        if not sep:
            fig.delaxes(ax1b)
        buildup_ylabels(ax1, ax1b, a, view, sep, ascii_only=True)
        lines.append(ax1.axhline(0.0, color="0.6", lw=0.6, zorder=0))
        h_, l_ = ax1.get_legend_handles_labels()
        if sep:
            h2, l2 = ax1b.get_legend_handles_labels()
            h_, l_ = h_ + h2, l_ + l2
        ax1.legend(h_, l_, fontsize=8, frameon=False, loc="best")
        buildup_xlim(ax1, a, view)
        if ax3 is not None:
            count = {"ON": 0, "OFF": 0}
            for key in buildup_series(a["results"]):
                col, mk, mfc = buildup_style(key[0], count[key[0]])
                count[key[0]] += 1
                pp = sorted([r for r in pts if (r["kind"], r["set"]) == key], key=lambda q: q["d1"])
                if pp:
                    lines += ax3.plot([r["d1"] for r in pp], [r["fid"]["phase_rel"] for r in pp], ls="none",
                                      marker=mk, color=col, mfc=mfc, ms=3)
            lines.append(ax3.axhline(0.0, color="0.6", lw=0.6, zorder=0))
            ax3.set_ylabel("FID phase (deg)")
            ax3.set_xlabel(D1_LABEL)
            ax1.tick_params(labelbottom=False)
        else:
            ax1.set_xlabel(D1_LABEL)
        for ln in lines:
            ln.set_clip_on(False)
        fig.tight_layout()
        save_eps_for_illustrator(fig, path)


def relayout(fig, bottom=0.0, top=1.0):
    """tight_layout from the default margins, so that a redraw (or a resized window) is laid
    out exactly as a new figure is."""
    fig.subplots_adjust(**dict((k, matplotlib.rcParams["figure.subplot." + k])
                               for k in ("left", "right", "bottom", "top", "wspace", "hspace")))
    with warnings.catch_warnings():          # axes too small for the labels: keep what fits
        warnings.simplefilter("ignore")
        fig.tight_layout(rect=(0, bottom, 1, top))


def reopen_command(runpath, args):
    """Terminal command that opens this viewer on this run file again."""
    exe = sys.executable or "python3"
    short = os.path.basename(exe)
    found = shutil.which(short)
    if found and os.path.realpath(found) == os.path.realpath(exe):
        exe = short             # e.g. 'python3' instead of '/usr/bin/python3'
    words = [exe, os.path.abspath(__file__), runpath]
    if args.ppm is not None:
        words += ["--ppm", "%g" % args.ppm]
    if args.width is not None:
        words += ["--width", "%g" % args.width]
    if args.mode is not None:
        words += ["--mode", args.mode]
    if getattr(args, "csv", False):
        words.append("--csv")
    if getattr(args, "monitor_dir", None):
        words += ["--monitor-dir", args.monitor_dir]
    return " ".join(shlex.quote(w) for w in words)


def signature(runpath, a):
    """Changes whenever the run file, the phase settings or any spectrum changes."""
    sig = [os.path.getmtime(runpath), phase_key(a["phase"]), a.get("onoff_sig")]
    for r in a["results"]:
        sig.append((r["expno"], r["value"], r["integral"], r["note"], r["files"],
                    None if r["fid"] is None else (r["fid"]["phase_rel"], r["fid"]["mean"])))
    return tuple(sig)


def update_outputs(p, a, runpath, png, tsv, analyzer=None, args=None):
    """Draws, writes the PNG and the TSV, and with --csv the CSV."""
    draw(p, a, runpath)
    p.fig.savefig(png, dpi=110)
    write_tsv(tsv, a)
    if analyzer is not None and getattr(args, "csv", False):
        analyzer.write_csv(csv_path(runpath), a)


# --------------------------------------------------------------------------
# Without a window
# --------------------------------------------------------------------------
def run_files_only(runpath, args, analyzer, reopen, png, tsv):
    p = Panels(reopen)
    FigureCanvasAgg(p.fig)
    last = None
    while True:
        a = None
        try:
            analyzer.load_phase()
            a = analyzer.run(force_fid=getattr(args, "csv", False))
            sig = signature(runpath, a)
            if sig != last:
                update_outputs(p, a, runpath, png, tsv, analyzer, args)
                last = sig
        except Exception as ex:  # keep going through a transient read error
            print("[%s] update failed: %s" % (time.strftime("%H:%M:%S"), ex))
            sys.stdout.flush()
        if args.once or (a is not None and a["ended"] is not None):
            break
        time.sleep(args.interval)


# --------------------------------------------------------------------------
# Window
# --------------------------------------------------------------------------
def record_label(r, multi):
    s = "%d   " % r["expno"]
    if multi:
        s += "set %d   " % r["set"]
    if r.get("t") is not None:
        s += "reference" if r["kind"] == "ON" else "t %.0f s" % r["t"]
    elif r.get("d1") is not None:
        s += "%s  D1 %g s" % (r["kind"], r["d1"])
    elif r["kind"] == "ON" and r.get("volt") is not None:
        s += "ON %.3f V" % r["volt"]
    elif r["kind"] == "ON" and r.get("label") == "cw":
        s += "CW %.3f GHz" % r["freq"] if r["freq"] is not None else "CW"
    elif r["kind"] == "ON" and r.get("width") is not None and r.get("ctime") is not None:
        s += "chirp %g MHz %g us" % (r["width"], r["ctime"])
    elif r["kind"] == "ON" and r["freq"] is not None:
        s += "ON %.3f GHz" % r["freq"]
    else:
        s += "%s %s" % (r["kind"], r["label"])
    return s


HINT_FG = "#666666"       # hints next to controls
ERROR_FG = "#8a1c1c"
OK_FG = "#1e6b33"
PENDING_FG = "#b9770e"
MODE_HELP = {
    "extreme": "largest |value| in the window, sign kept",
    "max": "largest value in the window",
    "sum": "sum of the points in the window",
    FID_MODE: "start of the raw FID (no window)",
}
# Size and position of the last window closed, and the share of the width for the profile
WINDOW_FILE = os.path.join(os.path.expanduser("~"), ".config", "fs_plot", "window.txt")
DEFAULT_SIZE = "1270x740"
PROFILE_FRACTION = 0.55
STATE_COLORS = {"running": "#d0021b", "stale": "#d68910", "complete": "#7f8c8d", "stopped": "#c0392b"}


def load_window_state():
    """Saved by the last viewer window that was closed: geometry (or None), the share of
    the width for the profile, and whether the spectrum side was shown."""
    st = {"geometry": None, "profile_fraction": PROFILE_FRACTION, "spectrum": True}
    try:
        with open(WINDOW_FILE) as fh:
            for line in fh:
                m = re.match(r"(\w+)\s*=\s*(\S+)$", line.strip())
                if not m:
                    continue
                k, v = m.groups()
                if k == "geometry" and re.match(r"^\d+x\d+\+-?\d+\+-?\d+$", v):
                    st["geometry"] = v
                elif k == "profile_fraction":
                    st["profile_fraction"] = min(0.85, max(0.15, float(v)))
                elif k == "spectrum":
                    st["spectrum"] = v != "0"
    except Exception:
        pass
    return st


def save_window_state(geometry, frac, spectrum):
    try:
        d = os.path.dirname(WINDOW_FILE)
        if not os.path.isdir(d):
            os.makedirs(d)
        tmp = WINDOW_FILE + ".tmp"
        with open(tmp, "w") as fh:
            fh.write("# size and position of the last dnp_viewer.py window that was closed\n"
                     "geometry = %s\nprofile_fraction = %.3f\nspectrum = %d\n"
                     % (geometry, frac, 1 if spectrum else 0))
        os.replace(tmp, WINDOW_FILE)
    except Exception as ex:
        print("[%s] could not save the window position in %s: %s" % (time.strftime("%H:%M:%S"), WINDOW_FILE, ex))
        sys.stdout.flush()


class InfoPanel:
    """Rows 'key   value', the values wrapped to the width of the panel; warnings in red."""

    def __init__(self, parent, key_width=9):
        self.frame = ttk.Frame(parent)
        self.frame.columnconfigure(1, weight=1)
        self.key_width = key_width
        self.rows = []
        self.wrap = 300
        self.frame.bind("<Configure>", self.on_resize)

    def set(self, items):
        """items: [(key, text, warn)]."""
        while len(self.rows) < len(items):
            k = ttk.Label(self.frame, width=self.key_width, foreground=HINT_FG, anchor="nw")
            v = ttk.Label(self.frame, justify=tk.LEFT, anchor="nw", wraplength=self.wrap)
            self.rows.append((k, v))
        for i, (k, v) in enumerate(self.rows):
            if i < len(items):
                key, text, warn = items[i]
                k.configure(text=key, foreground=ERROR_FG if warn else HINT_FG)
                v.configure(text=text, foreground=ERROR_FG if warn else "#222222")
                k.grid(row=i, column=0, sticky="nw")
                v.grid(row=i, column=1, sticky="nw")
            else:
                k.grid_remove()
                v.grid_remove()

    def on_resize(self, event):
        wrap = max(150, event.width - self.key_width * 8 - 12)
        if abs(wrap - self.wrap) > 4:
            self.wrap = wrap
            for _, v in self.rows:
                v.configure(wraplength=wrap)


class MainWindow:
    """The profile on the left and the spectrum side on the right, with a draggable divider;
    the controls of the spectrum side in a strip along the bottom. 'Hide spectrum' leaves
    the profile alone across the window."""

    def __init__(self, runpath, args, analyzer, reopen, png, tsv):
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
        self.FigureCanvas, self.Toolbar = FigureCanvasTkAgg, NavigationToolbar2Tk
        self.runpath, self.args, self.analyzer = runpath, args, analyzer
        self.png, self.tsv = png, tsv
        self.last_sig = None
        self.last_a = None
        self.labels, self.expnos = [], []
        self.user_expno = None          # record chosen by the user; None: the latest
        self.after_id = None
        self.blink_id = None
        self.controls_shown = True
        self.spectrum_shown = True
        self.first_refresh = True
        self.seen_running = False       # the run was seen without its end line
        self.state = {"kind": "running", "title": "", "detail": ""}
        self.updated = None             # time of the last refresh
        self.blink_on = True

        try:
            rtype = read_run(runpath)[0].get("type")
        except Exception:
            rtype = None
        self.buildup, self.decay, self.powdep = rtype == "buildup", rtype == "decay", rtype == "powdep"
        self.chirp2d = rtype == "chirp2d"
        self.onoff = rtype == "onoff"
        self.curve = self.buildup or self.decay       # fitted curves instead of a profile
        self.err_modes = [k for k in ERROR_MODES if not (self.onoff and k == "repeats")]
        self.models = (list(DECAY_MODELS) if self.decay else list(POWDEP_MODELS) if self.powdep
                       else list(FIT_MODELS))
        self.root = tk.Tk()
        self.root.title("dnp_viewer - %s  |  %s" % (run_label(runpath), reopen))
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        saved = load_window_state()
        self.profile_frac = saved["profile_fraction"]
        self.root.geometry(self.checked_geometry(saved["geometry"]))
        bold = tkfont.nametofont("TkDefaultFont").copy()
        bold.configure(weight="bold")
        self.bold = bold

        # Top bar: reopen command | also plot | export | spectrum side; messages below it
        bar = ttk.Frame(self.root)
        bar.pack(side=tk.TOP, fill=tk.X, padx=4, pady=(4, 2))
        self.bar = bar
        ttk.Label(bar, text="Reopen:").pack(side=tk.LEFT, padx=(4, 4))
        self.reopen_entry = ttk.Entry(bar, width=12)     # grows with the window
        self.reopen_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.reopen_entry.insert(0, reopen)
        self.reopen_entry.configure(state="readonly")
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=2)
        self.int_var = tk.IntVar(value=0)
        self.fph_var = tk.IntVar(value=0)
        if self.chirp2d:                         # chirp grids: what the map shows, the width axis
            ttk.Label(bar, text="Map:").pack(side=tk.LEFT)
            self.chirp_combo = ttk.Combobox(bar, state="readonly", width=14, values=list(CHIRP_Z.values()))
            self.chirp_combo.pack(side=tk.LEFT, padx=(6, 0))
            self.chirp_combo.current(0)
            self.chirp_combo.bind("<<ComboboxSelected>>", self.on_chirp_display)
            self.logw_var = tk.IntVar(value=1)
            ttk.Checkbutton(bar, text="log width", variable=self.logw_var,
                            command=self.on_chirp_display).pack(side=tk.LEFT, padx=(8, 0))
        elif self.onoff:                         # on/off loops: what goes on the x axis
            ttk.Label(bar, text="x axis:").pack(side=tk.LEFT)
            self.x_keys = [ONOFF_DEFAULT_X]
            self.x_combo = ttk.Combobox(bar, state="readonly", width=22,
                                        values=[quantity_labels(ONOFF_DEFAULT_X)[1]])
            self.x_combo.pack(side=tk.LEFT, padx=(6, 0))
            self.x_combo.current(0)
            self.x_combo.bind("<<ComboboxSelected>>", self.on_onoff_x)
        else:
            ttk.Label(bar, text="Also plot:").pack(side=tk.LEFT)
        if not self.curve and not self.chirp2d and not self.onoff:  # build-ups, decays: no integral
            ttk.Checkbutton(bar, text="window integral", variable=self.int_var,
                            command=self.on_integral).pack(side=tk.LEFT, padx=(6, 0))
        if not self.chirp2d and not self.onoff:
            ttk.Checkbutton(bar, text="FID phase", variable=self.fph_var,
                            command=self.on_fid_phase).pack(side=tk.LEFT, padx=(10 if not self.curve else 6, 0))
        if self.curve:                           # fit model and axes of the build-up or decay
            ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=2)
            ttk.Label(bar, text="Fit:").pack(side=tk.LEFT)
            short = DECAY_SHORT if self.decay else FIT_SHORT
            self.fit_combo = ttk.Combobox(bar, state="readonly", width=10, values=[short[k] for k in self.models])
            self.fit_combo.pack(side=tk.LEFT, padx=(6, 0))
            self.fit_combo.current(0)
            self.fit_combo.bind("<<ComboboxSelected>>", self.on_fit_model)
            self.logd1_var = tk.IntVar(value=0)
            ttk.Checkbutton(bar, text="log t" if self.decay else "log D1", variable=self.logd1_var,
                            command=self.on_buildup_axes).pack(side=tk.LEFT, padx=(8, 0))
            self.norm_var = tk.IntVar(value=0)
            ttk.Checkbutton(bar, text="normalized", variable=self.norm_var,
                            command=self.on_buildup_axes).pack(side=tk.LEFT, padx=(8, 0))
        if self.powdep:                          # saturation fit and the power axis
            ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=2)
            ttk.Label(bar, text="Fit:").pack(side=tk.LEFT)
            self.fit_combo = ttk.Combobox(bar, state="readonly", width=10,
                                          values=[POWDEP_SHORT[k] for k in self.models])
            self.fit_combo.pack(side=tk.LEFT, padx=(6, 0))
            self.fit_combo.current(0)
            self.fit_combo.bind("<<ComboboxSelected>>", self.on_fit_model)
            self.sqrt_var = tk.IntVar(value=0)
            ttk.Checkbutton(bar, text="√P", variable=self.sqrt_var,
                            command=self.on_sqrt_power).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=2)
        ttk.Label(bar, text="Error bars:").pack(side=tk.LEFT)
        self.err_combo = ttk.Combobox(bar, state="readonly", width=10,
                                      values=[ERROR_MODES[k] for k in self.err_modes])
        self.err_combo.pack(side=tk.LEFT, padx=(6, 0))
        self.err_combo.current(0)
        self.err_combo.bind("<<ComboboxSelected>>", self.on_error_mode)
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=2)
        ttk.Label(bar, text="Export:").pack(side=tk.LEFT)
        self.fmt_combo = ttk.Combobox(bar, state="readonly", width=5, values=list(PLOT_FORMATS))
        self.fmt_combo.pack(side=tk.LEFT, padx=(6, 0))
        self.fmt_combo.current(0)
        ttk.Button(bar, text="Plot", width=5, command=self.save_eps).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(bar, text="CSV", width=5, command=self.export_csv).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=2)
        self.spec_btn = ttk.Button(bar, text="Hide spectrum", width=13, command=self.toggle_spectrum)
        self.spec_btn.pack(side=tk.LEFT, padx=(0, 2))
        self.msg = tk.StringVar(value="")
        self.msg_label = ttk.Label(self.root, textvariable=self.msg, foreground=ERROR_FG)
        self.msg_shown = False

        # Error bars: a row below the bar while they are shown
        er = ttk.Frame(self.root)
        self.errrow, self.errrow_shown = er, False
        self.err_text = ttk.Label(er, text="")
        self.err_text.pack(side=tk.LEFT, padx=(8, 8))
        self.noise_box = ttk.Frame(er)
        ttk.Label(self.noise_box, text="noise from").pack(side=tk.LEFT)
        self.noise_from = ttk.Entry(self.noise_box, width=7)
        self.noise_from.pack(side=tk.LEFT, padx=(4, 0))
        ttk.Label(self.noise_box, text="to").pack(side=tk.LEFT, padx=(4, 0))
        self.noise_to = ttk.Entry(self.noise_box, width=7)
        self.noise_to.pack(side=tk.LEFT, padx=(4, 0))
        ttk.Label(self.noise_box, text="ppm (empty: outside the intensity window, peaks excluded)",
                  foreground=HINT_FG).pack(side=tk.LEFT, padx=(4, 0))
        for e in (self.noise_from, self.noise_to):
            for ev in ("<Return>", "<KP_Enter>", "<FocusOut>"):
                e.bind(ev, lambda event: self.on_noise_region())
        self.fitsig_var = tk.IntVar(value=0)
        self.fitsig_cb = ttk.Checkbutton(er, text="weight the fits by 1/σ²", variable=self.fitsig_var,
                                         command=self.on_fit_sigma)

        # Decay runs: equilibrium level and flip angle, in a row below the bar
        if self.decay:
            dr = ttk.Frame(self.root)
            ttk.Label(dr, text="Decay fit:  S_eq").pack(side=tk.LEFT, padx=(8, 0))
            self.seq_entry = ttk.Entry(dr, width=10)
            self.seq_entry.pack(side=tk.LEFT, padx=(4, 0))
            ttk.Label(dr, text="(empty: fitted; a value fixes it, in the units of the plot)",
                      foreground=HINT_FG).pack(side=tk.LEFT, padx=(4, 0))
            ttk.Label(dr, text="flip angle").pack(side=tk.LEFT, padx=(16, 0))
            self.flip_entry = ttk.Entry(dr, width=6)
            self.flip_entry.pack(side=tk.LEFT, padx=(4, 0))
            self.flip_note = ttk.Label(dr, text="°", foreground=HINT_FG)
            self.flip_note.pack(side=tk.LEFT, padx=(2, 0))
            for e in (self.seq_entry, self.flip_entry):
                for ev in ("<Return>", "<KP_Enter>", "<FocusOut>"):
                    e.bind(ev, lambda event: self.on_decay_settings())
            dr.pack(side=tk.TOP, fill=tk.X, padx=4, pady=(0, 2), after=self.bar)

        # Bottom: the controls of the spectrum side (packed before the plots, so that they
        # keep their height when the window is made smaller)
        self.ctl = ttk.Frame(self.root)
        self.ctl.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(2, 6))
        # Middle: profile | spectrum side
        self.paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        self.paned.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        left, self.right = ttk.Frame(self.paned), ttk.Frame(self.paned)
        self.paned.add(left, weight=55)
        self.paned.add(self.right, weight=45)

        # Profile side: run status | information | profile
        st = ttk.Frame(left)
        st.pack(side=tk.TOP, fill=tk.X, padx=6, pady=(4, 0))
        self.status_row = st
        bg = ttk.Style().lookup("TFrame", "background") or "#d9d9d9"
        self.dot = tk.Canvas(st, width=14, height=14, highlightthickness=0, bg=bg)
        self.dot_item = self.dot.create_oval(2, 2, 12, 12, fill=STATE_COLORS["running"], outline="")
        self.dot.pack(side=tk.LEFT)
        self.dot_bg = bg
        # ABORT: shown only while this run is the one in progress on this computer
        self.abort_button = tk.Button(st, text="ABORT RUN", font=(bold.cget("family"), 11, "bold"),
                                      bg="#c0392b", fg="white", activebackground="#922b21",
                                      activeforeground="white", relief=tk.RAISED, bd=2, padx=10,
                                      command=self.on_abort)
        self.abort_state = None          # None, "waiting" (for dnp_core.py), "done"
        # End loop (on/off loops): the loop ends, complete, at the start of the next cycle
        self.endloop_button = tk.Button(st, text="End loop", font=(bold.cget("family"), 10, "bold"),
                                        bg="#1f5fa8", fg="white", activebackground="#174a85",
                                        activeforeground="white", relief=tk.RAISED, bd=2, padx=8,
                                        command=self.on_end_loop)
        ttk.Button(st, text="Refresh", width=8, command=self.manual_refresh).pack(side=tk.RIGHT)
        self.live_var = tk.IntVar(value=1)
        ttk.Checkbutton(st, text="Live (every %g s)" % self.args.interval, variable=self.live_var,
                        command=self.on_live).pack(side=tk.RIGHT, padx=(0, 6))
        self.state_title = ttk.Label(st, text="", font=bold)
        self.state_title.pack(side=tk.LEFT, padx=(6, 8))
        self.state_detail = ttk.Label(st, text="", justify=tk.LEFT)
        self.state_detail.pack(side=tk.LEFT, fill=tk.X, expand=True)
        st.bind("<Configure>", lambda e: self.wrap_state())
        self.info = InfoPanel(left)
        self.info.frame.pack(side=tk.TOP, fill=tk.X, padx=6, pady=(2, 0))

        self.p_png = Panels(reopen)          # plot.png, as without the window (not shown)
        FigureCanvasAgg(self.p_png.fig)
        self.p = Panels(None, with_right=False, figsize=(7.0, 4.0), compact=True)
        self.canvas = FigureCanvasTkAgg(self.p.fig, master=left)
        tbf = ttk.Frame(left)
        tbf.pack(side=tk.BOTTOM, fill=tk.X)
        self.toolbar = NavigationToolbar2Tk(self.canvas, tbf)
        self.toolbar.update()
        self.canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.canvas.mpl_connect("button_press_event", self.on_click)
        self.canvas.mpl_connect("resize_event", lambda e: self.p.fit_layout())

        self.spec = SpectrumPane(self, self.right, self.ctl)
        self.combo = self.spec.combo
        self.root.bind("<Prior>", lambda e: self.spectrum_shown and self.spec.step(-1))
        self.root.bind("<Next>", lambda e: self.spectrum_shown and self.spec.step(1))
        if not saved["spectrum"]:
            self.set_spectrum_shown(False)

    def checked_geometry(self, geo):
        """The saved geometry; only its size if its position is off the screen(s)."""
        if geo is None:
            return DEFAULT_SIZE
        m = re.match(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", geo)
        w, x, y = int(m.group(1)), int(m.group(3)), int(m.group(4))
        if -w + 100 < x < self.root.winfo_screenwidth() - 100 and -20 < y < self.root.winfo_screenheight() - 100:
            return geo
        return "%sx%s" % (m.group(1), m.group(2))

    # -- main loop ---------------------------------------------------------
    def run(self):
        self.after_id = self.root.after(10, self.refresh)
        self.root.after(150, self.place_divider)
        self.blink_id = self.root.after(600, self.blink)
        self.root.mainloop()

    def place_divider(self):
        if not self.spectrum_shown:
            return
        self.root.update_idletasks()
        w = self.paned.winfo_width()
        if w > 100:
            self.paned.sashpos(0, int(w * self.profile_frac))

    def remember_divider(self):
        if self.spectrum_shown:
            w = self.paned.winfo_width()
            if w > 100:
                self.profile_frac = min(0.85, max(0.15, self.paned.sashpos(0) / float(w)))

    def close(self):
        try:
            self.remember_divider()
            save_window_state(self.root.wm_geometry(), self.profile_frac, self.spectrum_shown)
        except Exception:
            pass
        for aid in (self.after_id, self.blink_id):
            if aid is not None:
                try:
                    self.root.after_cancel(aid)
                except Exception:
                    pass
        self.root.quit()
        self.root.destroy()

    def set_msg(self, text, error=True):
        """Shows text in the line below the bar (hidden while empty)."""
        self.msg.set(text)
        self.msg_label.configure(foreground=ERROR_FG if error else OK_FG)
        if text and not self.msg_shown:
            self.msg_label.pack(side=tk.TOP, anchor="w", padx=8, after=self.bar)
            self.msg_shown = True
        elif not text and self.msg_shown:
            self.msg_label.pack_forget()
            self.msg_shown = False

    # -- spectrum side and controls --------------------------------------------
    def toggle_spectrum(self):
        self.set_spectrum_shown(not self.spectrum_shown)

    def set_spectrum_shown(self, show):
        if show == self.spectrum_shown:
            return
        if show:
            self.paned.add(self.right, weight=45)
            if self.controls_shown:
                self.ctl.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(2, 6), before=self.paned)
            self.spec_btn.configure(text="Hide spectrum")
            self.spectrum_shown = True
            self.root.after(50, self.place_divider)
        else:
            self.remember_divider()
            self.paned.forget(self.right)
            self.ctl.pack_forget()
            self.spec_btn.configure(text="Show spectrum")
            self.spectrum_shown = False

    def toggle_controls(self):
        if self.controls_shown:
            self.ctl.pack_forget()
        elif self.spectrum_shown:
            self.ctl.pack(side=tk.BOTTOM, fill=tk.X, padx=8, pady=(2, 6), before=self.paned)
        self.controls_shown = not self.controls_shown
        self.spec.ctl_btn.configure(text="Hide controls" if self.controls_shown else "Show controls")

    # -- updates -------------------------------------------------------------
    def cancel_refresh(self):
        if self.after_id is not None:
            try:
                self.root.after_cancel(self.after_id)
            except Exception:
                pass
            self.after_id = None

    def on_live(self):
        self.cancel_refresh()
        if self.live_var.get():
            self.refresh()
        else:
            self.show_state()

    def manual_refresh(self):
        self.refresh(reschedule=False)

    def refresh(self, reschedule=True):
        try:
            phase_changed = self.analyzer.load_phase()
            a = self.analyzer.run(force_fid=getattr(self.args, "csv", False))
            self.last_a = a
            self.updated = time.time()
            sig = signature(self.runpath, a)
            if sig != self.last_sig:
                update_outputs(self.p_png, a, self.runpath, self.png, self.tsv, self.analyzer, self.args)
                layout = self.p.show_phase
                draw(self.p, a, self.runpath)
                if self.p.show_phase != layout:
                    self.toolbar.update()          # new axes: clear the zoom history
                self.canvas.draw_idle()
                rows = (buildup_info(a, self.runpath) if a["buildup"] else
                        decay_info(a, self.runpath) if a["decay"] else profile_info(a, self.runpath))
                if a.get("onoff"):
                    rows = [q for q in rows if q[0] in ("Run", "Measure") or
                            (q[0] == "Warning" and "(yet)" not in q[1])] + onoff_info_rows(a)
                if a["meta"].get("queued"):
                    rows = list(rows) + [("Queue", "started from the queue (queued %s)" % a["meta"]["queued"],
                                          False)]
                if a["meta"].get("queue_note"):
                    rows = list(rows) + [("Queue", a["meta"]["queue_note"], True)]
                self.info.set(rows)
                self.last_sig = sig
            self.update_records(a)
            self.int_var.set(1 if self.analyzer.phase.get("show_integral") else 0)
            self.fph_var.set(1 if self.analyzer.phase.get("show_fid_phase") else 0)
            ph = self.analyzer.phase
            em = ph.get("error_bars", "none")
            self.err_combo.current(self.err_modes.index(em if em in self.err_modes else "none"))
            self.fitsig_var.set(1 if ph.get("fit_sigma") else 0)
            focus = self.root.focus_get()
            for e, k in ((self.noise_from, "noise_from"), (self.noise_to, "noise_to")):
                if e is not focus:
                    e.delete(0, tk.END)
                    if ph.get(k) is not None:
                        e.insert(0, "%g" % ph[k])
            self.update_errrow()
            if self.curve:
                ph = self.analyzer.phase
                m = ph.get("fit_model", "mono")
                self.fit_combo.current(self.models.index(m if m in self.models else "mono"))
                if self.decay:
                    focus = self.root.focus_get()
                    for e, k in ((self.seq_entry, "s_eq"), (self.flip_entry, "flip_deg")):
                        if e is not focus:
                            e.delete(0, tk.END)
                            if ph.get(k) is not None:
                                e.insert(0, "%g" % ph[k])
                    self.flip_note.configure(text="° (empty: %s° from the run file)" % a["meta"].get("flip_deg", "5"))
                self.logd1_var.set(1 if ph.get("log_d1") else 0)
                self.norm_var.set(1 if ph.get("normalize") else 0)
            if self.powdep:
                ph = self.analyzer.phase
                self.fit_combo.current(self.models.index(powdep_model(ph.get("fit_model"))))
                self.sqrt_var.set(1 if ph.get("sqrt_power") else 0)
            if self.onoff:
                self.x_keys = [k for k, _, _ in a["x_choices"]]
                self.x_combo.configure(values=[short for _, _, short in a["x_choices"]])
                if a["onoff_x"] in self.x_keys:
                    self.x_combo.current(self.x_keys.index(a["onoff_x"]))
                else:
                    self.x_combo.set(quantity_labels(a["onoff_x"])[1])
            if self.chirp2d:
                ph = self.analyzer.phase
                self.chirp_combo.current(list(CHIRP_Z).index(a["chirp_z"]))
                self.logw_var.set(1 if ph.get("log_width", True) else 0)
            self.spec.sync(a, phase_changed == "proc", self.selected_row())
            # Live: off from the start for a run that has ended; off when the run ends
            if a["ended"] is None:
                self.seen_running = True
            elif self.live_var.get() and (self.first_refresh or self.seen_running):
                self.live_var.set(0)
                self.seen_running = False
                self.cancel_refresh()
                reschedule = False
            self.first_refresh = False
            self.show_state()
        except Exception as ex:  # keep the window alive through a transient read error
            print("[%s] update failed: %s" % (time.strftime("%H:%M:%S"), ex))
            sys.stdout.flush()
        if reschedule and self.live_var.get():
            self.cancel_refresh()
            self.after_id = self.root.after(int(self.args.interval * 1000), self.refresh)

    def show_state(self):
        """The status row: dot, title and detail of the run."""
        if self.last_a is None:
            return
        st = run_state(self.last_a)
        detail = st["detail"]
        if self.updated is not None:
            if st["kind"] in ("running", "stale") and not self.live_var.get():
                detail += " · Live is off: not updated since %s" % time.strftime("%H:%M:%S", time.localtime(self.updated))
            else:
                detail += " · updated %s" % time.strftime("%H:%M:%S", time.localtime(self.updated))
        qt = queue_text()
        if qt and (st["kind"] in ("running", "stale") or self.abort_state):
            detail += " · " + qt
        if self.abort_state == "waiting":
            detail = "ABORT sent: waiting for TopSpin to stop the run ... · " + detail
        self.state = st
        live = self.abort_state is None and st["kind"] in ("running", "stale") and active_here(self.runpath)
        if live and not self.abort_button.winfo_manager():
            self.abort_button.pack(side=tk.RIGHT, padx=(0, 12))
        elif not live and self.abort_state is None and self.abort_button.winfo_manager():
            self.abort_button.pack_forget()
        end_live = live and self.onoff and not self.end_requested()
        if end_live and not self.endloop_button.winfo_manager():
            self.endloop_button.pack(side=tk.RIGHT, padx=(0, 8))
        elif not end_live and self.endloop_button.winfo_manager():
            self.endloop_button.pack_forget()
        if self.onoff and live and self.end_requested():
            detail = ("End loop requested: the run ends when the cycle in progress has finished "
                      "(at once if it is waiting for the next cycle) · ") + detail
        color = STATE_COLORS[st["kind"]]
        self.state_title.configure(text=st["title"], foreground=color if st["kind"] != "complete" else "#222222")
        self.state_detail.configure(text=detail, foreground=ERROR_FG if st["kind"] == "stopped" else "#222222")
        self.dot.itemconfigure(self.dot_item, fill=color)
        self.wrap_state()

    # -- ABORT -----------------------------------------------------------------
    def on_abort(self):
        """First confirmation; then 'stop' to the AWG from here, and the abort request that
        dnp_core.py picks up within a second (it stops the acquisition in TopSpin, sends
        'stop' again, and writes the end line). The trash question follows once it has."""
        from tkinter import messagebox
        if self.abort_state is not None:
            return
        act = active_here(self.runpath)
        if not act:
            messagebox.showinfo("Nothing to abort", "This run is not in progress on this computer "
                                "(it has ended, or TopSpin has not reported for a while).", parent=self.root)
            self.show_state()
            return
        entries, paused, _ = queue_state()
        text = ("Abort the %s run '%s' now?\n\n"
                "The acquisition is stopped at once in TopSpin; the record being acquired is lost. "
                "The microwaves are switched off (AWG 'stop').\n\n"
                "Records already acquired are kept for now; the next question asks whether to "
                "move them to the trash." % (act.get("kind", ""), act.get("label", "")))
        if entries:
            text += ("\n\n%d queued run(s) will not start: the queue pauses until it is resumed with "
                     "'dnpq' in TopSpin." % len(entries))
        if not messagebox.askyesno("Abort the run?", text, icon="warning", default="no", parent=self.root):
            return
        if not active_here(self.runpath):           # ended while the question was open
            self.manual_refresh()
            return
        who = who_am_i()
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(self.runpath)), ABORT_NAME), "w") as fh:
                fh.write("by %s\n" % who)
        except OSError as ex:
            messagebox.showerror("Abort failed", "Could not write the abort request:\n%s\n\n"
                                 "Stop the run in TopSpin ('stop', then stop the script)." % ex,
                                 parent=self.root)
            return
        self.abort_state, self.abort_who, self.abort_t0 = "waiting", who, time.time()
        self.abort_awg = None
        self.abort_button.configure(state=tk.DISABLED, text="ABORTING ...")
        import threading

        def awg_stop():
            self.abort_awg = send_awg_stop()
        threading.Thread(target=awg_stop, daemon=True).start()
        self.show_state()
        self.root.after(500, self.abort_poll)

    def abort_poll(self):
        try:
            ended = read_run(self.runpath)[2]
        except Exception:
            ended = None
        if ended is not None and self.abort_awg is not None:
            self.abort_done(ended)
            return
        if time.time() - self.abort_t0 > ABORT_WAIT_S:
            from tkinter import messagebox
            self.abort_state = "done"
            self.abort_button.configure(text="ABORT sent")
            awg = self.abort_awg or (False, "no answer yet")
            messagebox.showerror(
                "TopSpin did not confirm",
                "The acquisition script did not confirm the abort within %d s.\n\n"
                "AWG 'stop' from the viewer: %s.\n\n"
                "Check TopSpin: if an acquisition is still running, type 'stop' there and stop the "
                "script. Nothing was moved to the trash." % (ABORT_WAIT_S, "sent" if awg[0] else
                                                               "FAILED (%s) - CHECK THE SOURCE" % awg[1]),
                parent=self.root)
            self.show_state()
            return
        self.root.after(500, self.abort_poll)

    def abort_done(self, ended):
        """The run has ended: offer to move its data to the trash."""
        from tkinter import messagebox
        self.abort_state = "done"
        self.abort_button.pack_forget()
        self.manual_refresh()
        awg_ok, awg_text = self.abort_awg
        plan = run_plan(self.runpath)
        awg_line = ("Microwaves: 'stop' sent." if awg_ok else
                    "Microwaves: the viewer's 'stop' FAILED (%s); TopSpin's script sends one too - "
                    "check the source." % awg_text)
        if plan is None:
            messagebox.showinfo("Run aborted", "The run is stopped (%s).\n%s" % (ended, awg_line),
                                parent=self.root)
            return
        run_dir = os.path.dirname(os.path.abspath(self.runpath))
        ds_root = os.path.dirname(os.path.dirname(run_dir))
        n_exist = len([e for e in range(plan[0], plan[1] + 1) if os.path.isdir(os.path.join(ds_root, str(e)))])
        purge = time.strftime("%Y-%m-%d", time.localtime(time.time() + TRASH_DAYS * 86400))
        if not messagebox.askyesno(
                "Move the data to the trash?",
                "The run is stopped.\n%s\n\n"
                "Move the data collected so far to the trash?\n\n"
                "  - the run folder %s\n"
                "  - expnos %d-%d of %s (%d exist)\n\n"
                "They go to %s/%s/ and are deleted for good after %d days (on or after %s). "
                "Until then they can be moved back.\n\n"
                "No keeps everything where it is."
                % (awg_line, os.path.basename(run_dir), plan[0], plan[1], ds_root, n_exist,
                   ds_root, TRASH_SUBDIR, TRASH_DAYS, purge),
                icon="warning", default="no", parent=self.root):
            return
        try:
            item, moved, purge = trash_run(self.runpath, plan[0], plan[1], self.abort_who)
        except Exception as ex:
            messagebox.showerror("Not moved", "The data could not be moved to the trash:\n%s\n\n"
                                 "Some of it may have been moved already; see %s/%s."
                                 % (ex, ds_root, TRASH_SUBDIR), parent=self.root)
            return
        messagebox.showinfo("Moved to the trash",
                            "Moved to the trash:\n%s\n(the run folder and %d expno(s)).\n\n"
                            "It will be deleted for good on or after %s.\n"
                            "README.txt in that folder says how to restore it.\n\n"
                            "This window closes now." % (item, len(moved), purge), parent=self.root)
        self.close()

    def wrap_state(self):
        """Wraps the detail of the status row to the room left by the other widgets."""
        st = self.status_row
        used = sum(w.winfo_reqwidth() for w in st.winfo_children() if w is not self.state_detail) + 40
        self.state_detail.configure(wraplength=max(150, st.winfo_width() - used))

    def blink(self):
        """The red dot blinks while the run is going and the window is live."""
        if self.state["kind"] == "running" and self.live_var.get():
            self.blink_on = not self.blink_on
            self.dot.itemconfigure(self.dot_item,
                                   fill=STATE_COLORS["running"] if self.blink_on else self.dot_bg)
        elif not self.blink_on:
            self.blink_on = True
            self.dot.itemconfigure(self.dot_item, fill=STATE_COLORS[self.state["kind"]])
        self.blink_id = self.root.after(600, self.blink)

    # -- record list --------------------------------------------------------
    def update_records(self, a):
        """The list holds the records with a spectrum; it shows the record chosen by the
        user, or the latest one while the spectrum side follows the latest record."""
        rows = [r for r in a["results"] if r["readable"]]
        labels = [record_label(r, a["multi_set"]) for r in rows]
        expnos = [r["expno"] for r in rows]
        if labels != self.labels:
            self.labels, self.expnos = labels, expnos
            self.combo["values"] = labels
        if not expnos:
            self.combo.configure(state="disabled")
            return
        self.combo.configure(state="readonly")
        want = self.user_expno if self.user_expno in expnos else expnos[-1]
        i = expnos.index(want)
        if self.combo.current() != i:
            self.combo.current(i)

    def selected_row(self):
        i = self.combo.current()
        if i < 0 or i >= len(self.expnos) or self.last_a is None:
            return None
        for r in self.last_a["results"]:
            if r["expno"] == self.expnos[i]:
                return r
        return None

    def show_record(self, expno):
        """Shows expno on the spectrum side (shown if hidden), which stops following the
        latest record. Returns False if the expno has no spectrum."""
        if expno not in self.expnos:
            return False
        self.user_expno = expno
        self.spec.follow_var.set(0)
        i = self.expnos.index(expno)
        if self.combo.current() != i:
            self.combo.current(i)
        r = self.selected_row()
        if r is None:
            return False
        self.set_spectrum_shown(True)
        self.spec.show(r)
        return True

    def on_select(self, event=None):
        r = self.selected_row()
        if r is not None:
            self.show_record(r["expno"])

    def on_click(self, event):
        """Left click near a point of the profile (or of the FID phase): shows that record."""
        a, p = self.last_a, self.p
        if a is None or event.button != 1 or getattr(self.toolbar, "mode", "") != "":
            return
        if a["buildup"]:
            return self.on_click_buildup(event)
        if a["decay"]:
            return self.on_click_decay(event)
        if a.get("chirp2d"):
            return self.on_click_chirp(event)
        if a["error_bars"] == "repeats" and event.inaxes in (p.ax1, p.ax1b):
            g, gi = profile_means(a)
            best, dmin = None, 30.0
            for groups, ax in ((g, p.ax1), (gi, p.ax1 if a["use_enh"] else p.ax1b)):
                for q in groups:
                    xp, yp = ax.transData.transform((q["x"], q["y"]))
                    d = math.hypot(xp - event.x, yp - event.y)
                    if d < dmin:
                        best, dmin = max(q["recs"], key=lambda r: r["expno"]), d
            if best is not None and not self.show_record(best["expno"]):
                self.set_msg("expno %d has no processed spectrum to show" % best["expno"])
            return
        if event.inaxes in (p.ax1, p.ax1b):
            targets = [(p.ax1, "y")]
            if a["show_integral"]:
                targets.append((p.ax1 if a["use_enh"] else p.ax1b, "yi"))
        elif p.ax3 is not None and event.inaxes is p.ax3:
            targets = [(p.ax3, "phase")]
        else:
            return
        best, dmin = None, 30.0                # pixels
        for r in a["results"]:
            if r["kind"] != "ON" or r.get("px") is None:
                continue
            for ax, key in targets:
                y = (r["fid"] or {}).get("phase_rel") if key == "phase" else r.get(key)
                if y is None:
                    continue
                xp, yp = ax.transData.transform((r["px"], y))
                d = math.hypot(xp - event.x, yp - event.y)
                if d < dmin:
                    best, dmin = r, d
        if best is not None and not self.show_record(best["expno"]):
            self.set_msg("expno %d has no processed spectrum to show" % best["expno"])

    # -- display settings and export -----------------------------------------
    def on_integral(self):
        self.set_msg(self.analyzer.set_display(show_integral=bool(self.int_var.get())))
        self.refresh(reschedule=False)

    def on_click_buildup(self, event):
        """Left click near a point of the build-up (or of the FID phase): shows that record."""
        a, p = self.last_a, self.p
        if event.inaxes not in (p.ax1, p.ax1b) and not (p.ax3 is not None and event.inaxes is p.ax3):
            return
        best, dmin = None, 30.0                # pixels
        if p.ax3 is not None and event.inaxes is p.ax3:
            for r in a["results"]:
                y = (r["fid"] or {}).get("phase_rel")
                if y is None or r["d1"] is None:
                    continue
                xp, yp = p.ax3.transData.transform((r["d1"], y))
                d = math.hypot(xp - event.x, yp - event.y)
                if d < dmin:
                    best, dmin = r, d
        else:
            view = buildup_view(a["results"], a["error_bars"])
            sep = len(set(k for k, s in view)) == 2 and not a["normalize"]
            for key, v in view.items():
                f = a["fits"].get(key)
                scale = 1.0
                if a["normalize"]:
                    if f is None or "error" in f or not f["determined"] or not f["s_inf"]:
                        continue
                    scale = 1.0 / f["s_inf"]
                ax = p.ax1b if sep and key[0] == "OFF" else p.ax1
                for x, y, rs in zip(v["x"], v["y"], v["recs"]):
                    xp, yp = ax.transData.transform((x, y * scale))
                    d = math.hypot(xp - event.x, yp - event.y)
                    if d < dmin:          # a mean of repeats: its latest record
                        best, dmin = max(rs, key=lambda q: q["expno"]), d
        if best is not None and not self.show_record(best["expno"]):
            self.set_msg("expno %d has no processed spectrum to show" % best["expno"])

    def update_errrow(self):
        """Shows the error-bar row (and its noise and fit-weight settings) while error bars are on."""
        ph = self.analyzer.phase
        em = ph.get("error_bars", "none")
        if em == "none":
            if self.errrow_shown:
                self.errrow.pack_forget()
                self.errrow_shown = False
            return
        if em == "noise":
            self.err_text.configure(text="±1σ from the noise floor of each record (FID(t0): of each fid):")
            self.noise_box.pack(side=tk.LEFT, after=self.err_text)
        else:
            self.err_text.configure(text="mean ± standard error over the records at the same %s "
                                         "(%s)" % (("time after the microwaves went off", "sets") if self.decay else
                                                    ("D1", "sets, or a repeated D1") if self.buildup else
                                                    ("frequency", "sets")))
            self.noise_box.pack_forget()
        if self.curve or self.powdep:
            self.fitsig_cb.pack(side=tk.LEFT, padx=(16, 0))
        if not self.errrow_shown:
            self.errrow.pack(side=tk.TOP, fill=tk.X, padx=4, pady=(0, 2), after=self.bar)
            self.errrow_shown = True

    def on_error_mode(self, event=None):
        mode = self.err_modes[max(0, self.err_combo.current())]
        self.set_msg(self.analyzer.set_display(error_bars=mode))
        self.update_errrow()
        self.refresh(reschedule=False)
        self.spec.redraw()

    def on_noise_region(self):
        vals = []
        for e in (self.noise_from, self.noise_to):
            t = e.get().strip()
            try:
                vals.append(float(t) if t else None)
            except ValueError:
                self.set_msg("noise region: '%s' is not a number (ppm)" % t)
                return
        if (vals[0] is None) != (vals[1] is None):
            self.set_msg("noise region: give both ends (ppm), or leave both empty for the automatic region")
            return
        if vals[0] is not None and vals[0] == vals[1]:
            self.set_msg("noise region: the two ends are the same")
            return
        ph = self.analyzer.phase
        if (ph.get("noise_from"), ph.get("noise_to")) == tuple(vals):
            return
        self.set_msg(self.analyzer.set_display(noise_from=vals[0], noise_to=vals[1]))
        self.refresh(reschedule=False)
        self.spec.redraw()

    def on_fit_sigma(self):
        self.set_msg(self.analyzer.set_display(fit_sigma=bool(self.fitsig_var.get())))
        self.refresh(reschedule=False)

    def on_click_decay(self, event):
        """Left click near a point of the decay (or of the FID phase): shows that record."""
        a, p = self.last_a, self.p
        best, dmin = None, 30.0
        if p.ax3 is not None and event.inaxes is p.ax3:
            for r in a["results"]:
                y = (r["fid"] or {}).get("phase_rel")
                if y is None or r.get("t") is None:
                    continue
                xp, yp = p.ax3.transData.transform((max(decay_t(r), 1e-9), y))
                d = math.hypot(xp - event.x, yp - event.y)
                if d < dmin:
                    best, dmin = r, d
        elif event.inaxes is p.ax1:
            view = decay_view(a["results"], a["error_bars"])
            xs = [x for v in view.values() for x in v["x"] if x > 0]
            x0 = (min(xs) / 3.0) if (a["log_d1"] and xs) else 0.0     # as in plot_decay
            for key, v in view.items():
                f = a["fits"].get(key)
                scale = 1.0
                if a["normalize"]:
                    if f is None or "error" in f or not f["determined"] or not f["s0"]:
                        continue
                    scale = 1.0 / f["s0"]
                for x, y, ref, rs in zip(v["x"], v["y"], v["ref"], v["recs"]):
                    xp, yp = p.ax1.transData.transform((x0 if ref else x, y * scale))
                    d = math.hypot(xp - event.x, yp - event.y)
                    if d < dmin:
                        best, dmin = max(rs, key=lambda q: q["expno"]), d
        if best is not None and not self.show_record(best["expno"]):
            self.set_msg("expno %d has no processed spectrum to show" % best["expno"])

    def on_decay_settings(self):
        """S_eq (fixed, or empty: fitted) and the flip angle (empty: from the run file)."""
        vals = {}
        for e, k in ((self.seq_entry, "s_eq"), (self.flip_entry, "flip_deg")):
            t = e.get().strip()
            try:
                vals[k] = float(t) if t else None
            except ValueError:
                self.set_msg("%s: '%s' is not a number" % ("S_eq" if k == "s_eq" else "flip angle", t))
                return
        if vals["flip_deg"] is not None and not 0 < vals["flip_deg"] < 180:
            self.set_msg("flip angle: between 0 and 180 degrees")
            return
        ph = self.analyzer.phase
        if all(ph.get(k) == v for k, v in vals.items()):
            return
        self.set_msg(self.analyzer.set_display(**vals))
        self.refresh(reschedule=False)

    def on_fit_model(self, event=None):
        model = self.models[max(0, self.fit_combo.current())]
        self.set_msg(self.analyzer.set_display(fit_model=model))
        self.refresh(reschedule=False)

    def on_buildup_axes(self):
        self.set_msg(self.analyzer.set_display(log_d1=bool(self.logd1_var.get()),
                                               normalize=bool(self.norm_var.get())))
        self.refresh(reschedule=False)

    def on_chirp_display(self, event=None):
        self.set_msg(self.analyzer.set_display(chirp_z=list(CHIRP_Z)[max(0, self.chirp_combo.current())],
                                               log_width=bool(self.logw_var.get())))
        self.refresh(reschedule=False)

    def on_click_chirp(self, event):
        """Left click in a cell of the chirp map: shows the latest record of that cell."""
        a = self.last_a
        if event.inaxes is not self.p.ax1 or event.xdata is None or event.ydata is None:
            return
        self.set_msg("")
        ws, ts = chirp_grid(a["meta"], a["results"])
        if not ws or not ts:
            return
        logw = a["log_width"] and min(ws) > 0
        xe, ye = chirp_edges(ws, logw), chirp_edges(ts, True)
        j = int(np.searchsorted(xe, event.xdata)) - 1
        i = int(np.searchsorted(ye, event.ydata)) - 1
        if not (0 <= i < len(ts) and 0 <= j < len(ws)):
            return
        rs = [r for r in a["results"] if r["kind"] == "ON" and r.get("label") == "chirp" and r.get("width")
              and r.get("ctime") and grid_index(ws, r["width"]) == j and grid_index(ts, r["ctime"]) == i]
        if not rs:
            self.set_msg("%g MHz, %g µs: not measured yet" % (ws[j], ts[i]))
            return
        best = max(rs, key=lambda q: q["expno"])
        if not self.show_record(best["expno"]):
            self.set_msg("expno %d has no processed spectrum to show" % best["expno"])

    def on_onoff_x(self, event=None):
        k = self.x_combo.current()
        if 0 <= k < len(self.x_keys):
            self.set_msg(self.analyzer.set_display(onoff_x=self.x_keys[k]))
            self.refresh(reschedule=False)

    def end_requested(self):
        return os.path.exists(os.path.join(os.path.dirname(os.path.abspath(self.runpath)), END_LOOP_NAME))

    def on_end_loop(self):
        """Asks, then writes end_loop.request: dnp_core.py ends the loop, complete, before the
        next cycle (the cycle in progress is finished first)."""
        from tkinter import messagebox
        act = active_here(self.runpath)
        if not act:
            messagebox.showinfo("Not running", "This loop is not in progress on this computer.", parent=self.root)
            self.show_state()
            return
        entries, paused, _ = queue_state()
        text = ("End the on/off loop '%s'?\n\n"
                "The cycle in progress is finished; no further cycle is started. The run then ends as "
                "complete (it is not aborted), and its data stay where they are.%s"
                % (act.get("label", ""), ("\n\nThe %d queued run(s) start after it%s." % (
                    len(entries), " once the queue is resumed" if paused else "")) if entries else ""))
        if not messagebox.askyesno("End the loop?", text, default="no", parent=self.root):
            return
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(self.runpath)), END_LOOP_NAME), "w") as fh:
                fh.write("by %s\n" % who_am_i())
        except OSError as ex:
            messagebox.showerror("Not ended", "Could not write the request:\n%s" % ex, parent=self.root)
            return
        self.show_state()

    def on_sqrt_power(self):
        self.set_msg(self.analyzer.set_display(sqrt_power=bool(self.sqrt_var.get())))
        self.refresh(reschedule=False)

    def on_fid_phase(self):
        self.set_msg(self.analyzer.set_display(show_fid_phase=bool(self.fph_var.get())))
        self.refresh(reschedule=False)

    def save_eps(self):
        """'Export: <format> Plot': the plot alone in the chosen format, next to run.txt and in
        EXPORT_DIR as <run id>.<ext>."""
        fmt = self.fmt_combo.get() or PLOT_FORMATS[0]
        path = plot_path(self.runpath, "decay" if self.decay else "powdep" if self.powdep else
                         "chirp2d" if self.chirp2d else "onoff" if self.onoff else self.buildup, fmt)
        w = self.canvas.get_tk_widget()
        aspect = w.winfo_height() / float(max(1, w.winfo_width()))
        try:
            write_profile_eps(path, self.last_a, aspect)
        except Exception as ex:
            return self.set_msg("Could not write %s: %s" % (path, ex))
        self.report_export(path, "the %s as shown%s" % (
            "chirp map" if self.chirp2d else "enhancement" if self.onoff else "decay" if self.decay
            else "build-up" if self.buildup else "power dependence" if self.powdep else "profile",
            ", for Adobe Illustrator" if fmt == "EPS" else ""))

    def report_export(self, path, what):
        """Copies path to EXPORT_DIR and says where both are."""
        try:
            dest = export_copy(path, self.runpath)
        except Exception as ex:
            return self.set_msg("Wrote %s (%s), but could not copy it to %s: %s"
                                % (path, what, EXPORT_DIR, ex))
        self.set_msg("Wrote %s (%s); copy: %s" % (os.path.basename(path), what, dest), error=False)

    def export_csv(self):
        path = csv_path(self.runpath)
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            a = self.analyzer.run(force_fid=True)
            self.analyzer.write_csv(path, a)
        except Exception as ex:
            return self.set_msg("Could not write %s: %s" % (path, ex))
        finally:
            self.root.configure(cursor="")
        self.report_export(path, "%d records" % len(a["results"]))

    # -- phase ----------------------------------------------------------------
    def apply_phase(self, ph):
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            err = self.analyzer.set_phase(ph)
            self.set_msg(err)
            if err:
                print("[%s] %s" % (time.strftime("%H:%M:%S"), err))
                sys.stdout.flush()
            self.refresh(reschedule=False)
        finally:
            try:
                self.root.configure(cursor="")
            except Exception:
                pass


class SpectrumPane:
    """One record with the trial settings: phase or magnitude, baseline, and the intensity
    measure, or the start of its FID. 'Apply to all records' makes the settings the
    viewer's. The pane shows the latest record while 'Follow latest' is ticked."""

    def __init__(self, main, parent, ctl):
        self.main = main
        self.row = None
        self.spec = None
        self.note = ""
        self.what = ""
        self.span = None            # shading of the trial window
        self.nspan = None           # shading of the noise region (error bars)
        self.drag = None            # right-button drag: [x0, x1, patch]
        self.fid_shown = False      # the FID(t0) row is packed
        self.trial = None           # from the applied settings at the first refresh
        self.drawn = None           # what the axes show: "spectrum", "fid" or None

        self.fig = Figure(figsize=(5.6, 4.4))
        self.ax = self.fig.add_subplot(111)
        self.canvas = main.FigureCanvas(self.fig, master=parent)

        def bind_entry(entry, fn):
            for ev in ("<Return>", "<KP_Enter>", "<FocusOut>"):
                entry.bind(ev, lambda e: fn())

        # Top: record list, navigation and following; then what the record shows
        nav = ttk.Frame(parent)
        nav.pack(side=tk.TOP, fill=tk.X, padx=4, pady=(4, 0))
        self.follow_var = tk.IntVar(value=1)            # packed first: kept when the pane is narrow
        ttk.Checkbutton(nav, text="Follow latest", variable=self.follow_var,
                        command=self.on_follow).pack(side=tk.RIGHT, padx=(6, 2))
        ttk.Label(nav, text="Record").pack(side=tk.LEFT, padx=(2, 4))
        self.combo = ttk.Combobox(nav, state="disabled", width=20)
        self.combo.pack(side=tk.LEFT)
        self.combo.bind("<<ComboboxSelected>>", main.on_select)
        self.prev_btn = ttk.Button(nav, text="< Prev", width=6, command=lambda: self.step(-1))
        self.prev_btn.pack(side=tk.LEFT, padx=(6, 0))
        self.next_btn = ttk.Button(nav, text="Next >", width=6, command=lambda: self.step(1))
        self.next_btn.pack(side=tk.LEFT, padx=(2, 0))
        self.pos_var = tk.StringVar(value="")
        ttk.Label(nav, textvariable=self.pos_var, foreground=HINT_FG).pack(side=tk.LEFT, padx=(6, 0))
        self.info = InfoPanel(parent, key_width=8)
        self.info.frame.pack(side=tk.TOP, fill=tk.X, padx=6, pady=(2, 0))

        # Below the plot: the view switch, at the right of the zoom toolbar
        tbf = ttk.Frame(parent)
        tbf.pack(side=tk.BOTTOM, fill=tk.X)
        self.ctl_btn = ttk.Button(tbf, text="Hide controls", width=13, command=main.toggle_controls)
        self.ctl_btn.pack(side=tk.RIGHT, padx=(6, 4))
        self.view_var = tk.StringVar(value="spectrum")
        ttk.Radiobutton(tbf, text="FID start", value="fid", variable=self.view_var,
                        command=self.on_view).pack(side=tk.RIGHT, padx=(0, 6))
        ttk.Radiobutton(tbf, text="Spectrum", value="spectrum", variable=self.view_var,
                        command=self.on_view).pack(side=tk.RIGHT, padx=(0, 4))
        ttk.Label(tbf, text="Show:").pack(side=tk.RIGHT, padx=(8, 4))
        self.toolbar = main.Toolbar(self.canvas, tbf)
        self.toolbar.update()
        self.canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.canvas.mpl_connect("button_press_event", self.on_press)
        self.canvas.mpl_connect("motion_notify_event", self.on_motion)
        self.canvas.mpl_connect("button_release_event", self.on_release)
        self.canvas.mpl_connect("resize_event", lambda e: relayout(self.fig))
        self.ax.text(0.5, 0.5, "waiting for the first spectrum", transform=self.ax.transAxes,
                     ha="center", va="center", color="0.4")

        # Controls strip, left: phase
        self.ph_frame = ttk.LabelFrame(ctl, text=" Phase ")
        self.ph_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.scales, self.entries = {}, {}
        for row, (name, rng) in enumerate((("ph0", PH0_RANGE), ("ph1", PH1_RANGE))):
            ttk.Label(self.ph_frame, text="%s (deg)" % name.upper()).grid(row=row, column=0, sticky="w",
                                                                           padx=(6, 4))
            sc = tk.Scale(self.ph_frame, from_=-rng, to=rng, resolution=0.1, orient=tk.HORIZONTAL,
                          length=300, showvalue=0,
                          command=lambda v, n=name: self.on_scale(n, v))
            sc.grid(row=row, column=1, sticky="we", padx=4)
            en = ttk.Entry(self.ph_frame, width=8)
            en.grid(row=row, column=2, sticky="w", padx=(0, 6))
            bind_entry(en, lambda n=name: self.on_entry(n))
            self.scales[name], self.entries[name] = sc, en
        ttk.Label(self.ph_frame, text="Pivot (ppm)").grid(row=2, column=0, sticky="w", padx=(6, 4))
        pv = ttk.Frame(self.ph_frame)
        pv.grid(row=2, column=1, columnspan=2, sticky="w", padx=4)
        self.pivot_entry = ttk.Entry(pv, width=8)
        self.pivot_entry.pack(side=tk.LEFT)
        bind_entry(self.pivot_entry, self.on_pivot_entry)
        ttk.Label(pv, text="or left-click in the spectrum", foreground=HINT_FG).pack(side=tk.LEFT, padx=6)
        mf = ttk.Frame(self.ph_frame)
        mf.grid(row=3, column=0, columnspan=3, sticky="w", padx=6, pady=(4, 6))
        self.zero_btn = ttk.Button(mf, text="Zero phase", command=self.zero)
        self.zero_btn.pack(side=tk.LEFT)
        self.mag_var = tk.IntVar(value=0)
        self.mag_cb = ttk.Checkbutton(mf, text="Magnitude |1r + i*1i| instead (no phase)",
                                      variable=self.mag_var, command=self.on_magnitude)
        self.mag_cb.pack(side=tk.LEFT, padx=(12, 0))
        self.ph_frame.columnconfigure(1, weight=1)

        # Controls strip, right: intensity of each record, then baseline
        right = ttk.Frame(ctl)
        right.grid(row=0, column=1, sticky="nsew")
        itf = ttk.LabelFrame(right, text=" Intensity of each record ")
        itf.pack(side=tk.TOP, fill=tk.X)
        mrow = ttk.Frame(itf)
        mrow.pack(side=tk.TOP, fill=tk.X, padx=6, pady=(2, 0))
        self.mode_row = mrow
        ttk.Label(mrow, text="Mode").pack(side=tk.LEFT)
        self.mode_box = ttk.Combobox(mrow, values=list(MODES), width=8, state="readonly")
        self.mode_box.pack(side=tk.LEFT, padx=4)
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.on_mode())
        self.mode_help = tk.StringVar(value="")
        ttk.Label(mrow, textvariable=self.mode_help, foreground=HINT_FG).pack(side=tk.LEFT, padx=(4, 0))
        # FID(t0) settings: packed below the mode only while the mode is FID(t0)
        self.fid_row = ttk.Frame(itf)
        ttk.Label(self.fid_row, text="N").pack(side=tk.LEFT)
        self.fidn_box = tk.Spinbox(self.fid_row, from_=1, to=FID_HEAD, width=4, command=self.on_fid_n)
        self.fidn_box.pack(side=tk.LEFT, padx=4)
        bind_entry(self.fidn_box, self.on_fid_n)
        ttk.Label(self.fid_row, text="points from g = ceil(GRPDLY)").pack(side=tk.LEFT)
        self.fidfit_var = tk.IntVar(value=0)
        ttk.Checkbutton(self.fid_row, text="linear fit, at t = GRPDLY", variable=self.fidfit_var,
                        command=self.on_fid_fit).pack(side=tk.LEFT, padx=(12, 0))
        wr = ttk.Frame(itf)
        wr.pack(side=tk.TOP, fill=tk.X, padx=6, pady=(4, 0))
        ttk.Label(wr, text="Window centre").pack(side=tk.LEFT)
        self.c_entry = ttk.Entry(wr, width=8)
        self.c_entry.pack(side=tk.LEFT, padx=4)
        bind_entry(self.c_entry, self.on_window_entry)
        ttk.Label(wr, text="width").pack(side=tk.LEFT, padx=(6, 0))
        self.w_entry = ttk.Entry(wr, width=8)
        self.w_entry.pack(side=tk.LEFT, padx=4)
        bind_entry(self.w_entry, self.on_window_entry)
        ttk.Label(wr, text="ppm").pack(side=tk.LEFT)
        self.whole_var = tk.IntVar(value=0)
        self.whole_cb = ttk.Checkbutton(wr, text="whole spectrum", variable=self.whole_var,
                                        command=self.on_whole)
        self.whole_cb.pack(side=tk.LEFT, padx=(10, 0))
        self.win_hint = ttk.Label(itf, text="", foreground=HINT_FG)
        self.win_hint.pack(side=tk.TOP, anchor="w", padx=6, pady=(0, 4))
        self.bl_frame = ttk.LabelFrame(right, text=" Baseline ")
        self.bl_frame.pack(side=tk.TOP, fill=tk.X, pady=(6, 0))
        brow = ttk.Frame(self.bl_frame)
        brow.pack(side=tk.TOP, fill=tk.X, padx=6, pady=(2, 4))
        self.bl_var = tk.IntVar(value=0)
        self.bl_cb = ttk.Checkbutton(brow, text="Subtract a polynomial of order", variable=self.bl_var,
                                     command=self.on_baseline)
        self.bl_cb.pack(side=tk.LEFT)
        self.order_box = tk.Spinbox(brow, from_=0, to=8, width=3, command=self.on_order)
        self.order_box.pack(side=tk.LEFT, padx=4)
        bind_entry(self.order_box, self.on_order)
        ttk.Label(brow, text="(fitted outside the window)", foreground=HINT_FG).pack(side=tk.LEFT)

        # Controls strip, bottom: buttons, then status
        btns = ttk.Frame(ctl)
        btns.grid(row=1, column=0, columnspan=2, sticky="we", pady=(6, 2))
        ttk.Button(btns, text="Revert to applied", command=self.revert).pack(side=tk.LEFT)
        ttk.Button(btns, text="Fit y-axis", command=self.fit_y).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Apply to all records", command=self.apply).pack(side=tk.RIGHT)
        self.pending = tk.StringVar(value="")
        ttk.Label(btns, textvariable=self.pending, foreground=PENDING_FG).pack(side=tk.RIGHT, padx=8)
        self.status = tk.StringVar(value="")
        ttk.Label(ctl, textvariable=self.status, foreground="#333333", justify=tk.LEFT,
                  wraplength=1200).grid(row=2, column=0, columnspan=2, sticky="w")
        ctl.columnconfigure(0, weight=1)

    # -- settings ------------------------------------------------------------
    def applied_trial(self):
        """The applied settings, with the window the main window uses now."""
        a = self.main.last_a
        ph = dict(self.main.analyzer.phase)
        ph.update(win_set=True, center=a["center"], width=a["width"], mode=a["mode"])
        return ph

    def normalised(self, ph, spec):
        """ph as it would be applied: base from spec, unused fields cleared."""
        ph = dict(ph)
        ph["win_set"] = True
        if phase_active(ph) and spec is not None:
            ph["base0"], ph["base1"] = spec["phc0"], spec["phc1"]
        if not phase_active(ph):
            ph["ph0"] = ph["ph1"] = 0.0
            ph["pivot"] = ph["base0"] = ph["base1"] = None
        return ph

    def fid_mode(self):
        return self.trial is not None and self.trial["mode"] == FID_MODE

    # -- record --------------------------------------------------------------
    def sync(self, a, phase_changed, target):
        """Called after each refresh of the main window; target is the record the list
        shows (the latest while following)."""
        if self.trial is None:                       # first refresh
            self.trial = self.applied_trial()
            self.view_var.set("fid" if self.trial["mode"] == FID_MODE else "spectrum")
            self.sync_widgets()
            phase_changed = False
        elif phase_changed:
            pivot = self.trial["pivot"]
            self.trial = self.applied_trial()
            if self.trial["pivot"] is None:
                self.trial["pivot"] = pivot
            self.note = ("The settings file was changed outside this viewer; the settings below "
                         "were reset to it.")
        if target is None:
            self.update_nav()
            self.update_status()
            return
        if self.row is None or target["expno"] != self.row["expno"]:
            self.show(target)                        # the first record, or a new latest one
            return
        if target["readable"] and target["files"] != self.row["files"]:
            self.show(target, keep_view=True)        # reprocessed: reload
            return
        self.update_nav()                            # new records may have arrived
        if phase_changed:
            self.sync_widgets()
            self.redraw(fit=True)
        else:
            self.update_status()

    def show(self, row, keep_view=None):
        """Shows row. keep_view (default: when the same view is already drawn, i.e. when
        moving between records or reloading) keeps the x range; y is rescaled."""
        a = self.main.last_a
        view = self.view_var.get()
        keep = (self.drawn == view) if keep_view is None else (keep_view and self.drawn == view)
        xl = self.ax.get_xlim()
        self.row = row
        self.what = record_what(row, a["multi_set"])
        self.update_nav()
        try:
            self.spec = self.main.analyzer.spectrum(a["ds_dir"], row["expno"], row["files"])
        except Exception as ex:
            self.spec = None
            if view == "spectrum":
                self.info.set([("Value", "expno %d: %s" % (row["expno"], ex), True)])
                self.ax.clear()
                self.drawn = None
                self.ax.text(0.5, 0.5, "expno %d: %s" % (row["expno"], ex), transform=self.ax.transAxes,
                             ha="center", va="center", color="0.3")
                self.canvas.draw_idle()
                self.update_status()
                return
        if self.spec is not None and self.trial["pivot"] is None:
            self.trial["pivot"] = default_pivot(self.spec, self.trial["center"])
        self.sync_widgets()
        if view == "fid":
            self.draw_fid(xl if keep else None)
            if not keep:
                self.toolbar.update()                # new view: start the zoom history here
            return

        spec = self.spec
        ax = self.ax
        ax.clear()
        self.span = None
        ppm, ns = spec["ppm"], float(spec["ns"])
        self.l_orig, = ax.plot(ppm, spec["re"] / ns, color="0.68", lw=0.8, label="as processed (TopSpin)")
        self.l_trial, = ax.plot(ppm, spec["re"] / ns, color="0.1", lw=0.9, label="with the settings below")
        ax.axhline(0.0, color="0.8", lw=0.6)
        self.l_pivot = ax.axvline(self.trial["pivot"], color="#e67e22", ls="--", lw=1.0, label="pivot")
        self.l_point, = ax.plot([], [], "o", color="#c0392b", ms=6)
        ax.set_xlim(float(ppm.max()), float(ppm.min()))
        ax.set_xlabel("ppm")
        ax.set_ylabel("intensity per scan")
        ax.legend(loc="upper right", fontsize=8)
        self.drawn = "spectrum"
        if not keep:
            self.toolbar.update()          # new view: start the zoom history here
        self.redraw(draw=False)
        if keep:
            ax.set_xlim(xl)
        self.fit_y(draw=False)
        relayout(self.fig)
        self.canvas.draw_idle()

    def draw_fid(self, xl=None):
        """The start of the record's FID with the trial N and method; xl: x range to keep."""
        a, tr, row = self.main.last_a, self.trial, self.row
        ax = self.ax
        ax.clear()
        self.span = None
        self.drawn = "fid"
        try:
            fid = self.main.analyzer.fid(a["ds_dir"], row["expno"])
            draw_fid_record(ax, fid, int(tr["fid_n"]), bool(tr["fid_fit"]), None)
            if xl is not None:
                ax.set_xlim(xl)
        except Exception as ex:
            ax.text(0.5, 0.5, "expno %d: %s" % (row["expno"], ex), transform=ax.transAxes,
                    ha="center", va="center", color="0.3")
        self.info.set([("Value", self.fid_text(), False),
                       ("Shows", "start of the FID: |fid| / (NS·RG) against the point index; "
                                 "N %d, %s" % (int(tr["fid_n"]), "line fitted, at t = GRPDLY" if tr["fid_fit"]
                                               else "mean"), False)])
        relayout(self.fig)
        self.canvas.draw_idle()
        self.update_status()

    def step(self, d):
        """Shows the previous (d = -1) or next (d = +1) record of the list."""
        ex = self.main.expnos
        if self.row is None or not ex:
            return
        j = ex.index(self.row["expno"]) + d if self.row["expno"] in ex else 0
        if 0 <= j < len(ex):
            self.main.show_record(ex[j])

    def update_nav(self):
        ex = self.main.expnos
        i = ex.index(self.row["expno"]) if self.row is not None and self.row["expno"] in ex else None
        self.prev_btn.configure(state="normal" if i is not None and i > 0 else "disabled")
        self.next_btn.configure(state="normal" if i is not None and i < len(ex) - 1 else "disabled")
        self.pos_var.set("%d/%d" % (i + 1, len(ex)) if i is not None else "")

    def on_follow(self):
        m = self.main
        if self.follow_var.get():
            m.user_expno = None
            if m.last_a is not None:
                m.update_records(m.last_a)
                r = m.selected_row()
                if r is not None and (self.row is None or r["expno"] != self.row["expno"]):
                    self.show(r)
        elif self.row is not None:
            m.user_expno = self.row["expno"]

    def unfollow(self):
        """A phase, baseline or window control was touched: stay on this record."""
        if self.follow_var.get():
            self.follow_var.set(0)
            if self.row is not None:
                self.main.user_expno = self.row["expno"]

    def on_view(self):
        if self.row is not None:
            self.show(self.row, keep_view=False)

    # -- drawing -------------------------------------------------------------
    def draw_span(self):
        if self.span is not None:
            try:
                self.span.remove()
            except Exception:
                pass
            self.span = None
        c, w = self.trial["center"], self.trial["width"]
        if c is not None:
            self.span = self.ax.axvspan(c - w / 2.0, c + w / 2.0, color="#1f5fa8", alpha=0.12, zorder=0)
        if self.nspan is not None:
            try:
                self.nspan.remove()
            except Exception:
                pass
            self.nspan = None
        ph = self.main.analyzer.phase
        if ph.get("error_bars") == "noise" and ph.get("noise_from") is not None \
                and ph.get("noise_to") is not None and self.drawn == "spectrum":
            self.nspan = self.ax.axvspan(ph["noise_from"], ph["noise_to"], color="#7f8c8d", alpha=0.18,
                                         zorder=0)

    def fid_text(self):
        """FID(t0) and the FID phase of the record shown, with the trial N and method."""
        a, tr = self.main.last_a, self.trial
        try:
            m = fid_t0(self.main.analyzer.fid(a["ds_dir"], self.row["expno"]), int(tr["fid_n"]))
        except Exception as ex:
            return "FID(t0): %s" % ex
        v = m["fit"] if tr["fid_fit"] else m["mean"]
        if v is None:
            return "FID(t0): the linear fit needs N >= 2"
        s = "FID(t0) %.4g per NS·RG · FID phase %+.1f°" % (v, m["phase"])
        if a["fid_ref"] is not None:
            s += " (%+.1f° from the ON median)" % wrap_pm180(m["phase"] - a["fid_ref"])
        return s

    def redraw(self, draw=True, fit=False):
        """fit=True rescales y to the visible traces; phase changes (PH0, PH1, pivot)
        keep the scale so that the effect of each change can be compared."""
        if self.row is not None and self.drawn == "fid":
            self.draw_fid(self.ax.get_xlim())
            return
        if self.spec is None or self.drawn != "spectrum":
            self.update_status()
            return
        spec, tr = self.spec, self.trial
        fid = self.fid_mode()
        y, notes, _ = corrected(spec, tr, tr["center"], tr["width"], force=True)
        y = y / float(spec["ns"])
        self.l_trial.set_ydata(y)
        val_txt = ""
        if fid:
            self.l_point.set_data([], [])
            val_txt = self.fid_text()
            try:
                val_txt += " · window integral %.4g" % integrate(spec["ppm"], y, tr["center"], tr["width"])
            except Exception as ex:
                notes.append(str(ex))
        else:
            try:
                val, at = measure(spec["ppm"], y, tr["center"], tr["width"], tr["mode"])
                val_txt = "%s %.4g per scan · integral %.4g · NS %d" % (
                    tr["mode"], val, integrate(spec["ppm"], y, tr["center"], tr["width"]), spec["ns"])
                if at is not None:
                    self.l_point.set_data([at], [val])
                else:
                    self.l_point.set_data([], [])
            except Exception as ex:
                self.l_point.set_data([], [])
                notes.append(str(ex))
        self.l_pivot.set_xdata([tr["pivot"], tr["pivot"]])
        self.l_pivot.set_visible(not (tr["magnitude"] or fid))
        self.draw_span()
        if fid:
            settings = "FID(t0), N %d, %s; the spectrum is shown with the settings below" % (
                int(tr["fid_n"]), "line fitted, at t = GRPDLY" if tr["fid_fit"] else "mean")
        else:
            if tr["magnitude"]:
                settings = "magnitude"
            else:
                settings = "PH0 %+.1f°, PH1 %+.1f°, pivot %.2f ppm" % (tr["ph0"], tr["ph1"], tr["pivot"])
            settings += " · %s · %s" % ("baseline order %d" % tr["order"] if tr["baseline"] else "no baseline",
                                        window_desc(tr["center"], tr["width"]).replace("+/-", "±"))
        self.ax.set_title("")
        a = self.main.last_a
        if a is not None and a.get("error_bars") == "noise" and self.row is not None:
            r = [q for q in a["results"] if q["expno"] == self.row["expno"]]
            if r and r[0].get("err") is not None:
                val_txt += " · σ %.3g (noise, applied settings)" % r[0]["err"]
            elif r and r[0].get("err_note"):
                val_txt += " · %s" % r[0]["err_note"]
        self.info.set([("Value", val_txt, False), ("Settings", settings, False)])
        self.update_status(notes)
        if fit:
            self.fit_y(draw=False)
        if draw:
            self.canvas.draw_idle()

    def fit_y(self, draw=True):
        if self.drawn == "fid":
            self.ax.relim()
            self.ax.autoscale_view(scalex=False)
            self.canvas.draw_idle()
            return
        if self.spec is None or self.drawn != "spectrum":
            return
        ppm = self.spec["ppm"]
        x0, x1 = sorted(self.ax.get_xlim())
        sel = (ppm >= x0) & (ppm <= x1)
        if not np.any(sel):
            return
        ys = np.concatenate([np.asarray(self.l_orig.get_ydata())[sel],
                             np.asarray(self.l_trial.get_ydata())[sel]])
        ys = ys[np.isfinite(ys)]
        if ys.size == 0:
            return
        lo, hi = float(ys.min()), float(ys.max())
        pad = 0.05 * (hi - lo) if hi > lo else 1.0
        self.ax.set_ylim(lo - pad, hi + pad)
        if draw:
            self.canvas.draw_idle()

    def update_status(self, notes=None):
        a = self.main.last_a
        if self.trial is None or a is None:
            return
        ap = self.main.analyzer.phase
        if a["mode"] == FID_MODE:
            measure_txt = mode_label(a["mode"], ap)
        else:
            measure_txt = "%s, %s" % (window_desc(a["center"], a["width"]), a["mode"])
        lines = ["Applied to all records: %s; %s" % (describe_phase(ap, window=False), measure_txt)]
        pending = proc_key(self.normalised(self.trial, self.spec)) != \
            proc_key(self.normalised(self.applied_trial(), self.spec))
        self.pending.set("Changes not applied yet" if pending else "")
        if self.fid_mode():
            lines.append("FID(t0) comes from the raw fid: phase, magnitude, baseline and window do not affect "
                         "it. Choose another mode to change them (they still set the window integral).")
        if self.spec is not None:
            if self.spec["im"] is None:
                lines.append("No usable 1i for this record (%s): neither the phase nor the magnitude "
                             "can be computed." % self.spec["im_note"])
            elif phase_active(ap) and not ap.get("magnitude") and not base_matches(self.spec, ap):
                lines.append("This record was processed with PHC0 %.3f, PHC1 %.3f, not with the values the "
                             "applied correction is for; the profile shows it as processed."
                             % (self.spec["phc0"], self.spec["phc1"]))
        if notes:
            lines.append("; ".join(notes))
        if self.note:
            lines.append(self.note)
        self.status.set("\n".join(lines))

    # -- widgets -------------------------------------------------------------
    def sync_widgets(self):
        tr = self.trial
        fid = self.fid_mode()
        for name in ("ph0", "ph1"):           # a disabled Tk scale ignores set()
            self.scales[name].configure(state="normal")
        for name in ("ph0", "ph1"):
            self.scales[name].set(tr[name])
            self.set_entry(self.entries[name], "%.1f" % tr[name])
        self.set_entry(self.pivot_entry, "%.2f" % tr["pivot"] if tr["pivot"] is not None else "")
        self.mag_var.set(1 if tr["magnitude"] else 0)
        self.bl_var.set(1 if tr["baseline"] else 0)
        self.set_entry(self.order_box, str(int(tr["order"])))
        whole = tr["center"] is None
        self.whole_var.set(1 if whole else 0)
        if not whole:
            self.set_entry(self.c_entry, "%.2f" % tr["center"])
        self.set_entry(self.w_entry, "%.2f" % tr["width"])
        for e in (self.c_entry, self.w_entry):
            e.configure(state="disabled" if (whole or fid) else "normal")
        self.mode_box.set(tr["mode"])
        self.mode_help.set(MODE_HELP.get(tr["mode"], ""))
        state = "disabled" if (tr["magnitude"] or fid) else "normal"
        for name in ("ph0", "ph1"):
            self.scales[name].configure(state=state)
            self.entries[name].configure(state=state)
        self.pivot_entry.configure(state=state)
        # FID(t0) does not use the phase, magnitude, baseline or window
        other = "disabled" if fid else "normal"
        for w in (self.zero_btn, self.mag_cb, self.bl_cb, self.order_box, self.whole_cb):
            w.configure(state=other)
        suffix = " - not used by FID(t0) " if fid else " "
        self.ph_frame.configure(text=" Phase" + suffix)
        self.bl_frame.configure(text=" Baseline" + suffix)
        self.win_hint.configure(text="window not used by FID(t0); choose another mode to change it" if fid
                                else "or drag with the right mouse button in the spectrum")
        self.set_entry(self.fidn_box, str(int(tr["fid_n"])))
        self.fidfit_var.set(1 if tr["fid_fit"] else 0)
        if fid != self.fid_shown:
            if fid:
                self.fid_row.pack(side=tk.TOP, fill=tk.X, padx=6, pady=(4, 0), after=self.mode_row)
            else:
                self.fid_row.pack_forget()
            self.fid_shown = fid

    @staticmethod
    def set_entry(entry, text):
        disabled = str(entry.cget("state")) == "disabled"
        if disabled:
            entry.configure(state="normal")
        entry.delete(0, tk.END)
        entry.insert(0, text)
        if disabled:
            entry.configure(state="disabled")

    def limit(self, name, v):
        return wrap180(v) if name == "ph0" else max(-PH1_RANGE, min(PH1_RANGE, v))

    def on_scale(self, name, v):
        v = float(v)
        if self.trial is None or self.trial["magnitude"] or self.fid_mode() or abs(v - self.trial[name]) < 0.05:
            return                                   # echo, or not in use
        self.trial[name] = v
        self.set_entry(self.entries[name], "%.1f" % v)
        self.note = ""
        self.unfollow()
        self.redraw()

    def on_entry(self, name):
        try:
            v = self.limit(name, float(self.entries[name].get()))
        except ValueError:
            self.set_entry(self.entries[name], "%.1f" % self.trial[name])
            return
        if v == self.trial[name]:
            return
        self.trial[name] = v
        self.scales[name].set(v)
        self.set_entry(self.entries[name], "%.1f" % v)
        self.note = ""
        self.unfollow()
        self.redraw()

    def set_pivot(self, p):
        """Moves the pivot without changing the phase applied to the spectrum."""
        old = self.trial["pivot"]
        if self.spec is not None and old is not None:
            du = (old - p) * self.spec["sf"] / self.spec["sw_p"]
            self.trial["ph0"] = wrap180(self.trial["ph0"] + self.trial["ph1"] * du)
        self.trial["pivot"] = float(p)
        self.unfollow()
        self.sync_widgets()
        self.redraw()

    def on_pivot_entry(self):
        try:
            p = float(self.pivot_entry.get())
        except ValueError:
            self.sync_widgets()
            return
        if self.trial["pivot"] is None or abs(p - self.trial["pivot"]) > 1e-9:
            self.set_pivot(p)

    def set_window(self, center, width):
        self.trial["center"] = None if center is None else float(center)
        if width is not None:
            self.trial["width"] = float(width)
        self.note = ""
        self.unfollow()
        self.sync_widgets()
        self.redraw(fit=self.trial["baseline"])   # the baseline fit leaves out the window

    def on_window_entry(self):
        if self.whole_var.get() or self.fid_mode():
            return
        try:
            c = float(self.c_entry.get())
            w = float(self.w_entry.get())
            if not w > 0:
                raise ValueError
        except ValueError:
            self.sync_widgets()
            return
        if c != self.trial["center"] or w != self.trial["width"]:
            self.set_window(c, w)

    def on_whole(self):
        if self.whole_var.get():
            self.last_center = self.trial["center"]
            self.set_window(None, None)
        else:
            c = getattr(self, "last_center", None)
            if c is None and self.spec is not None:
                c = default_pivot(self.spec, None)
            self.set_window(c, None)

    def on_mode(self):
        m = self.mode_box.get()
        if m in MODES and m != self.trial["mode"]:
            was_fid = self.fid_mode()
            self.trial["mode"] = m
            self.sync_widgets()
            if (m == FID_MODE) != was_fid:           # the view follows the mode; it can be switched back
                self.view_var.set("fid" if m == FID_MODE else "spectrum")
                if self.row is not None:
                    self.show(self.row, keep_view=False)
                    return
            self.redraw()

    def on_fid_n(self):
        try:
            v = max(1, min(FID_HEAD, int(float(self.fidn_box.get()))))
        except ValueError:
            v = int(self.trial["fid_n"])
        self.set_entry(self.fidn_box, str(v))
        if v != self.trial["fid_n"]:
            self.trial["fid_n"] = v
            self.redraw()

    def on_fid_fit(self):
        self.trial["fid_fit"] = bool(self.fidfit_var.get())
        self.redraw()

    def on_magnitude(self):
        self.trial["magnitude"] = bool(self.mag_var.get())
        self.unfollow()
        self.sync_widgets()
        self.redraw(fit=True)

    def on_baseline(self):
        self.trial["baseline"] = bool(self.bl_var.get())
        self.unfollow()
        self.redraw(fit=True)

    def on_order(self):
        try:
            v = max(0, min(8, int(float(self.order_box.get()))))
        except ValueError:
            v = int(self.trial["order"])
        self.set_entry(self.order_box, str(v))
        if v != self.trial["order"]:
            self.trial["order"] = v
            self.unfollow()
            if self.trial["baseline"]:
                self.redraw(fit=True)
            else:
                self.update_status()

    # -- mouse: left click = pivot, right drag = window ---------------------
    def toolbar_busy(self):
        return getattr(self.toolbar, "mode", "") != ""      # zoom or pan is active

    def on_press(self, event):
        if event.inaxes is not self.ax or event.xdata is None or self.spec is None or self.toolbar_busy():
            return
        if self.fid_mode() or self.drawn != "spectrum":
            return                                           # neither pivot nor window is used
        if event.button == 1 and not self.trial["magnitude"]:
            self.set_pivot(event.xdata)
        elif event.button == 3:
            self.drag = [event.xdata, event.xdata, None]

    def on_motion(self, event):
        if self.drag is None or event.inaxes is not self.ax or event.xdata is None:
            return
        self.drag[1] = event.xdata
        if self.drag[2] is not None:
            try:
                self.drag[2].remove()
            except Exception:
                pass
        lo, hi = sorted(self.drag[:2])
        self.drag[2] = self.ax.axvspan(lo, hi, color="#e67e22", alpha=0.25, zorder=0)
        self.canvas.draw_idle()

    def on_release(self, event):
        if self.drag is None:
            return
        if event.inaxes is self.ax and event.xdata is not None:
            self.drag[1] = event.xdata
        x0, x1, patch = self.drag
        self.drag = None
        if patch is not None:
            try:
                patch.remove()
            except Exception:
                pass
        ppm = self.spec["ppm"]
        step = abs(float(ppm[0] - ppm[1])) if ppm.size > 1 else 0.0
        if abs(x1 - x0) <= 3 * step:           # a click: move the window, keep its width
            self.set_window(x0, None)
        else:
            self.set_window((x0 + x1) / 2.0, abs(x1 - x0))

    # -- buttons ---------------------------------------------------------------
    def zero(self):
        self.trial["ph0"] = self.trial["ph1"] = 0.0
        self.unfollow()
        self.sync_widgets()
        self.redraw(fit=True)

    def revert(self):
        pivot = self.trial["pivot"]
        self.trial = self.applied_trial()
        if self.trial["pivot"] is None:
            self.trial["pivot"] = pivot
        self.note = ""
        self.sync_widgets()
        self.redraw(fit=True)

    def apply(self):
        tr = self.trial
        if (tr["magnitude"] or phase_active(tr)) and (self.spec is None or self.spec["im"] is None):
            self.note = ("Not applied: this record has no usable 1i, so neither the phase nor the "
                         "magnitude can be set on it.")
            self.update_status()
            return
        if self.fid_mode() and tr["fid_fit"] and int(tr["fid_n"]) < 2:
            self.note = "Not applied: the linear fit needs N >= 2."
            self.update_status()
            return
        if self.spec is not None and tr["center"] is not None:
            try:
                measure(self.spec["ppm"], self.spec["re"], tr["center"], tr["width"], tr["mode"])
            except Exception as ex:
                self.note = "Not applied: %s." % ex
                self.update_status()
                return
        self.note = ""
        ph = self.normalised(tr, self.spec)
        ph["show_integral"] = self.main.analyzer.phase.get("show_integral", False)
        ph["show_fid_phase"] = self.main.analyzer.phase.get("show_fid_phase", False)
        self.main.apply_phase(ph)
        self.update_status()


# --------------------------------------------------------------------------
def mode_arg(text):
    m = canon_mode(text)
    if m is None:
        raise argparse.ArgumentTypeError("choose from extreme, max, sum, FID(t0)")
    return m


# --------------------------------------------------------------------------
# Conditions of a run: spin rate and gas temperatures from the monitor's logs
# --------------------------------------------------------------------------
SPINNING_HZ = 100.0          # a controller whose median spin rate over the run is above this was in use


def run_span(meta, rows, ended):
    """(start, end) epoch of a run: 'started' to the last record's time (now while it runs)."""
    t0 = local_epoch(meta.get("started", ""))
    ends = [local_epoch(r["finished"]) for r in rows if r.get("finished")]
    ends = [t for t in ends if t]
    t1 = time.time() if ended is None else (max(ends) if ends else None)
    if t0 is None and ends:
        t0 = min(ends)
    if t1 is None or t0 is None or t1 <= t0:
        t1 = (t0 or time.time()) + 600
    return t0, t1


def conditions_series(runpath, monitor_dir=None):
    """(meta, t0, t1, series, controllers): the monitor's readings over a run (10 min either side),
    and the MAS3 controllers to show: mas_controller from run.txt if it names one, else those
    spinning during the run (median above SPINNING_HZ), else every controller with readings."""
    meta, rows, ended = read_run(runpath)
    apply_run_edits(meta, runpath)
    t0, t1 = run_span(meta, rows, ended)
    base = monitor_dir or meta.get("monitor_dir") or MONITOR_DIR
    series = monitor_series(base, t0 - 600, t1 + 600)
    spins = [k for k in sorted(series) if k.startswith("spin_")]
    chosen = []
    want = meta.get("mas_controller", "").strip()
    if want and ("spin_%s_Hz" % want) in series:
        chosen = ["spin_%s_Hz" % want]
    if not chosen:
        for k in spins:
            t, v = series[k]
            sel = v[(t >= t0) & (t <= t1)]
            if len(sel) and float(np.median(sel)) > SPINNING_HZ:
                chosen.append(k)
    if not chosen:
        chosen = spins
    return meta, t0, t1, series, chosen, base


def conditions_window(runpath, args):
    """A window with the spin rate of the MAS3 controller in use and the bearing and drive
    temperatures over the run (shaded), from the DNP monitor's logs."""
    import datetime as _dt
    import matplotlib.dates as mdates
    meta, t0, t1, series, chosen, base = conditions_series(runpath, args.monitor_dir)
    fig = Figure(figsize=(11, 6.5), dpi=100)
    ax1 = fig.add_subplot(211)
    ax2 = fig.add_subplot(212, sharex=ax1)

    def dts(t):
        return [_dt.datetime.fromtimestamp(x) for x in t]
    colors = ["#2a7f2a", "#7b3fa0", "#555555"]
    for i, k in enumerate(chosen):
        t, v = series[k]
        ax1.plot(dts(t), v / 1000.0, lw=0.9, color=colors[i % 3], label=quantity_labels(k)[1])
    ax1.set_ylabel("spin rate (kHz)")
    lo, hi = ax1.get_ylim()
    if hi < 1.0:                       # not spinning: show 0-1 kHz, not the 1 Hz flicker
        ax1.set_ylim(-0.05, 1.0)
    for k, c in (("bearing_K", "#0072B2"), ("drive_K", "#D55E00")):
        if k in series:
            t, v = series[k]
            ax2.plot(dts(t), v, lw=0.9, color=c, label=quantity_labels(k)[1])
    ax2.set_ylabel("temperature (K)")
    for ax in (ax1, ax2):
        ax.axvspan(_dt.datetime.fromtimestamp(t0), _dt.datetime.fromtimestamp(t1), color="#ffe9a8", alpha=0.5, lw=0)
        ax.grid(True, alpha=0.3)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(loc="upper right", fontsize=8)
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H:%M"))
    msg = []
    if not chosen:
        ax1.text(0.5, 0.5, "no MAS readings in %s for this time" % base, transform=ax1.transAxes,
                 ha="center", va="center", color="0.4")
    if "bearing_K" not in series and "drive_K" not in series:
        ax2.text(0.5, 0.5, "no Lake Shore readings in %s for this time" % base, transform=ax2.transAxes,
                 ha="center", va="center", color="0.4")
    if not meta.get("mas_controller"):
        msg.append("MAS3 controller picked by spin rate")
    fig.suptitle("%s  |  %s  |  %s\nrun %s (shaded: %s to %s)%s"
                 % (meta.get("sample", ""), meta.get("conditions", ""),
                    RUN_TYPE_NAME.get(meta.get("type", "fs"), ""), run_label(runpath),
                    time.strftime("%Y-%m-%d %H:%M", time.localtime(t0)), time.strftime("%H:%M", time.localtime(t1)),
                    ("  |  " + "; ".join(msg)) if msg else ""), fontsize=9)
    fig.subplots_adjust(left=0.08, right=0.98, top=0.88, bottom=0.08, hspace=0.12)
    if args.snapshot or tk is None or (os.name != "nt" and not os.environ.get("DISPLAY")):
        if args.snapshot:
            FigureCanvasAgg(fig).print_png(args.snapshot)
        else:
            print("dnp_viewer.py --conditions: no display")
        return
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    root = tk.Tk()
    root.title("Conditions - %s" % run_label(runpath))
    canvas = FigureCanvasTkAgg(fig, master=root)
    NavigationToolbar2Tk(canvas, root).update()
    canvas.get_tk_widget().pack(fill="both", expand=True)
    canvas.draw()
    root.mainloop()


def main():
    ap = argparse.ArgumentParser(description="Plot a DNP frequency profile or build-up from a run file (dnp_runs/<run id>/run.txt).")
    ap.add_argument("runfile")
    ap.add_argument("--ppm", type=float, default=None, help="window centre in ppm (default: from run file)")
    ap.add_argument("--width", type=float, default=None, help="full window width in ppm (default: from run file)")
    ap.add_argument("--mode", type=mode_arg, default=None,
                    help="intensity measure: extreme, max, sum, or FID(t0) (also: fid) (default: from run file)")
    ap.add_argument("--interval", type=float, default=15.0, help="refresh interval in s")
    ap.add_argument("--once", action="store_true", help="draw once and exit")
    ap.add_argument("--csv", action="store_true",
                    help="also write records.csv (one row per record) whenever the PNG and TSV are written")
    ap.add_argument("--conditions", action="store_true",
                    help="show the run's spin rate and bearing / drive temperatures from the DNP monitor's logs "
                         "instead of the data (writes nothing)")
    ap.add_argument("--snapshot", help=argparse.SUPPRESS)   # tests: --conditions saved as a PNG
    ap.add_argument("--monitor-dir", default=None,
                    help="on/off loops: the DNP monitor's folder with its logs (default: monitor_dir in the run "
                         "file, else %s)" % MONITOR_DIR)
    args = ap.parse_args()

    runpath = os.path.abspath(args.runfile)
    if not os.path.exists(runpath):
        sys.exit("dnp_viewer.py: run file not found: %s" % runpath)
    if args.conditions:
        conditions_window(runpath, args)
        return
    png, tsv, _ = output_paths(runpath)
    reopen = reopen_command(runpath, args)
    print("[%s] dnp_viewer.py: %s\n    reopen with: %s"
          % (time.strftime("%Y-%m-%d %H:%M:%S"), runpath, reopen))
    sys.stdout.flush()

    analyzer = Analyzer(runpath, args)
    win = None
    if not args.once and os.environ.get("DISPLAY"):
        if tk is None:
            print("dnp_viewer.py: tkinter is not installed; writing the PNG and TSV only")
        else:
            try:
                win = MainWindow(runpath, args, analyzer, reopen, png, tsv)
            except Exception as ex:
                print("dnp_viewer.py: could not open a window (%s); writing the PNG and TSV only" % ex)
        sys.stdout.flush()
    if win is not None:
        win.run()
    else:
        run_files_only(runpath, args, analyzer, reopen, png, tsv)


if __name__ == "__main__":
    main()
