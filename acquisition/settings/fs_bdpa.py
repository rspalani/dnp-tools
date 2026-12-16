# fs_bdpa.py  -  settings for fs.py: DNP frequency profile of a BDPA sample at 527 GHz
#
# Run in TopSpin with:   fs bdpa
# Check the dataset, START_EXPNO and the template expno before each run; the
# confirmation dialog shows them in large type. fs_template.py explains
# every setting. UPPERCASE names are settings, lowercase names are helpers.

# ===== Sample and conditions: fill in ALL of these before every run =====
# The run does not start while one of the first five is blank. They make the
# title and go into run.txt.
SAMPLE     = "BDPA in oTP"          # what is packed in the rotor
ROTOR_TYPE = "diamond"              # "ZrO2", or "diamond" + its name from the rotor log, e.g. "diamond C1-3"
ROTOR_SIZE = "1.3 mm"
MAS_KHZ    = 13                     # spinning rate in kHz (0 = static)
TEMP_K     = 100                    # sample temperature in K, or "RT"
NOTES      = ""                     # optional: anything else worth knowing
# =========================================================================

# Dataset and template expno. Values set here are used; leave DATA_DIR and
# DATA_NAME both "" to use the dataset open in TopSpin when the script starts,
# and TEMPLATE_EXPNO = None to use the expno open in TopSpin as the template.
DATA_DIR       = ""          # e.g. "/opt/nmrdata/rsh"
DATA_NAME      = ""          # e.g. "2610_4"
TEMPLATE_EXPNO = None        # e.g. 10

POWER = 0.4

START_EXPNO    = 250          # first new expno; all planned expnos must be free
REPEATS        = 1

# OFF reference position within each set: "start", "end", "both", or "none"
#   "start" : OFF -> ON points
#   "end"   : ON points -> OFF
#   "both"  : OFF -> ON points -> OFF
#   "none"  : ON points only
OFF_MODE = "both"

# Frequencies (GHz), in acquisition order.
# First-pass estimate (no BDPA data at 527 GHz yet). The BDPA EPR line is
# expected at about 526.25 GHz (+/- ~0.15 GHz), from two anchors:
#  - P1: positive 13C solid-effect lobe at 526.010 GHz = nu_e(P1) - nu_13C
#    (201 MHz at 18.8 T) gives nu_e(P1) ~ 526.21 GHz; g(BDPA) - g(P1)
#    ~ +0.0002 adds ~ +0.05 GHz.
#  - TinyPol: low-frequency edge of the profile at ~525.95 GHz; BDPA sits
#    ~ +0.24 GHz above the AMUPol edge at 250 GHz, i.e. ~ +0.25-0.5 GHz
#    here, depending on how much of that offset scales with field.
# The 1H solid-effect lobes are expected at nu_e -/+ nu_1H (800 MHz).
freqs1 = frange(525.20, 525.70, 0.02)   # nu_e - nu_1H solid-effect lobe (positive)
freqs2 = frange(525.75, 525.95, 0.05)   # baseline
freqs3 = frange(526.00, 526.55, 0.01)   # Overhauser peak, expected near 526.25
freqs4 = frange(526.60, 526.80, 0.05)   # baseline
freqs5 = frange(526.85, 527.35, 0.02)   # nu_e + nu_1H solid-effect lobe (negative)
#FREQS = freqs1 + freqs2 + freqs3 + freqs4 + freqs5
FREQS = frange(525.950, 526.550, 0.020)

# Starting values copied from the nitroxide script; set them for BDPA (1H build-up time)
D1         = 20
DS         = 0         # dummy scans, set on every record
PROFILE_NS = 4
OFF_SCANS  = 16

AWG_SETTLE = 2         # s after each AWG command, before the record is set up

# Record timing (see fs_template.py)
SCAN_OVERHEAD  = 5     # s per scan beyond D1 (saturation block, pulses, acquisition);
                       # sets the expected duration used for the estimate and the deadline
POLL_INTERVAL  = 2     # s between completion checks
MAX_EXTRA_WAIT = 120   # s past the expected end before the run is stopped
POST_ACQ_PAD   = 2     # s after completion, before the next AWG command
EST_OVERHEAD   = 3     # s per record for re/wrpa/parameters and zg start-up
                       # (used only for the time estimate)

AWG_RETRIES      = 3   # attempts per AWG command, 5 s apart
MAX_CONSEC_SKIPS = 3   # ON points skipped in a row (failed 'cw') before the run is stopped

# TopSpin commands run on each record once its acquisition has finished,
# before the next AWG command. Set to [] for no processing.
PROCESS_CMDS = ["efp", "absn"]

# Live plot: intensity of each record, read by dnp_viewer.py from pdata/1/1r
PEAK_PPM        = 0          # centre of the intensity window (ppm); None = whole spectrum
PEAK_WINDOW_PPM = 20.0       # full width of the window (ppm)
INTENSITY_MODE  = "extreme"  # "extreme": largest |value| in the window, sign kept
                             # "max"    : largest value (for magnitude spectra, 'mc')
                             # "sum"    : sum of the points in the window
LAUNCH_VIEWER   = True       # start dnp_viewer.py in the background when the run starts
RESPAWN_VIEWER  = True       # after each record, start it again if no viewer for this
                             # run is running (e.g. its window was closed)
