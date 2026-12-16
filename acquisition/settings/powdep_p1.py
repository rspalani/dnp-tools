# powdep_p1.py  -  settings for powdep.py: DNP enhancement against mm-wave power for the
# P1-diamond powder sample
#
# Run in TopSpin with:   powdep p1
# Set FREQ (below) to the frequency to irradiate at, set D1 for the temperature (see
# powdep_template.py), and check the dataset, START_EXPNO and the template expno before
# each run; the confirmation dialog shows them in large type, with the voltage and power
# of every point. With D1 300 s, NS 1 for ON and 16 for OFF, and 8 powers, a set takes
# about 3.4 h. powdep_template.py explains every setting.

# ===== Sample and conditions: fill in ALL of these before every run =====
# The run does not start while one of the first five is blank. They make the
# title and go into run.txt.
SAMPLE     = "Diamond P1 center"    # what is packed in the rotor
ROTOR_TYPE = "diamond C1-3"         # "ZrO2", or "diamond" + its name from the rotor log, e.g. "diamond C1-3"
ROTOR_SIZE = "1.3 mm"
MAS_KHZ    = 13                     # spinning rate in kHz (0 = static)
TEMP_K     = 100                    # sample temperature in K, or "RT"
NOTES      = ""                     # optional: anything else worth knowing
# =========================================================================

#RUN_LABEL = "p1"

DATA_DIR       = ""
DATA_NAME      = ""
TEMPLATE_EXPNO = None

START_EXPNO = 700
REPEATS     = 1
OFF_MODE    = "both"

FREQ = None                  # GHz: set before the first run

POWER_FRACTIONS = [0.1, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9, 1.0]   # of the power at 0.4 V
VOLTAGES        = None

D1        = 300
DS        = 0
ON_SCANS  = 1
OFF_SCANS = 16

AWG_SETTLE     = 2
SCAN_OVERHEAD  = 5
POLL_INTERVAL  = 5
MAX_EXTRA_WAIT = 300
POST_ACQ_PAD   = 5
EST_OVERHEAD   = 5
AWG_RETRIES      = 3
MAX_CONSEC_SKIPS = 3

PROCESS_CMDS = ["efp", "absn"]

PEAK_PPM        = 26.0
PEAK_WINDOW_PPM = 10.0
INTENSITY_MODE  = "extreme"
LAUNCH_VIEWER   = True
RESPAWN_VIEWER  = True
