# fs_nox_17O.py  -  settings for fs.py: DNP frequency profiles directly on 17O, nitroxide sample
#
# Run in TopSpin with:   fs nox_17O
# Check the dataset, START_EXPNO and the template expno before each run; the
# confirmation dialog shows them in large type. fs_template.py explains
# every setting. UPPERCASE names are settings, lowercase names are helpers.

# ===== Sample and conditions: fill in ALL of these before every run =====
# The run does not start while one of the first five is blank. They make the
# title and go into run.txt.
SAMPLE     = "m-tinypol (low) in 17O dnp-juice" # what is packed in the rotor
ROTOR_TYPE = "ZrO2"                 # "ZrO2", or "diamond" + its name from the rotor log, e.g. "diamond C1-3"
ROTOR_SIZE = "1.3 mm"
MAS_KHZ    = 15                     # spinning rate in kHz (0 = static)
TEMP_K     = ""                     # sample temperature in K, or "RT"
NOTES      = ""                     # optional: anything else worth knowing
# =========================================================================

# Dataset and template expno. Values set here are used; leave DATA_DIR and
# DATA_NAME both "" to use the dataset open in TopSpin when the script starts,
# and TEMPLATE_EXPNO = None to use the expno open in TopSpin as the template.
DATA_DIR       = "/opt/nmrdata/matthey"          # e.g. "/opt/nmrdata/wiesnern"
DATA_NAME      = "20261203(fp)"          # e.g. "2610_4"
TEMPLATE_EXPNO = 1        # e.g. 10

POWER = 0.4

START_EXPNO    = 100          # first new expno; all planned expnos must be free
REPEATS        = 2           # sets; each set occupies its own block of expnos

# OFF reference position within each set: "start", "end", "both", or "none"
#   "start" : OFF -> ON points
#   "end"   : ON points -> OFF
#   "both"  : OFF -> ON points -> OFF
#   "none"  : ON points only
OFF_MODE = "both"

# Frequencies (GHz): step spacing in the active range, tail_step on both tails
freq_start   = 526.0
freq_stop    = 528.0
active_start = 526.5
active_stop  = 527.5
step         = 0.010
tail_step    = 0.050
FREQS = (
    [freq_start + i * tail_step
     for i in range(int(round((active_start - freq_start) / tail_step)))]
    + [active_start + i * step
       for i in range(int(round((active_stop - active_start) / step)) + 1)]
    + [active_stop + i * tail_step
       for i in range(1, int(round((freq_stop - active_stop) / tail_step)) + 1)]
)

D1         = 3
DS         = 0         # dummy scans, set on every record
PROFILE_NS = 64
OFF_SCANS  = 64

AWG_SETTLE = 2         # s after each AWG command, before the record is set up

# Record timing (see fs_template.py)
SCAN_OVERHEAD  = 0.01     # s per scan beyond D1 (saturation block, pulses, acquisition);
                       # sets the expected duration used for the estimate and the deadline
POLL_INTERVAL  = 2     # s between completion checks
MAX_EXTRA_WAIT = 120   # s past the expected end before the run is stopped
POST_ACQ_PAD   = 5     # s after completion, before the next AWG command
EST_OVERHEAD   = 5     # s per record for re/wrpa/parameters and zg start-up
                       # (used only for the time estimate)

AWG_RETRIES      = 3   # attempts per AWG command, 5 s apart
MAX_CONSEC_SKIPS = 3   # ON points skipped in a row (failed 'cw') before the run is stopped

# TopSpin commands run on each record once its acquisition has finished,
# before the next AWG command. Set to [] for no processing.
PROCESS_CMDS = ["efp", "absn"]

# Live plot: intensity of each record, read by dnp_viewer.py from pdata/1/1r
PEAK_PPM        = None       # centre of the intensity window (ppm); None = whole spectrum
PEAK_WINDOW_PPM = -34.0       # full width of the window (ppm)
INTENSITY_MODE  = "extreme"  # "extreme": largest |value| in the window, sign kept
                             # "max"    : largest value (for magnitude spectra, 'mc')
                             # "sum"    : sum of the points in the window
LAUNCH_VIEWER   = True       # start dnp_viewer.py in the background when the run starts
RESPAWN_VIEWER  = True       # after each record, start it again if no viewer for this
                             # run is running (e.g. its window was closed)
