# onoff_nox.py  -  settings for onoff.py: on/off loop on 1H of a nitroxide (m-TinyPol) sample,
# e.g. for the enhancement against the bearing or drive temperature
#
# Run in TopSpin with:   onoff nox
# Set FREQ (below) before the first run, and check the dataset, START_EXPNO and the
# template expno before each run; the confirmation dialog shows them in large type.
# The DNP monitor must be running (it logs the temperatures and spin rates).
# onoff_template.py explains every setting.

# ===== Sample and conditions: fill in ALL of these before every run =====
# The run does not start while one of the first five is blank. They make the
# title and go into run.txt.
SAMPLE     = "m-tinypol"            # what is packed in the rotor
ROTOR_TYPE = "diamond C1-4"         # "ZrO2", or "diamond" + its name from the rotor log, e.g. "diamond C1-3"
ROTOR_SIZE = "1.3 mm"
MAS_KHZ    = 13                     # spinning rate in kHz (0 = static)
TEMP_K     = ""                     # sample temperature in K, or "RT"
NOTES      = ""                     # optional: anything else worth knowing
# =========================================================================

DATA_DIR       = ""          # e.g. "/opt/nmrdata/rsh"
DATA_NAME      = ""          # e.g. "2610_4"
TEMPLATE_EXPNO = None        # e.g. 10

START_EXPNO = 1000           # first new expno; the expnos of all possible cycles must be free

FREQ  = None                 # GHz, e.g. the frequency of the largest enhancement in the profile
POWER = 0.4

ORDER      = "on_then_off"   # "on_then_off", "off_then_on" or "alternate"
PERIOD_MIN = 10              # a cycle every 10 min
N_CYCLES   = None            # None: until 'End loop' in the viewer
MAX_CYCLES = 500
MAX_HOURS  = 72

D1        = 5                # s; several T_B of 1H at the coldest temperature of the loop
DS        = 0
ON_SCANS  = 4
OFF_SCANS = 16

MONITOR_DIR = "/home/nmrsu/dnp_monitor"

AWG_SETTLE = 2

SCAN_OVERHEAD  = 5
POLL_INTERVAL  = 2
MAX_EXTRA_WAIT = 300
POST_ACQ_PAD   = 2
EST_OVERHEAD   = 5
AWG_RETRIES      = 3
MAX_CONSEC_SKIPS = 3

PROCESS_CMDS = ["efp", "absn"]

PEAK_PPM        = None
PEAK_WINDOW_PPM = 10.0
INTENSITY_MODE  = "extreme"
LAUNCH_VIEWER   = True
RESPAWN_VIEWER  = True
