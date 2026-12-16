# bu_nox.py  -  settings for bu.py: DNP build-up of a nitroxide (m-TinyPol) sample at 100 K
#
# Run in TopSpin with:   bu nox
# Set FREQ (below) to the frequency to irradiate at, and check the dataset,
# START_EXPNO and the template expno before each run; the confirmation dialog
# shows them in large type. The template's pulse program must saturate before
# D1. bu_template.py explains every setting.

# ===== Sample and conditions: fill in ALL of these before every run =====
# The run does not start while one of the first five is blank. They make the
# title and go into run.txt.
SAMPLE     = "m-tinypol"            # what is packed in the rotor
ROTOR_TYPE = "ZrO2"                 # "ZrO2", or "diamond" + its name from the rotor log, e.g. "diamond C1-3"
ROTOR_SIZE = "1.3 mm"
MAS_KHZ    = 13                     # spinning rate in kHz (0 = static)
TEMP_K     = 100                    # sample temperature in K, or "RT"
NOTES      = ""                     # optional: anything else worth knowing
# =========================================================================

# Short name used in the run folder name and the index. Leave it out to use
# <name> from the file name bu_<name>.py (the type is added to the folder name).
#RUN_LABEL = "name"

# Dataset and template expno. Values set here are used; leave DATA_DIR and
# DATA_NAME both "" to use the dataset open in TopSpin when the script starts,
# and TEMPLATE_EXPNO = None to use the expno open in TopSpin as the template
# (it must belong to that dataset). Every record is created from the template
# with wrpa; D1, NS and DS are then set for each record.
DATA_DIR       = ""          # e.g. "/opt/nmrdata/rsh"
DATA_NAME      = ""          # e.g. "2610_4"
TEMPLATE_EXPNO = None        # e.g. 10

START_EXPNO = 600            # first new expno; all planned expnos must be free
REPEATS     = 1              # sets; each set repeats the whole series in its own expnos

# The records of each set:
#   "on"          : ON at each D1 (microwaves at FREQ)
#   "off"         : OFF at each D1 (microwaves off)
#   "interleaved" : ON and OFF at each D1, back to back (ON first); only where
#                   the OFF signal can be measured at every D1
#   "on_then_off" : all ON records, then all OFF records
#   "off_then_on" : all OFF records, then all ON records
SERIES = "on"

# mm-wave for the ON records: 'cw FREQ POWER' is sent to the AWG before each ON
# record, 'stop' before each OFF record. FREQ and POWER are not needed for
# SERIES = "off".
FREQ  = None                 # GHz, e.g. the frequency of the largest enhancement in the profile
POWER = 0.4                  # second argument of the AWG 'cw' command

SCAN_OVERHEAD = 5            # s per scan beyond D1 (saturation block, pulses, acquisition);
                             # used for the time estimate, the deadline, and ns_for_time below

# Build-up times D1 (s), in the order written. T_B is expected at 6-7 s at 100 K,
# so 0.25 s to 35 s (about 0.04 to 5 T_B).
D1_LIST = logspace(0.25, 35, 12)

# Scans: records of about 2 min, NS a multiple of 4 between 4 and 32 (NS 20, 20,
# 20, 20, 16, 16, 12, 8, 8, 4, 4, 4); about 25 min in all with SERIES "on".
NS_LIST     = ns_for_time(D1_LIST, 120, ns_max=32, multiple=4, overhead=SCAN_OVERHEAD)
OFF_NS_LIST = None           # scans per OFF record, in the same way; None = NS_LIST
DS          = 0              # dummy scans, set on every record (with saturation, 0 is enough)

AWG_SETTLE = 2         # s after each AWG command, before the record is set up

# Record timing, as for frequency profiles: after zg the script waits (NS+DS)*D1,
# then checks every POLL_INTERVAL s for audita.txt; the record is accepted
# whenever audita.txt appears before (NS+DS)*(D1+SCAN_OVERHEAD) + MAX_EXTRA_WAIT s
# after zg, and otherwise the run is stopped (mm-wave 'stop', error box).
POLL_INTERVAL  = 5     # s between completion checks
MAX_EXTRA_WAIT = 300   # s past the expected end before the run is stopped
POST_ACQ_PAD   = 2     # s after completion, before the next AWG command
EST_OVERHEAD   = 3     # s per record for re/wrpa/parameters and zg start-up
                       # (used only for the time estimate)

AWG_RETRIES      = 3   # attempts per AWG command, 5 s apart
MAX_CONSEC_SKIPS = 3   # ON records skipped in a row (failed 'cw') before the run is stopped

# TopSpin commands run on each record once its acquisition has finished,
# before the next AWG command. Set to [] for no processing.
PROCESS_CMDS = ["efp", "absn"]

# Live plot: intensity of each record, read by dnp_viewer.py from pdata/1/1r
PEAK_PPM        = None       # centre of the intensity window (ppm); None = whole spectrum
PEAK_WINDOW_PPM = 10.0       # full width of the window (ppm)
INTENSITY_MODE  = "extreme"  # "extreme": largest |value| in the window, sign kept
                             # "max"    : largest value (for magnitude spectra, 'mc')
                             # "sum"    : sum of the points in the window
LAUNCH_VIEWER   = True       # start dnp_viewer.py in the background when the run starts
RESPAWN_VIEWER  = True       # after each record, start it again if no viewer for this
                             # run is running (e.g. its window was closed)
