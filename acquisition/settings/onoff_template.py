# onoff_template.py  -  template for the settings files of onoff.py (DNP on/off loop)
#
# To set up a new kind of on/off loop, copy this file in the same folder:
#     cp /opt/nmrdata/dnp_settings/onoff_template.py /opt/nmrdata/dnp_settings/onoff_<name>.py
# fill in the values, and run it from TopSpin's command line with
#     onoff <name>
# ('onoff' alone lists the on/off settings files to choose from). This template itself
# is not run.
#
# An on/off loop acquires one ON record (microwaves at FREQ) and one OFF record
# (microwaves off) per cycle, and starts a cycle every PERIOD_MIN minutes, with the
# microwaves off in between. It is meant for slow changes made by hand during the run,
# such as the bearing or the drive temperature, or the spin rate: the viewer plots
# I_on/I_off - 1 of each cycle (ON and OFF of the same cycle) against the mean bearing
# temperature, drive temperature or spin rate over the cycle (from the start of its
# first record to the end of its last), with the minimum and maximum over the cycle as
# error bars, or against the time. These values come from the logs of the DNP monitor
# (dnp_monitor.py, in MONITOR_DIR), so the monitor must be running during the loop. The
# viewer saves them in temps.tsv in the run folder, so a copy of the dataset keeps them.
# The Lake Shore 336 reads the bearing and drive gas sensors, not the sample.
#
# The loop ends after N_CYCLES cycles, or, with N_CYCLES = None, when 'End loop' is
# pressed in the viewer (the cycle in progress is finished first; the run then counts
# as complete, so the queue goes on). Either way it stops at MAX_CYCLES cycles or
# MAX_HOURS hours, whichever comes first; the expnos for that many cycles are reserved
# and must be free.
#
# The file is Python: plain assignments, with frange(start, stop, step) and
# logspace(first, last, n) available. UPPERCASE names are settings; an UPPERCASE
# name that is not a known setting stops the run before anything starts. Settings
# left out take the defaults in /opt/dnptools/dnp_core.py (ONOFF_SETTINGS).
#
# Each run is recorded in <dataset>/dnp_runs/<RUN_LABEL>_onoff_<start time>_e<START_EXPNO>/,
# and listed in /opt/nmrdata/dnp_runs.tsv.

# ===== Sample and conditions: fill in ALL of these before every run =====
# The run does not start while one of the first five is blank. They make the
# title and go into run.txt.
SAMPLE     = ""                     # what is packed in the rotor
ROTOR_TYPE = ""                     # "ZrO2", or "diamond" + its name from the rotor log, e.g. "diamond C1-3"
ROTOR_SIZE = "1.3 mm"
MAS_KHZ    = ""                     # spinning rate in kHz (0 = static)
TEMP_K     = ""                     # sample temperature in K, or "RT"
NOTES      = ""                     # optional: anything else worth knowing
# =========================================================================

# Short name used in the run folder name and the index. Leave it out to use
# <name> from the file name onoff_<name>.py (the type is added to the folder name).
#RUN_LABEL = "name"

# Dataset and template expno: leave DATA_DIR and DATA_NAME both "" to use the dataset
# open in TopSpin, and TEMPLATE_EXPNO = None to use the expno open in TopSpin as the
# template. The template's pulse program should saturate before D1.
DATA_DIR       = ""          # e.g. "/opt/nmrdata/rsh"
DATA_NAME      = ""          # e.g. "2610_4"
TEMPLATE_EXPNO = None        # e.g. 10

START_EXPNO = 1000           # first new expno; the expnos of all possible cycles must be free

FREQ  = None                 # GHz, e.g. the frequency of the largest enhancement in the profile
POWER = 0.4                  # second argument of the AWG 'cw' command (at most 0.4)

# Order of the two records in a cycle:
#   "on_then_off" : ON, then OFF (every cycle)
#   "off_then_on" : OFF, then ON (every cycle)
#   "alternate"   : ON then OFF in cycles 1, 3, 5, ...; OFF then ON in cycles 2, 4, ...
ORDER = "on_then_off"

PERIOD_MIN = 10              # minutes from the start of one cycle to the start of the next;
                             # one cycle (ON + OFF) must fit in it
N_CYCLES   = None            # number of cycles; None = until 'End loop' in the viewer
MAX_CYCLES = 500             # the loop never runs more cycles than this ...
MAX_HOURS  = 72              # ... or longer than this

D1        = 5                # s, set on every record
DS        = 0                # dummy scans, set on every record
ON_SCANS  = 4                # scans per ON record
OFF_SCANS = 16               # scans per OFF record

# The DNP monitor's folder: its lakeshore336_logs and mas_logs give the temperatures
# and spin rates
MONITOR_DIR = "/home/nmrsu/dnp_monitor"

AWG_SETTLE = 2               # s after each AWG command, before the record is set up

# Record timing, as for profiles (normally left as they are)
SCAN_OVERHEAD  = 5     # s per scan beyond D1 (estimate and deadline)
POLL_INTERVAL  = 2     # s between completion checks
MAX_EXTRA_WAIT = 300   # s past the expected end before the run is stopped
POST_ACQ_PAD   = 2     # s after completion, before the next AWG command
EST_OVERHEAD   = 5     # s per record for re/wrpa/parameters and zg start-up (estimate only)
AWG_RETRIES      = 3   # attempts per AWG command, 5 s apart
MAX_CONSEC_SKIPS = 3   # ON records skipped in a row (failed 'cw') before the run is stopped

# TopSpin commands run on each record once its acquisition has finished
PROCESS_CMDS = ["efp", "absn"]

# Live plot: intensity of each record, read by dnp_viewer.py from pdata/1/1r
PEAK_PPM        = None       # centre of the intensity window (ppm); None = whole spectrum
PEAK_WINDOW_PPM = 10.0       # full width of the window (ppm)
INTENSITY_MODE  = "extreme"  # "extreme", "max" or "sum"
LAUNCH_VIEWER   = True
RESPAWN_VIEWER  = True
