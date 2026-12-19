#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
awg_powercal.py  -  measure the 527 GHz source power against the AWG drive voltage at
several frequencies, reading the Ophir Vega power meter off a webcam picture on screen.

A stopgap until the Vega is read over its RS232 port. The webcam page (mipcm.com) must be
open in a browser on this computer, with the Vega display visible and not covered by other
windows while the scan runs. The script takes a screenshot of one fixed screen box around
the Vega's number and unit (the Vega autoranges between uW and mW), reads it and converts
to mW. Every crop is saved next to its value, so any reading can be checked by eye.

Before a scan: TURN OFF THE ROOM LIGHTS. A reflection of the ceiling lights on the Vega
display turned a 3 into a 2 in a test; with the lights off the camera switches to its
grey night picture, which reads well. Show the video large (full screen if possible).
/opt/dnptools/powercal_sample.png shows a good picture with the box drawn as 'pick' wants
it: around the number and the unit, with room on the left for a longer number (the number
grows and the unit moves as the range changes), above the range text under the unit.

Run it in a terminal on bruk800wb (plain python3, not TopSpin), as nmrsu:

    python3 /opt/dnptools/awg_powercal.py pick
        Takes a screenshot and opens it: drag one box around the Vega's number and unit,
        close the window. The box is saved in ~/.awg_powercal.json and used until it is
        picked again (pick again after moving or resizing the browser window).

    python3 /opt/dnptools/awg_powercal.py test
        Reads the meter once from the saved box and prints the value; the crop is saved in
        /tmp/awg_powercal_test.png. Sends nothing to the AWG.

    python3 /opt/dnptools/awg_powercal.py scan [FREQ_FILE] [options]
        For each frequency in FREQ_FILE (default /opt/dnptools/powercal_freqs.txt):
        'stop', read the zero, then 'cw <freq> <V>' for each drive voltage in turn, reading
        the meter after each, then 'stop' and a second zero. 'stop' is sent at the end and
        on Ctrl-C. Refuses to start while a DNP run is in progress, or if the meter can't
        be read from the box.
        Options:
          --mv 100,150,...    drive voltages in mV (default: those of awg_power_cal.txt)
          --settle 10         s to wait after each AWG command before the first reading
          --out DIR           output folder (default /opt/nmrdata/powercal/<date-time>)
          --awg-cap 450       the AWG server's drive limit in mV, if its status port does not
                              answer (the DNP monitor holds it while it runs)
          --dry-run           print the AWG commands instead of sending them (still reads)
          --force             start even if a DNP run seems to be in progress

Output folder:
    readings.csv        every point: frequency, label, mV, value, zero, net value (all mW),
                        the readings as shown (number and unit)
    cal_<freq>.txt      one table per frequency in the format of awg_power_cal.txt (net mW)
    powercal.png        power against drive voltage (absolute and divided by P(400 mV)),
                        and P(400 mV) against frequency
    crops/              the screen crop behind every reading
    scan.log            what was sent and read, with times

Reading a point: after 'cw' (or 'stop' for a zero) it waits --settle s (default 10), then
takes 3 readings 1 s apart; the point is the median of the readable ones. It is 'ok' if at
least 2 are readable and they agree within 2 % (or 0.05 uW), 'unstable' (kept, but left out
of the cal tables) if they do not, 'unreadable' if fewer than 2 could be read. A point lower than the one at the previous voltage is
marked in the 'check' column (a misread digit, e.g. 5 read as 3); look at its crop.
How the box is read: the digits are the tallest dark shapes; tesseract reads them, and where
a digit's shape clearly matches a font digit (the Vega's 1 is often read as 4 by tesseract)
that match decides. The decimal point is placed from where the small dot sits between the
digits (tesseract tends to drop it). The unit is what lies right of the digits: if part of it
hangs below the digits' baseline it is uW (the tail of the micro sign), else mW. A shape
cut by the box edge makes the reading unreadable rather than wrong. Make the video bigger
(full screen) if 'test' reads it wrong.
The zero is read with the source stopped before and after each frequency; the net value is
the reading minus the zero interpolated in time between the two.
"""
from __future__ import print_function

import csv
import datetime
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

DNPTOOLS        = "/opt/dnptools"
AWG_PYTHON      = "python"                          # as in dnp_core.py
AWG_CMD_PATH    = DNPTOOLS + "/awg_cmd.py"
POWER_CAL_PATH  = DNPTOOLS + "/awg_power_cal.txt"
FREQ_FILE       = DNPTOOLS + "/powercal_freqs.txt"
SAMPLE_PATH     = DNPTOOLS + "/powercal_sample.png"
ACTIVE_PATH     = "/opt/nmrdata/dnp_active.json"    # a DNP run in progress (dnp_core.py)
ACTIVE_STALE_S  = 600
OUT_ROOT        = "/opt/nmrdata/powercal"
REGION_PATH     = os.path.expanduser("~/.awg_powercal.json")

DEFAULT_MV      = [100, 150, 200, 250, 300, 350, 400, 420, 440, 450]
MAX_MV          = 450                               # awg_dnp_server.m (527 setup) caps 'cw' at
                                                    # 0.45 V from awg-dnp-server PR 4 (0.4 V
                                                    # before); the cap in use is read from its
                                                    # status port before a scan (see awg_cap_mv)
STATUS_PORT     = 1235
SETTLE_S        = 10.0
READ_INTERVAL_S = 1.0
N_READS         = 3                                 # readings per point, after SETTLE_S
REL_TOL         = 0.02
ABS_TOL         = 5e-5                              # mW
AWG_RETRIES     = 3

TESSERACT       = "tesseract"
OCR_SCALE       = 4                                 # the crop is enlarged this much for OCR


# ---------------------------------------------------------------- screen and OCR -----

def grab_screen():
    """The whole screen as a PIL image (RGB)."""
    from PIL import Image
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab()                      # X11 since Pillow 7.1
        if img is not None:
            return img.convert("RGB")
    except Exception:
        pass
    tmp = tempfile.mktemp(suffix=".png")
    try:
        if shutil.which("import"):                  # ImageMagick
            subprocess.check_call(["import", "-silent", "-window", "root", tmp])
        elif shutil.which("xwd") and shutil.which("convert"):
            subprocess.check_call("xwd -root -silent | convert xwd:- %s" % tmp, shell=True)
        else:
            raise RuntimeError("no way to take a screenshot: Pillow ImageGrab failed and "
                               "neither 'import' nor 'xwd' + 'convert' is installed")
        return Image.open(tmp).convert("RGB")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def load_region():
    """(x, y, w, h) of the box around the Vega's number and unit."""
    try:
        with open(REGION_PATH) as fh:
            r = json.load(fh)["display"]
        return tuple(int(r[c]) for c in "xywh")
    except Exception:
        sys.exit("No screen box saved yet (or one from the older two-box version): run  "
                 "python3 %s pick  first." % sys.argv[0])


def grab_region(region):
    """The box's crop from a fresh screenshot."""
    x, y, w, h = region
    return grab_screen().crop((x, y, x + w, y + h))


def prepare_for_ocr(crop):
    """Grey, enlarged, black text on white, as tesseract likes it."""
    from PIL import Image, ImageOps
    g = ImageOps.autocontrast(crop.convert("L"))
    g = g.resize((g.width * OCR_SCALE, g.height * OCR_SCALE), Image.LANCZOS)
    hist = g.histogram()
    thr = otsu(hist)
    bw = g.point(lambda v: 255 if v > thr else 0)
    # the background is the majority: make it white
    if sum(hist[:thr + 1]) > sum(hist[thr + 1:]):
        bw = ImageOps.invert(bw)
    return ImageOps.expand(bw, border=20, fill=255)


def otsu(hist):
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    w0 = s0 = 0.0
    best, thr = -1.0, 127
    for t in range(256):
        w0 += hist[t]
        if w0 == 0:
            continue
        w1 = total - w0
        if w1 == 0:
            break
        s0 += t * hist[t]
        m0 = s0 / w0
        m1 = (sum_all - s0) / w1
        between = w0 * w1 * (m0 - m1) ** 2
        if between > best:
            best, thr = between, t
    return thr


DIGIT_TEMPLATES = [   # (digit, width/height, 16x24 bitmap as hex), from Liberation Sans, FreeSans, DejaVu Sans
    ("0", 0.694, "07e01ff83e78381c700e700e700ee006e007e007e007e007e007e007e007e007e00e700e700e701c381c1e781ff007e0"),
    ("1", 0.627, "03c00fc01fc07fc071c061c001c001c001c001c001c001c001c001c001c001c001c001c001c001c001c0ffffffffffff"),
    ("2", 0.655, "07f01ff83ffc781ef00ef00f000f000e000e001e001c0038007001e003c007800f001e003c0078007000ffffffffffff"),
    ("3", 0.682, "07e01ff83e7c781e700e700e000e000e000e001c03f803f003f8003c000e000f00072007e007700f781e3ffe1ff807f0"),
    ("4", 0.747, "0038007800f800f801f801b803b8073806380e380c381c383838303870386038ffffffffffff00380038003800380038"),
    ("5", 0.690, "3ffe3ffe7ffc70007000700070007000700077f07ffc7c3e700e000f0007000700070007600ff00e781e3efc1ff80fe0"),
    ("6", 0.659, "07f00ff81f7c3c1e380e70007000e000e080e7f8effcf81ef00ef00fe007e007e0077007700f700e381e3e7c0ff807e0"),
    ("7", 0.663, "ffffffffffff000e000e001c003800380070007000e000e001c001c00380038003800700070007000700070007000f00"),
    ("8", 0.671, "0fe01ff83c3c701e700e700e700e700e700e381c1ff80ff03e7c781e700ee007e007e007e007f00f700e7c3c1ff80ff0"),
    ("9", 0.671, "07e01ff03e78781c701ef00ee00ee00ee00fe00ff00f700f781f3fff1fe70787000e000e000e701c783c3ef81ff00fc0"),
    ("0", 0.636, "07e00ff81ffc3c3c781e700e700ef00fe007e007e007e007e007e007e007e007e007700e700e781e381c3efc1ff807e0"),
    ("1", 0.353, "000f001f003f00ff7fffffffffff003f003f003f003f003f003f003f003f003f003f003f003f003f003f003f003f003f"),
    ("2", 0.682, "07e01ff83ffc3c1e780e700f700770070007000f000e003c007801f007e00f801e003c0078007000f000ffffffffffff"),
    ("3", 0.659, "07e01ff83ffc381e700e700e700e000e000e003c01f803f801fc000e000f00070007e007f007700e781e3ffc1ff807e0"),
    ("4", 0.706, "00300070007000f001f001f003b0073006300e301c30183038307030e030e078ffffffff007800300030003000300030"),
    ("5", 0.659, "3ffe3ffe3ffc3800380030003000700077f07ff87c7c701e000e000f0007000700070007e00ff00e781c3ffc1ff80fe0"),
    ("6", 0.648, "03e00ff81ffc3c1e380e700e70007000e000e7f0eff8ff7cf81ef00ff007e007e007e007700f700e381e3ffc1ff807e0"),
    ("7", 0.682, "ffffffffffff000e000c001c003800300070006000e000c001c00180038003800700070007000e000e000e000e001c00"),
    ("8", 0.659, "07e01ff83ffc381c700e700e700e700e381c3e7c1ff81ff83c3c781ef00fe007e007e007e007700e781e3ffc1ff807e0"),
    ("9", 0.659, "07e01ff83ffc783c701ef00ee00ee007e00fe00ff00f781f3eff1ff70fc7000e000e000e700e701c783c3ff81ff00fc0"),
    ("0", 0.681, "07e00ff01e78381c381e700e700e700ff007e007e007e007e007e007e007f007700f700e700e781e381c1e780ff007e0"),
    ("1", 0.609, "1fc0ffc0ffc003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003c003e07fff7fff"),
    ("2", 0.640, "0fe07ff8fcfce01e000e000f000f000f000f000e001e003c007800f001e003c007800f001e003c007800f800ffffffff"),
    ("3", 0.637, "1fe07ff8787c401e000e000e000e000e001e007c0ff00ff8003c001e000f000700070007000f000e801ef8fcfff83fe0"),
    ("4", 0.747, "007800f800f801f803b80338073806380e380c381c38383830387038e038e038ffffffff003800380038003800380038"),
    ("5", 0.640, "7ffc7ffc7800700070007000700070007fe07ff8707c001e000e000f000f00070007000f000f001ec03ef8fcfff83fe0"),
    ("6", 0.670, "03f807fc1f1c1c003800700070007000e3f0eff8fe3cf81ef80ef00ff007f007f0077007700f780e381e1e7c0ff807e0"),
    ("7", 0.667, "ffffffff001e001e001e001c003c003800380078007000f000e000e001e001c003c003c003800780070007000f000e00"),
    ("8", 0.670, "0fe01ff83e7c781e700e700e700e700e701e3c3c1ff80ff03e7c781ef00ee00fe007e007e00ff00e781e7e7c1ff80ff0"),
    ("9", 0.670, "07e01ff03e78781c700ef00ee00ee00fe00fe00ff00f700f781f3c7f1ff70fc7000f000e000e001c003c38f83ff01fc0"),
]


TW, TH = 16, 24
_TEMPLATES = []


def _templates():
    if not _TEMPLATES:
        for d, ar, hx in DIGIT_TEMPLATES:
            bits = bin(int(hx, 16))[2:].zfill(TW * TH)
            _TEMPLATES.append((d, ar, [int(c) for c in bits]))
    return _TEMPLATES


def classify_digit(bw, blob):
    """(best digit, margin to the next-best digit) by comparing the blob, scaled to 16x24,
    with digits of three plain sans fonts (close to the Vega's), plus its width/height."""
    from PIL import Image
    c = bw.crop((blob[0], blob[1], blob[2], blob[3]))
    ar = c.width / float(c.height)
    v = [1 if p < 128 else 0 for p in c.resize((TW, TH), Image.BILINEAR).getdata()]
    best = {}
    for d, tar, t in _templates():
        dist = sum(a != b for a, b in zip(v, t)) / float(TW * TH) + 0.25 * abs(math.log(ar / tar))
        if dist < best.get(d, 9):
            best[d] = dist
    r = sorted((dist, d) for d, dist in best.items())
    return r[0][1], r[1][0] - r[0][0]


TEMPLATE_SURE = 0.1        # margin above which the template match overrides tesseract


NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def tesseract(crop, whitelist=None):
    img = prepare_for_ocr(crop)
    tmp = tempfile.mktemp(suffix=".png")
    img.save(tmp)
    cmd = [TESSERACT, tmp, "stdout", "--psm", "7"]
    if whitelist:
        cmd += ["-c", "tessedit_char_whitelist=" + whitelist]
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL).decode("utf-8", "replace")
    except OSError:
        sys.exit("tesseract is not installed (sudo zypper install tesseract-ocr "
                 "tesseract-ocr-traineddata-english)")
    finally:
        os.remove(tmp)
    return out.strip().replace(" ", "")


UNIT_MW = {"nW": 1e-6, "uW": 1e-3, "mW": 1.0, "W": 1e3}


def components(bw):
    """Connected dark blobs of a black-on-white image (PIL '1' or 'L'), as
    (x0, y0, x1, y1, n_pixels), x1/y1 exclusive. 8-connected; small images only."""
    w, h = bw.size
    px = bw.load()
    seen = [[False] * w for _ in range(h)]
    out = []
    for y in range(h):
        for x in range(w):
            if seen[y][x] or px[x, y] >= 128:
                continue
            stack = [(x, y)]
            seen[y][x] = True
            x0 = x1 = x
            y0 = y1 = y
            n = 0
            while stack:
                cx, cy = stack.pop()
                n += 1
                x0, x1, y0, y1 = min(x0, cx), max(x1, cx), min(y0, cy), max(y1, cy)
                for dy in (-1, 0, 1):
                    ny = cy + dy
                    if ny < 0 or ny >= h:
                        continue
                    for dx in (-1, 0, 1):
                        nx = cx + dx
                        if 0 <= nx < w and not seen[ny][nx] and px[nx, ny] < 128:
                            seen[ny][nx] = True
                            stack.append((nx, ny))
            out.append((x0, y0, x1 + 1, y1 + 1, n))
    return out


def find_glyphs(bw):
    """(digit-height blobs sorted by x, all blobs). Digits are blobs at least half as tall
    as the tallest; specks are ignored."""
    blobs = [b for b in components(bw) if b[4] >= 4]
    if not blobs:
        return [], []
    hmax = max(b[3] - b[1] for b in blobs)
    tall = sorted([b for b in blobs if (b[3] - b[1]) >= 0.5 * hmax], key=lambda b: b[0])
    return tall, blobs


def decimal_position(bw):
    """Number of digits before the decimal point, from where a small blob sits on the
    baseline between two digits; None if there is no such blob."""
    tall, blobs = find_glyphs(bw)
    if len(tall) < 2:
        return None, len(tall)
    hd = sorted(b[3] - b[1] for b in tall)[len(tall) // 2]
    # the camera looks at the display at an angle: the baseline is a sloped line through
    # the bottoms of the digits (least squares)
    xs = [0.5 * (t[0] + t[2]) for t in tall]
    ys = [t[3] for t in tall]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    for b in blobs:
        bh, bwid = b[3] - b[1], b[2] - b[0]
        if bh > 0.3 * hd or bwid > 0.3 * hd or bh < 0.05 * hd:
            continue
        cx = 0.5 * (b[0] + b[2])
        if abs(b[3] - (my + slope * (cx - mx))) > 0.15 * hd:   # must sit on the baseline
            continue
        left = [t for t in tall if 0.5 * (t[0] + t[2]) < cx]
        if 0 < len(left) < len(tall):
            return len(left), len(tall)
    return None, len(tall)


def baseline(tall):
    """(mean x, mean bottom, slope) of the least-squares line through the digits' bottoms."""
    xs = [0.5 * (t[0] + t[2]) for t in tall]
    ys = [t[3] for t in tall]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return mx, my, slope


def read_display(crop):
    """Read number and unit from ONE box around both (the number's width and the unit's
    position change with the value). Returns (value in mW or None, number, unit, how).
    The digits are the tall blobs (blobs touching the box edge, such as the display's
    frame, are ignored); tesseract reads the number from just their span. The unit is
    whatever lies right of the last digit and rises above the digits' baseline (the small
    range text under it does not); at webcam resolution its letters break into pieces, so
    it is not segmented: if any of it hangs below the baseline it is uW (the micro sign's
    tail), else mW. (The source is never in the nW or W ranges.)"""
    bw = prepare_for_ocr(crop)
    W, H = bw.size
    m = 22                                          # prepare_for_ocr adds a 20 px border
    allb = [b for b in components(bw) if b[4] >= 4]
    inside = lambda b: b[0] > m and b[1] > m and b[2] < W - m and b[3] < H - m
    blobs = [b for b in allb if inside(b)]
    if not blobs:
        return None, None, None, "nothing dark inside the box"
    hmax = max(b[3] - b[1] for b in blobs)
    tall = sorted([b for b in blobs if (b[3] - b[1]) >= 0.6 * hmax], key=lambda b: b[0])
    hd = sorted(t[3] - t[1] for t in tall)[len(tall) // 2]
    # a digit-sized blob cut by the box edge: the box does not hold the whole number
    for b in allb:
        bh, bwid = b[3] - b[1], b[2] - b[0]
        if not inside(b) and 0.3 * hd <= bh <= 1.3 * hd and 0.25 * hd <= bwid <= 1.2 * hd:
            return None, None, None, "the box cuts through a digit or the unit: draw it larger"
    if len(tall) > 1:
        mx, my, slope = baseline(tall)
    else:
        mx, my, slope = 0.5 * (tall[0][0] + tall[0][2]), tall[0][3], 0.0
    base = lambda x: my + slope * (x - mx)
    x_end = max(t[2] for t in tall)
    pad = 0.15 * hd
    x0 = max(0, int((tall[0][0] - pad - 20) / OCR_SCALE))
    x1 = min(crop.width, int((x_end + pad - 20) / OCR_SCALE) + 1)
    y0 = max(0, int((min(t[1] for t in tall) - 2 * pad - 20) / OCR_SCALE))
    y1 = min(crop.height, int((max(t[3] for t in tall) + 2 * pad - 20) / OCR_SCALE) + 1)
    num, ntext = ocr_number(crop.crop((x0, y0, x1, y1)))
    unit_blobs = [b for b in blobs if b not in tall and b[0] >= x_end - 0.05 * hd
                  and b[1] < base(0.5 * (b[0] + b[2])) - 0.15 * hd     # rises above baseline
                  and (b[3] - b[1]) <= 0.9 * hd]
    if not unit_blobs:
        unit, why = None, "no unit right of the digits"
    else:
        below = max(b[3] - base(0.5 * (b[0] + b[2])) for b in unit_blobs)
        unit = "uW" if below > 0.07 * hd else "mW"
        why = "%d unit pieces, lowest %.2f digit heights below the baseline" % (
            len(unit_blobs), below / hd)
    how = "number '%s', unit %s (%s)" % (ntext, unit or "?", why)
    if num is None or unit is None:
        return None, num, unit, how
    return num * UNIT_MW[unit], num, unit, how


def ocr_number(crop):
    """(value or None, raw OCR text)."""
    text = tesseract(crop, "0123456789.-")
    # tesseract often drops a small decimal point: place it from the blob geometry instead
    digits = re.sub(r"[^0-9]", "", text)
    bwimg = prepare_for_ocr(crop)
    pos, ndig = decimal_position(bwimg)
    if digits and len(digits) == ndig:
        # tesseract mixes up some digits (a Vega 1 is often read as 4): where the shape
        # match to font digits is clear, it decides
        tall, _ = find_glyphs(bwimg)
        fixed = []
        for dch, blob in zip(digits, tall):
            tdig, margin = classify_digit(bwimg, blob)
            fixed.append(tdig if margin > TEMPLATE_SURE else dch)
        digits = "".join(fixed)
        neg = text.startswith("-")
        text = ("-" if neg else "") + (digits if pos is None else digits[:pos] + "." + digits[pos:])
    elif digits:
        return None, text + " (digit count %d != %d blobs)" % (len(digits), ndig)
    found = NUMBER.findall(text)
    if not found:
        return None, text
    best = max(found, key=len)
    try:
        return float(best), text
    except ValueError:
        return None, text


# ---------------------------------------------------------------------- the AWG -----

def awg(cmd, dry, log):
    if dry:
        log("AWG (dry run, not sent): '%s'" % cmd)
        return True
    for attempt in range(1, AWG_RETRIES + 1):
        log("AWG -> '%s'%s" % (cmd, "" if attempt == 1 else "  (attempt %d)" % attempt))
        try:
            subprocess.check_call([AWG_PYTHON, AWG_CMD_PATH, cmd],
                                  stdout=subprocess.DEVNULL)
            return True
        except Exception as ex:
            log("AWG command failed: '%s'  [%s]" % (cmd, ex))
            if attempt < AWG_RETRIES:
                time.sleep(5)
    return False


def awg_cap_mv():
    """The AWG server's drive ceiling in mV (amp_max_v on its status port), or None if the
    status port does not answer. The host is the one in awg_cmd.py."""
    import socket
    try:
        host = None
        with open(AWG_CMD_PATH) as fh:
            for line in fh:
                m = re.match(r"\s*HOST\s*=\s*['\"]([^'\"]+)['\"]", line)
                if m:
                    host = m.group(1)
        s = socket.create_connection((host, STATUS_PORT), 5)
        s.settimeout(5)
        s.sendall(b"status\n")
        buf = b""
        while b"\n" not in buf:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
        s.close()
        return int(round(1000 * float(json.loads(buf.decode("utf-8").splitlines()[0])["amp_max_v"])))
    except Exception:
        return None


def run_in_progress():
    try:
        if time.time() - os.path.getmtime(ACTIVE_PATH) > ACTIVE_STALE_S:
            return None
        with open(ACTIVE_PATH) as fh:
            return json.load(fh)
    except Exception:
        return None


# --------------------------------------------------------------------- reading -----

def close(a, b):
    return abs(a - b) <= max(ABS_TOL, REL_TOL * max(abs(a), abs(b)))


def read_point(region, crop_base, log):
    """Take N_READS readings, READ_INTERVAL_S apart. Returns (median of the readable ones or
    None, status, list of (time, value, text)): 'ok' if at least 2 are readable and all of
    those agree within 2 %, 'unstable' if they do not, 'unreadable' if fewer than 2 are
    readable. Crops go to crop_base_<n>.png."""
    reads = []
    for n in range(1, N_READS + 1):
        if n > 1:
            time.sleep(READ_INTERVAL_S)
        t = time.time()
        crop = grab_region(region)
        crop.save("%s_%d.png" % (crop_base, n))
        val, num, unit, how = read_display(crop)
        shown = "%s %s" % ("?" if num is None else "%g" % num, unit or "?")
        reads.append((t, val, shown))
        log("    read %d: %s  (%s)" % (n, shown, how))
    valid = sorted(r[1] for r in reads if r[1] is not None)
    if len(valid) < 2:
        return (valid[0] if valid else None), "unreadable", reads
    med = valid[len(valid) // 2] if len(valid) % 2 else 0.5 * (valid[len(valid) // 2 - 1] + valid[len(valid) // 2])
    status = "ok" if close(valid[0], valid[-1]) else "unstable"
    return med, status, reads


def read_freq_file(path):
    out = []
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            out.append((float(parts[0]), parts[1].strip() if len(parts) > 1 else ""))
    if not out:
        sys.exit("no frequencies in %s" % path)
    return out


def cal_mv_list():
    """The drive voltages of awg_power_cal.txt, else DEFAULT_MV."""
    mv = []
    try:
        with open(POWER_CAL_PATH) as fh:
            for line in fh:
                s = line.split("#")[0].split()
                if len(s) >= 2 and "=" not in line.split("#")[0]:
                    try:
                        mv.append(int(round(float(s[0]))))
                    except ValueError:
                        pass
    except (IOError, OSError):
        pass
    return sorted(set(mv)) or list(DEFAULT_MV)


# ---------------------------------------------------------------------- output -----

def write_cal_tables(out_dir, rows, unit):
    by_f = {}
    for r in rows:
        by_f.setdefault((r["freq_GHz"], r["label"]), []).append(r)
    for (f, label), pts in by_f.items():
        path = os.path.join(out_dir, "cal_%.3f.txt" % f)
        if os.path.exists(path):                    # the same frequency twice in the list
            path = os.path.join(out_dir, "cal_%.3f_%s.txt"
                                % (f, re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-")))
        with open(path, "w") as fh:
            fh.write("# source power against AWG drive voltage, measured with awg_powercal.py\n")
            fh.write("# %s  %s\n" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), label))
            fh.write("# net = Vega reading minus the zero (source stopped), in %s;\n" % unit)
            fh.write("# points marked unstable/unreadable in readings.csv are left out\n")
            fh.write("freq_GHz = %.3f\n# mV    %s\n" % (f, unit))
            for r in sorted(pts, key=lambda r: r["mV"]):
                if r["status"] == "ok" and r["net"] != "":
                    fh.write("%-7d %.3g\n" % (r["mV"], r["net"]))


def plot(out_dir, rows, unit):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as ex:
        print("no plot (matplotlib: %s)" % ex)
        return
    curves = {}
    for r in rows:
        if r["status"] == "ok" and r["net"] != "":
            curves.setdefault((r["freq_GHz"], r["label"]), []).append((r["mV"], r["net"]))
    if not curves:
        return
    fig, ax = plt.subplots(1, 3, figsize=(16, 5))
    p400 = []
    for (f, label), pts in sorted(curves.items()):
        pts.sort()
        mv = [p[0] for p in pts]
        pw = [p[1] for p in pts]
        name = "%.3f %s" % (f, label)
        ax[0].plot(mv, pw, "o-", ms=3, label=name)
        ref = dict(pts).get(400)
        if ref:
            ax[1].plot(mv, [p / ref for p in pw], "o-", ms=3, label=name)
            p400.append((f, ref, label))
    ax[0].set_xlabel("AWG drive (mV)")
    ax[0].set_ylabel("power (%s, zero subtracted)" % unit)
    ax[0].legend(fontsize=7)
    ax[1].set_xlabel("AWG drive (mV)")
    ax[1].set_ylabel("P / P(400 mV)")
    if p400:
        p400.sort()
        ax[2].plot([p[0] for p in p400], [p[1] for p in p400], "o")
        for f, v, label in p400:
            ax[2].annotate(label, (f, v), fontsize=6, xytext=(3, 3),
                           textcoords="offset points")
    ax[2].set_xlabel("frequency (GHz)")
    ax[2].set_ylabel("P(400 mV) (%s)" % unit)
    for a in ax:
        a.grid(alpha=0.3)
    fig.suptitle("Source power calibration  %s" % os.path.basename(out_dir))
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "powercal.png"), dpi=120)
    plt.close(fig)


# ------------------------------------------------------------------- commands -----

def pick_box(img, title):
    import matplotlib.pyplot as plt
    from matplotlib.widgets import RectangleSelector
    box = {}

    def on_select(e1, e2):
        x0, x1 = sorted([e1.xdata, e2.xdata])
        y0, y1 = sorted([e1.ydata, e2.ydata])
        box.update(x=int(x0), y=int(y0), w=int(x1 - x0), h=int(y1 - y0))
        print("box: x=%(x)d y=%(y)d w=%(w)d h=%(h)d  (close the window to keep it)" % box)

    fig, ax = plt.subplots(figsize=(14, 8))
    ax.imshow(img)
    ax.set_title(title + "; zoom with the toolbar first if needed; close the window to keep it")
    sel = RectangleSelector(ax, on_select, useblit=True, interactive=True)
    plt.show()
    del sel
    if not box or box["w"] < 4 or box["h"] < 4:
        sys.exit("no box drawn; nothing saved")
    return box


def cmd_pick():
    print("Turn off the room lights (glare on the display causes misreads) and show the "
          "video large.\nExample of the box: %s" % SAMPLE_PATH)
    print("Taking a screenshot in 3 s: bring the webcam page to the front.")
    time.sleep(3)
    img = grab_screen()
    box = pick_box(img, "Drag ONE box around the Vega's number AND its unit, with room for "
                        "longer numbers on the left; not the range text under the unit")
    with open(REGION_PATH, "w") as fh:
        json.dump({"display": box}, fh)
    print("saved in %s" % REGION_PATH)
    cmd_test()


def cmd_test():
    region = load_region()
    crop = grab_region(region)
    crop.save("/tmp/awg_powercal_test.png")
    prepare_for_ocr(crop).save("/tmp/awg_powercal_test_ocr.png")
    val, num, unit, how = read_display(crop)
    print("read: %s   (%s)" % ("unreadable" if val is None else "%g %s = %.5g mW" % (num, unit, val), how))
    print("crop: /tmp/awg_powercal_test.png (what the reader sees: /tmp/awg_powercal_test_ocr.png)")


def cmd_scan(args):
    freq_file, mv_list, settle, out_dir, dry, force = FREQ_FILE, None, SETTLE_S, None, False, False
    unit = "mW"
    awg_cap = None
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--mv":
            mv_list = [int(v) for v in args[i + 1].split(",") if v.strip()]
            i += 1
        elif a == "--settle":
            settle = float(args[i + 1]); i += 1
        elif a == "--out":
            out_dir = args[i + 1]; i += 1
        elif a == "--awg-cap":
            awg_cap = int(args[i + 1]); i += 1
        elif a == "--dry-run":
            dry = True
        elif a == "--force":
            force = True
        elif a.startswith("-"):
            sys.exit("unknown option %s" % a)
        else:
            freq_file = a
        i += 1

    freqs = read_freq_file(freq_file)
    mv_list = mv_list or [v for v in cal_mv_list() if v <= MAX_MV]
    too_high = [v for v in mv_list if v > MAX_MV or v <= 0]
    if too_high:
        sys.exit("drive voltages out of range (1-%d mV; the AWG server clamps above): %s"
                 % (MAX_MV, too_high))
    if not dry:
        cap = awg_cap if awg_cap else awg_cap_mv()
        if cap is None:
            # the status port takes one client at a time, and a running DNP monitor holds it
            print("The AWG status port did not answer (the DNP monitor keeps it busy while it "
                  "runs), so the server's drive limit is unknown.")
            ans = ""
            if sys.stdin.isatty():
                ans = input("Is the AWG server the updated one that allows 450 mV? [y/N] ")
            cap = MAX_MV if ans.strip().lower().startswith("y") else 400
            print("Using a limit of %d mV." % cap)
        above = [v for v in mv_list if v > cap]
        if above:
            print("The AWG server caps 'cw' at %d mV, so %s mV would come out at %d mV: "
                  "left out. (Update awg_dnp_server.m on the AWG PC to reach 450 mV.)"
                  % (cap, ",".join(str(v) for v in above), cap))
            mv_list = [v for v in mv_list if v <= cap]
    region = load_region()
    val, num, unit, how = read_display(grab_region(region))
    if val is None:
        sys.exit("The meter cannot be read from the saved box (%s); nothing sent. Run  "
                 "python3 %s pick  again (one box around number and unit, see %s)."
                 % (how, sys.argv[0], SAMPLE_PATH))
    print("Meter reads %g %s now; starting." % (num, unit))
    act = run_in_progress()
    if act and not force:
        sys.exit("A DNP run is in progress (%s); not starting. --force to override."
                 % act.get("run", act.get("name", "?")))

    out_dir = out_dir or os.path.join(OUT_ROOT, datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    crops = os.path.join(out_dir, "crops")
    os.makedirs(crops)
    logfh = open(os.path.join(out_dir, "scan.log"), "a")

    def log(msg):
        line = "[%s] %s" % (datetime.datetime.now().strftime("%H:%M:%S"), msg)
        print(line)
        sys.stdout.flush()
        logfh.write(line + "\n")
        logfh.flush()

    n_pts = len(freqs) * len(mv_list)
    est = len(freqs) * (len(mv_list) + 2) * (settle + 2.5)
    log("%d frequencies x %d voltages (%s mV), settle %g s; about %d min%s"
        % (len(freqs), len(mv_list), ",".join(str(v) for v in mv_list), settle,
           est / 60 + 1, "  [DRY RUN]" if dry else ""))
    log("output: %s" % out_dir)

    rows = []
    fields = ["freq_GHz", "label", "mV", "value", "zero", "net", "status", "check", "time",
              "n_reads", "reads", "crop"]
    csv_fh = open(os.path.join(out_dir, "readings.csv"), "w")
    writer = csv.DictWriter(csv_fh, fieldnames=fields)
    csv_fh.write("# awg_powercal.py  unit=%s  settle_s=%g  %s\n"
                 % (unit, settle, "DRY RUN (nothing sent to the AWG)" if dry else ""))
    writer.writeheader()

    def stop_and_exit(signum=None, frame=None):
        log("interrupted: sending 'stop'")
        awg("stop", dry, log)
        finish()
        sys.exit(1)

    def finish():
        csv_fh.flush()
        write_cal_tables(out_dir, rows, unit)
        plot(out_dir, rows, unit)
        log("written: readings.csv, cal_*.txt, powercal.png in %s" % out_dir)

    signal.signal(signal.SIGINT, stop_and_exit)
    signal.signal(signal.SIGTERM, stop_and_exit)

    def read_zero(tag):
        if not awg("stop", dry, log):
            log("could not send 'stop'; giving up")
            stop_and_exit()
        time.sleep(settle)
        log("  zero (%s):" % tag)
        val, status, _ = read_point(region, os.path.join(crops, "zero_%s" % tag), log)
        return (time.time(), val) if status == "ok" else (time.time(), None)

    k = 0
    for fi, (f, label) in enumerate(freqs):
        log("== %.3f GHz  %s  (%d of %d)" % (f, label, fi + 1, len(freqs)))
        z0 = read_zero("%.3f_before" % f)
        pts = []
        for mv in mv_list:
            k += 1
            cmd = "cw %.3f %.3f" % (f, mv / 1000.0)
            if not awg(cmd, dry, log):
                log("could not send '%s'; giving up" % cmd)
                stop_and_exit()
            time.sleep(settle)
            base = os.path.join(crops, "%.3f_%03dmV" % (f, mv))
            val, status, reads = read_point(region, base, log)
            t = time.time()
            log("  %.3f GHz %3d mV: %s mW  [%s]  (%d/%d)"
                % (f, mv, "?" if val is None else "%.4g" % val, status, k, n_pts))
            pts.append(dict(freq_GHz=f, label=label, mV=mv, value=val, status=status, time=t,
                            n_reads=len(reads),
                            reads="; ".join(r[2] for r in reads),
                            crop=os.path.basename(base) + "_%d.png" % len(reads)))
        z1 = read_zero("%.3f_after" % f)
        prev_net = None
        for p in pts:
            zs = [z for z in (z0, z1) if z[1] is not None]
            if len(zs) == 2 and z1[0] > z0[0]:
                zero = z0[1] + (z1[1] - z0[1]) * (p["time"] - z0[0]) / (z1[0] - z0[0])
            elif zs:
                zero = zs[0][1]
            else:
                zero = None
            p["zero"] = "" if zero is None else float("%.5g" % zero)
            p["net"] = "" if (zero is None or p["value"] is None) else float("%.5g" % (p["value"] - zero))
            p["value"] = "" if p["value"] is None else float("%.5g" % p["value"])
            # the power must rise with the drive: a drop points at a misread digit
            p["check"] = ""
            if p["net"] != "" and p["status"] == "ok":
                if prev_net is not None and p["net"] < 0.95 * prev_net:
                    p["check"] = "lower than the previous voltage: check the crop"
                    log("  CHECK %.3f GHz %d mV: %.4g mW is below %.4g mW at the lower voltage"
                        % (f, p["mV"], p["net"], prev_net))
                prev_net = p["net"]
            p["time"] = datetime.datetime.fromtimestamp(p["time"]).strftime("%Y-%m-%d %H:%M:%S")
            writer.writerow(p)
            rows.append(p)
        csv_fh.flush()
        log("  zeros: before %s, after %s mW"
            % ("?" if z0[1] is None else "%.4g" % z0[1], "?" if z1[1] is None else "%.4g" % z1[1]))

    awg("stop", dry, log)
    finish()
    bad = [r for r in rows if r["status"] != "ok" or r["check"]]
    log("done: %d points, %d not ok%s" % (len(rows), len(bad),
        "" if not bad else " (see readings.csv and crops/)"))


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(__doc__)
        return
    c = sys.argv[1]
    if c == "pick":
        cmd_pick()
    elif c == "test":
        cmd_test()
    elif c == "scan":
        cmd_scan(sys.argv[2:])
    else:
        sys.exit("unknown command %s (pick, test, scan)" % c)


if __name__ == "__main__":
    main()
