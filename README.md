# DNP tools

Programs for the 800 MHz DNP spectrometer of the Griffin group (MIT, Francis
Bitter Magnet Laboratory):

| Part | What it is |
|---|---|
| [DNP monitor](#dnp-monitor) (`dnp_monitor.py`, `dnp_logviewer.py`) | MAS, temperature, and LN2 monitoring and logging; described below |
| [DNP runs](#dnp-runs) (`dnp_runs.py`) | A window listing every run on the spectrometer PC, newest first, with a button to open the viewer and an Edit window to correct the sample, rotor, MAS rate, temperature and notes |
| [`acquisition/`](acquisition/) | DNP experiments: TopSpin acquisition scripts for frequency profiles (`fs`), build-ups (`bu`), decays (`decay`), power dependences (`powdep`), chirp grids (`chirp2d`), and on/off loops against temperature or spin rate (`onoff`), a live viewer with fits, and post-run phasing; see [its README](acquisition/README.md) |

## DNP runs

Double-click **DNP runs** on the desktop (or type `dnp_runs`). One row per run found in
`/opt/nmrdata/<user>/<dataset>/dnp_runs/` (and the older `fs_runs/`), newest first:

| Column | From |
|---|---|
| Date / time | when the run started (`started` in run.txt) |
| Type, Description | the run type; frequencies, number of points, and the viewer's last result (`values.tsv`) |
| Sample, Rotor, MAS kHz, Temp. | run.txt (`sample`, and the `conditions` text), or the latest edit |
| Dataset | user / dataset and the expnos |
| Status | Done, Running, Stopped (hover for the reason), Unfinished |
| Notes | your notes, from the Edit window |

**Open** starts the viewer (`/opt/dnptools/dnp_viewer.py`) on the run; a double-click on
the row does the same. The viewer's Run line (and its plot titles) show the corrected
sample, rotor, MAS rate and temperature. **Edit** corrects the sample, rotor, MAS rate,
temperature and notes. The Edit window remembers the last name used; to forget it, clear
the name and Save without changing anything else. **Conditions** plots the spin rate and
the bearing and drive temperatures (Lake Shore A and B) over the run, 10 min either side,
from the DNP monitor's logs (`dnp_viewer.py RUN --conditions`). The MAS3 controller is the
one spinning during the run (median above 100 Hz), or `mas_controller` in run.txt if a
run names it; both are shown if both were spinning.
The search box, the User and Type lists, and *Only runs to check* narrow the list; it
rescans every minute, so a new run appears and a running one changes status by itself.

**Where edits go.** run.txt and the data folders are never changed. Each saved change
is one line appended to `/opt/nmrdata/dnp_run_edits.tsv`:

```
time    who    run_id    field    old    new    folder
```

and the newest line for a run and field is what the list shows. The Edit window lists the
run's earlier edits (when, who, old and new value); hovering over a cell also says what
run.txt has. To undo a correction, edit the field back; the history stays in the file.

**Rotors** are written as the sheet names of the rotor log (Jiaming's Google Sheet):
C1-3, A5-1, AB13-1. Any spelling is accepted when typed or read from run.txt (c-1-3,
c1-3, C1_3 all become C1-3). The Edit window's list offers a short list (C1-1, C1-3,
C1-4, A5-1, zirconia; `--shortlist`) plus every rotor already used in a run; any other
label can be typed in. [`rotors.txt`](rotors.txt) has every label in the sheet; add a
line there when a new rotor is made.

**Orange cells** are worth a look: a rotor that is not in `rotors.txt` (such as C3-1,
which does not exist), or a rotor, MAS rate or temperature that the hand-written run log
(`~/Desktop/dnp-run-log.txt`) gives differently. The log's value is offered in the Edit
window (one click fills it in), but nothing is changed until someone saves.

`python3 /opt/dnptools/dnp_runs/dnp_runs.py --list` prints the same table in a terminal.
`update.sh` installs it (`/opt/dnptools/dnp_runs/`, `/usr/local/bin/dnp_runs`, and the
desktop icon); it needs only Python 3.6 with tkinter.

## DNP monitor

A monitoring and logging program for a Bruker DNP spectrometer, written for the
800 MHz system in the Griffin group (MIT, Francis Bitter Magnet Laboratory). It
runs on the Topspin PC and shows, logs, and partly controls:

- **Bruker MAS3 controllers** (any number; two here: `MAS3-test-stand` and
  `MAS3-above-console`): spin rate, bearing, drive, and bearing-sense pressures,
  frame cooling, and the spin-rate RMSD over 10 s and 2 min. **Read-only.**
- **Lake Shore 336 temperature controller**: bearing (input A) and drive (input B)
  temperatures, setpoints, heater output and range, ramp, and PID, with controls
  for setpoint, ramp, PID, heater range, and ALL OFF.
- **AMI Model 1700 LN2 level meter** on the heat exchanger: level, autofill
  state, and valve, with controls for the fill start/stop levels and an
  Off / Fill / Auto mode.
- **AMC 527 GHz source**, through the AWG server on the AWG PC: microwaves
  on/off, mode, frequency, and drive, every second, with **Stop** and a **CW**
  tone at a chosen frequency.

- **TopSpin temperature window** (strip "Bruker BCU"): probe (BCU) and shims
  temperatures, heater output, gas flow, and chiller mode, as far as TopSpin
  records them. **Read-only**: only TopSpin's record file is read.

A companion **log viewer** plots any time range of the saved logs.

| File | What it is |
|---|---|
| `dnp_monitor.py` | The monitor (one window, runs all the time) |
| `dnp_logviewer.py` | The log viewer (separate window; opened from the monitor's top bar or on its own) |
| `dnp_monitor.conf.example` | Example configuration, with placeholder addresses |
| `launch/dnp_monitor` | The command `dnp_monitor` that starts the monitor (installed in `/usr/local/bin`) |
| `launch/dnp_monitor.desktop` | Desktop icon that runs the same command |

### Requirements

- Linux with an X display (developed for openSUSE Leap 15.1 on the Topspin PC)
- Python 3.6 or newer, with `numpy`, `matplotlib` (3.3 or newer), and `tkinter`
- Optional: `pandas` makes the log viewer load long ranges several times faster
  (on Python 3.6: `python3 -m pip install --user "pandas==1.1.5"`)

No other packages are needed; the instruments are reached with the standard library.

### Installation

The monitor uses three places on the Topspin PC:

| Folder | What is there |
|---|---|
| `/home/nmrsu/src/dnp-tools` | A clone of this repository, used only to download updates; nothing is run from it |
| `/opt/dnptools/dnp_monitor/` | The installed programs, `dnp_monitor.py` and `dnp_logviewer.py` |
| `/home/nmrsu/dnp_monitor/` | `dnp_monitor.conf` and the logs |

The programs find the configuration and the logs through `BASE_DIR`
(`/home/nmrsu/dnp_monitor` in both programs, or `--base-dir`), wherever the
programs themselves are installed.

**New installation** (as nmrsu; `sudo` for `/opt` and `/usr/local/bin`)

```bash
mkdir -p /home/nmrsu/src
git clone https://github.com/rspalani/dnp-tools.git /home/nmrsu/src/dnp-tools
cd /home/nmrsu/src/dnp-tools

# the programs
sudo mkdir -p /opt/dnptools/dnp_monitor
sudo cp dnp_monitor.py dnp_logviewer.py /opt/dnptools/dnp_monitor/
sudo chmod a+r /opt/dnptools/dnp_monitor/*.py

# the command dnp_monitor, and the desktop icon
sudo install -m 755 launch/dnp_monitor /usr/local/bin/dnp_monitor
cp launch/dnp_monitor.desktop ~/Desktop/
chmod +x ~/Desktop/dnp_monitor.desktop

# the configuration, once
mkdir -p /home/nmrsu/dnp_monitor
cp -n dnp_monitor.conf.example /home/nmrsu/dnp_monitor/dnp_monitor.conf
chmod 600 /home/nmrsu/dnp_monitor/dnp_monitor.conf
# edit /home/nmrsu/dnp_monitor/dnp_monitor.conf: the instruments' real addresses
```

The first double-click on the desktop icon may ask for one confirmation (KDE asks
whether to trust the file; in GNOME, right-click it and choose *Allow Launching*).
If the icon appears blank, the icon theme lacks `utilities-system-monitor`: change
`Icon=` in the file to another icon name or to the path of a PNG. Each account that
logs in needs the file on its own desktop; `sudo cp launch/dnp_monitor.desktop
/usr/share/applications/` also adds it to the application menu of every account.

**Updating**

```bash
bash /home/nmrsu/src/dnp-tools/deploy/update.sh
```

installs the latest `main` of everything in this repository: the monitor, the
viewer, and the acquisition scripts (see
[acquisition/README.md](acquisition/README.md#installation-and-updates)).
If it reports that the monitor changed, close the monitor (its window) and start it
again with `dnp_monitor`.

### Configuration

`dnp_monitor.conf` is read once at start-up (restart after editing). If it is
missing, the monitor writes one with the placeholder addresses. Sections:

- `[MAS3-...]`, one per controller, in display order: `ip`, `user`, `password`
  (used only to read the pressures), `read_pressures`, and optionally
  `service_user`, `service_password`. With the Service login set, it is used
  instead of `user`/`password`, and the main (gas supply) and tank pressures
  are read every 10 s from Service > Diagnosis Informations (the Administrator
  login cannot open that page). They are logged as `main_mbar` and `tank_mbar`,
  shown as Main / Tank in the panel (Main red below 4000 mbar, where the MAS3
  makes a safety stop) and plotted in the log viewer under Supply. Left empty,
  Main and Tank show `---`. The section name is also the log-folder name, so
  renaming it starts a new history.
- `[LakeShore336]`: `host`, `port` (7777 for the Ethernet interface).
- `[AMI1700]`: `ip`, `poll_seconds` (10 to 3600; 60 is plenty), `enabled`.
  The AMI gets its address by DHCP; if it changes, read the new one on the
  instrument's network screen.
- `[AMC527]` (optional): `host` (empty: the address in `/opt/dnptools/awg_cmd.py`),
  `port` (1234), `status_port` (1235), `cw_min_ghz` and `cw_max_ghz` (525 and 530),
  `max_amp_v` (0.4, also the hard limit), `enabled`.

- `[TopSpinVT]` (optional): `record_dir` (empty: `/opt/topspin3.6.2/prog/logfiles`),
  `poll_seconds` (5), `enabled`. Versions of the monitor without this strip stop
  with an error on this section, so remove it before going back to one.

The real file stays only on the instrument PC (it is in `.gitignore`).

### Using the monitor

Start it with the desktop icon, or by typing `dnp_monitor` in a terminal. Both run

```bash
nohup python3 /opt/dnptools/dnp_monitor/dnp_monitor.py >>/home/nmrsu/dnp_monitor/launcher.log 2>&1 &
```

so the monitor keeps running when the terminal is closed (a program started with a
plain `&` ends with its terminal), and its messages are kept in `launcher.log`.
Only one copy runs at a time (a lock file in the base folder). Starting it again
on the same screen brings the open window to the front; on another screen
(another X display) it shows a message instead.

- **Plots**: past 24 h and past 30 min. The toolbar zooms and pans; *Follow live*
  switches back on by itself 30 s after the last zoom or pan. Under the Lake Shore
  plots, traces can be hidden for diagnosis (bearing/drive, temperature/setpoint/
  heater); they come back by themselves after 30 s. To keep them hidden longer (for
  example only drive while the drive can is repressurized), tick *Hold view*: an
  orange banner over the plots then says which traces are hidden and how long is
  left, with a *Release* button. The hold ends by itself after 60 min
  (`hold_minutes` in `[LakeShore336]` of `dnp_monitor.conf`), and all traces come back.
- **Control** checkboxes (Lake Shore, AMI 1700): every change to an instrument
  needs Control ticked. Control locks itself after 30 s without edits. Edited
  fields turn amber until applied.
- **Lake Shore**: setpoint, ramp, PID, and heater range per output take effect
  with *Apply* (one write per value, read back, never retried). **ALL OFF** (under
  Control, no confirmation) sets both heaters to Off immediately.
- **AMI 1700 Mode** (acts at once, under Control):
  - *Off*: fill start set to 0.0 %, which disables autofill (manual: "If the
    START value is set to 0.0% the autofill function will be disabled"). A fill
    under way is stopped by briefly lowering the fill stop below the level.
  - *Fill*: fill start raised just above the present level; the instrument opens
    the valve and closes it at its own fill-stop level, with its fill timeout
    still active. Afterwards the monitor restores the start level (to the saved
    value, or to 0 if it was Off).
  - *Auto*: the saved fill start.

  The instrument's remote (SCPI) commands cannot switch its own AUTOFILL /
  M-OPEN / M-CLOSED modes, so the instrument stays in AUTOFILL and the modes are
  made with the documented fill-level commands. M-OPEN, M-CLOSED, and a fill
  timeout must be handled on the instrument's front panel; the buttons are greyed
  out then. The saved start level is kept in `ami1700_mode.json`, so a restart
  of the monitor finishes a Fill.
- **Bruker BCU strip**: TopSpin's temperature window has to be *recording* for the
  strip to show values. Record into a new file each time: when a recording is
  continued in an old file, TopSpin appends without writing the column names
  again, even if the selection of columns has changed. The monitor shows no
  values from such a file rather than possibly swapped ones. Columns used
  (others are ignored; missing ones show as blank or `---`):

  | Shown | TopSpin parameter |
  |---|---|
  | probe / shims temperature | `VTC_REG_TEMP_CH1` / `_CH2` |
  | their targets (logged) | `VTC_TARG_TEMP_CH1` / `_CH2` |
  | their heaters, % | `VTC_ACT_POW_CH1` / `_CH2` |
  | heater limits | `VTC_MAX_POW_CH1` / `_CH2`, `VTC_FULL_POW_CH1` / `_CH2` |
  | probe gas flow and its target, L/h | `VTC_MEASURED_GASFLOW`, `VTC_OPERATE_GASFLOW` |
  | chiller mode | `VTC_CHILL_ACT_STRENGTH` (0 Off, 1 Weak, 2 Medium, 3 Strong) |

- **Layout**: MAS3 panels on the left; on the right the AMC 527 panel, then the
  Lake Shore readouts (bearing A, drive B, LN2 level) and plots, with all Lake
  Shore and LN2 autofill controls in a narrow column at the right edge. The
  split between left and right is set when the window opens (and after a
  resize) so that the two MAS plots together (24 h and 30 min, widths 3:2)
  are as wide as one Lake Shore plot.
- **AMC 527 panel** (top right): the source state as the AWG server reports it,
  every second, with the mode, frequency, drive (and the power from
  `awg_power_cal.txt`), the last command, when, and from where. Only changes
  are written to `awg_logs/`. A DNP run in progress is shown in its title bar.
  The badge reads:
  - **MW ON** / **MW OFF**: the server sent that state itself (a command, or
    the mute after `stop` or after a failed command).
  - **MW ?**: the server does not know, e.g. it was restarted and has had no
    command since; the AWG keeps playing whatever it played before. Tick
    Control and press STOP to be sure the source is off.
  - **NO AWG**: the server is running but the Keysight AWG soft front panel
    (SFP) is not; open it from the taskbar on the AWG PC. Commands fail until
    it has started.
  - **NO CONNECTION**: no status from the server for more than 5 s (MATLAB
    server not running, status port blocked, or the PC is off).
  - While the server runs a command (several seconds for a CW) it does not
    answer; the panel keeps the last report and says, in amber, that the
    server is busy (after 60 s without an answer: NO CONNECTION). The monitor keeps one status connection open, because the
    MATLAB server serves one status client at a time.

  The box at the right end, *Recent commands*, lists the last 4 commands the
  server reported, newest first, with the time each one finished, whoever sent
  it (monitor or TopSpin). A command that did not end in `done` is red and
  marked *failed*. After a restart of the monitor the box is filled from
  `awg_logs/`. The monitor reads the status once a second, so of two commands
  finished within the same second only the second one is listed.

  With **Control** ticked:
  - **CW on** sends `cw <GHz> <V>` at once (no confirmation). Frequency and
    drive are checked against `cw_min_ghz`..`cw_max_ghz` and `max_amp_v`.
    Not available while a DNP run is in progress, without a status reading, or
    while the SFP is down.
  - **STOP** sends `stop` at once; while a DNP run is in progress it asks first
    (stopping the source spoils the ON record being acquired; the run sends
    `cw` again for its next ON record, because the monitor writes
    `/opt/nmrdata/dnp_awg_touched` before each command it sends; ABORT RUN in
    the viewer ends the run).

  Each command is sent once and read back from the server's status (up to 60 s);
  the result is shown under the buttons. Both buttons are greyed out while a
  command is pending. Needs the AWG server with the status port (1235); without
  it the panel shows NO CONNECTION and only Stop works. NO AWG needs the server
  version that checks the SFP (awg-dnp-server PR #2).
- **Lake Shore connection errors** come with a hint in the Lake Shore status
  line. "Connection reset by peer" (errno 104) has been seen after bruk800wb
  froze and restarted: the 336 accepted connections and dropped them until it
  was power-cycled.
- **AMI 1700 web page**: the address in the LN2 autofill frame is a link; it opens
  the instrument's web page, where AUTOFILL / M-OPEN / M-CLOSE are switched.
- **MAS3 web pages**: the address in each MAS3 panel's title bar is a link to
  that controller's own Bruker web page. That page is the full Bruker
  interface (it can change settings); the monitor itself stays read-only.
- **MAS3 is read-only**: the spin rate comes from `/DeviceStatus.html`, the
  pressures from reading the Manual Rotation page with a login session. The
  program only submits the login and logout forms, never a Manual Rotation form.
  With `service_user` set it also reads (GET only) the Diagnosis Informations page.
  (If you open that page in a browser yourself: Bruker binds W/S/A/D keys there
  to pressure changes.)
- In manual spinning, Bruker's "Rotation state" reads Error or Pending even when
  everything is fine; the monitor ignores it and flags only real faults (e.g.
  spin-rate cable disconnected).
- **Compact view**: button at the top left. Replaces the full window with a small one
  (about 370 x 270 px) with one row per reading: each MAS3's spin rate with its bearing and
  drive pressures (or its fault), the bearing and drive temperatures with the heater range,
  and the LN2 level with its fill state or alarm. It stays on top of other windows unless
  *on top* is unticked. *Full monitor* (or closing the small window) brings the full window
  back; logging carries on either way.
- **Dark mode**: checkbox at the top left (shared setting with the viewer,
  stored in `~/.dnp_monitor_theme`).

### The log viewer

Open it with the button at the top of the monitor, or on its own:

```bash
python3 /opt/dnptools/dnp_monitor/dnp_logviewer.py [--start "2026-11-01 08:00" --stop "2026-11-02 08:00"]
```

- One panel per instrument, with small stacked subplots per unit and one shared
  time axis. Every logged variable has a checkbox; each instrument has a master
  checkbox. Colours follow the monitor.
- Time range: From/To (local time), *Last* 1 h to 30 d, and *Now* (end follows
  the present, refreshes every 30 s). *< Previous range* goes back.
- Long ranges are drawn as a min/max envelope; zooming in with the toolbar
  re-reads that span at full resolution. A box shows progress and an estimate
  while loading; *Cancel* stops it.
- *Export CSV* (full resolution, ticked variables) and *Export PNG* both use the
  time span on screen; files go to `exports/` in the base folder.
- Read-only: it never changes the logs (including the gzipped ones).
- One viewer per screen: the monitor's button (or starting it again) brings the
  open viewer to the front instead of opening another.

### Logs and housekeeping

| Folder | Content | Rate |
|---|---|---|
| `mas_logs/<controller>/` | spin rate, signal, status, pressures | 1 s |
| `lakeshore336_logs/` | full readout (`*.csv`) and fast temperature file (`*_fast.csv`) | 5 s / 3 s |
| `ami1700_logs/` | level, fill levels, state, valve, alarms, events (mode changes) | `poll_seconds` |
| `topspin_vt_logs/` | TopSpin temperature window: probe and shims temperatures, targets, heaters, gas flow, chiller mode | `poll_seconds` of `[TopSpinVT]` (5 s) |
| `awg_logs/` | AMC 527 source state (output, mode, frequency, drive, last command, AWG link ok/down), commands sent from the monitor, DNP run start/end | on change |

A new file starts every 24 h. Files are gzipped 2 days after their last write
and deleted after 365 days (`COMPRESS_AFTER_DAYS`, `DELETE_AFTER_DAYS` in
`dnp_monitor.py`); about 1.4 GB per year with both controllers. Each action is
noted in `housekeeping.log`. Read a gzipped log with `zcat`, or
`pandas.read_csv` directly.

### Changing the code

Commit and push changes to this repository, then update the Topspin PC as
described under Installation.

Points worth keeping when changing things:

- Python 3.6 compatibility (no `datetime.fromisoformat`, no walrus operator,
  etc.); the Topspin PC runs Python 3.6.9 with matplotlib 3.3.4 and numpy 1.19.5.
- Fixed widget sizes: readouts must not move or resize as values change.
- Every instrument write stays behind Control, is read back, and is not retried.
- MAS3 stays read-only.
