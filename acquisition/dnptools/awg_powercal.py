#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
awg_powercal.py  -  measure the 527 GHz source power against the AWG drive voltage at
several frequencies, reading the Ophir Vega power meter off a webcam picture on screen.

A stopgap until the Vega is read over its RS232 port. The webcam page (mipcm.com) must be
open in a browser on this computer, with the Vega display visible and not covered by other
windows while the scan runs. The script takes a screenshot of two fixed screen boxes, one
around the Vega's number and one around its unit (the Vega autoranges: nW, uW, mW, W),
reads both with tesseract (OCR) and converts to mW. Every crop is saved next to its value,
so any reading can be checked by eye.

Before a scan: TURN OFF THE ROOM LIGHTS. A reflection of the ceiling lights on the Vega
display turned a 3 into a 2 in a test; with the lights off the camera switches to its
grey night picture, which reads well. Show the video large (full screen if possible).
/opt/dnptools/powercal_sample.png shows a good picture with the two boxes drawn as 'pick'
wants them: the number box tight around the digits, the unit box around the unit only
(not the range text under it).

Run it in a terminal on bruk800wb (plain python3, not TopSpin), as nmrsu:

    python3 /opt/dnptools/awg_powercal.py pick
        Takes a screenshot and opens it twice: first drag a box around the NUMBER on the
        Vega display and close the window, then a box around the UNIT (mW, uW ...) and
        close the window. The boxes are saved in ~/.awg_powercal.json and used until they
        are picked again (pick again after moving or resizing the browser window).

    python3 /opt/dnptools/awg_powercal.py test
        Reads the meter once from the saved boxes and prints the value; the crops are saved
        in /tmp/awg_powercal_test_*.png. Sends nothing to the AWG.

    python3 /opt/dnptools/awg_powercal.py scan [FREQ_FILE] [options]
        For each frequency in FREQ_FILE (default /opt/dnptools/powercal_freqs.txt):
        'stop', read the zero, then 'cw <freq> <V>' for each drive voltage in turn, reading
        the meter after each, then 'stop' and a second zero. 'stop' is sent at the end and
        on Ctrl-C. Refuses to start while a DNP run is in progress.
        Options:
          --mv 100,150,...    drive voltages in mV (default: those of awg_power_cal.txt)
          --settle 5          s to wait after each AWG command before the first reading
          --out DIR           output folder (default /opt/nmrdata/powercal/<date-time>)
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

Reading a point: after 'cw' it waits --settle s, then reads every second until two readings
in a row agree within 2 % (or 0.05 uW), at most 8 readings; the point is
the mean of that pair. A point whose readings never agree is kept but marked 'unstable';
a reading whose number or unit cannot be read is not used, and a point with no usable
reading is marked 'unreadable'. A point lower than the one at the previous voltage is
marked in the 'check' column (a misread digit, e.g. 5 read as 3); look at its crop.
The decimal point is placed from where the small dot sits between the digits (tesseract
tends to drop it); the unit (nW, uW, mW) from the shape of its first letter, checked against
tesseract. Both need the display reasonably large on screen: make the video bigger (full
screen) if 'test' reads it wrong.
The zero is read with the source stopped before and after each frequency; the net value is
the reading minus the zero interpolated in time between the two.
"""
from __future__ import print_function

import csv
import datetime
import json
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
SETTLE_S        = 5.0
READ_INTERVAL_S = 1.0
MAX_READS       = 8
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
    """{'number': (x, y, w, h), 'unit': (x, y, w, h)}"""
    try:
        with open(REGION_PATH) as fh:
            r = json.load(fh)
        return dict((k, tuple(int(r[k][c]) for c in "xywh")) for k in ("number", "unit"))
    except Exception:
        sys.exit("No screen boxes saved yet: run  python3 %s pick  first." % sys.argv[0])


def grab_region(region):
    """(number crop, unit crop) from one screenshot."""
    img = grab_screen()
    out = []
    for k in ("number", "unit"):
        x, y, w, h = region[k]
        out.append(img.crop((x, y, x + w, y + h)))
    return out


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


def unit_from_shape(bw):
    """'mW', 'nW' or 'uW' (None if unsure) from the blobs of the unit crop: the W is the last tall blob;
    a micro sign hangs below the W's baseline, an m is wider than tall, an n is not."""
    blobs = sorted([b for b in components(bw) if b[4] >= 4], key=lambda b: b[0])
    if not blobs:
        return None
    hmax = max(b[3] - b[1] for b in blobs)
    big = [b for b in blobs if (b[3] - b[1]) >= 0.4 * hmax]
    wblob = max(big, key=lambda b: b[2])            # the rightmost: the W
    wh = wblob[3] - wblob[1]
    pre = [b for b in big if b[2] <= wblob[0] + 0.2 * wh and b is not wblob]
    if not pre:
        # a bare W is not expected (the source gives at most ~60 mW); more likely the
        # prefix has merged with the W in a small crop
        return None
    pb = max(pre, key=lambda b: b[2])               # the glyph just before the W
    if pb[3] - wblob[3] > 0.15 * wh:
        return "uW"
    pw, ph = pb[2] - pb[0], pb[3] - pb[1]
    return "mW" if pw > 1.2 * ph else "nW"


def ocr_unit(crop):
    """('nW'|'uW'|'mW'|'W' or None, how it was read). Read from the glyph shapes, which
    works on small crops where tesseract fails on the micro sign; tesseract is the check:
    both must agree, otherwise the unit counts as unreadable."""
    shape = unit_from_shape(prepare_for_ocr(crop))
    t_unit, text = ocr_unit_tesseract(crop)
    how = "shape %s, ocr '%s'" % (shape, text)
    if shape and shape == t_unit:
        return shape, how
    return None, how                                # unsure: better unreadable than wrong


def ocr_unit_tesseract(crop):
    text = tesseract(crop)
    t = text.replace("VV", "W").replace("w", "W")
    i = t.rfind("W")
    if i < 0:
        return None, text
    pre = t[:i]
    if pre == "":
        return None, text                           # see unit_from_shape
    c = pre[-1]
    if c == "m":
        return "mW", text
    if c == "n":
        return "nW", text
    if c in "upyµμ":
        return "uW", text
    return None, text


def ocr_number(crop):
    """(value or None, raw OCR text)."""
    text = tesseract(crop, "0123456789.-")
    # tesseract often drops a small decimal point: place it from the blob geometry instead
    digits = re.sub(r"[^0-9]", "", text)
    pos, ndig = decimal_position(prepare_for_ocr(crop))
    if digits and len(digits) == ndig:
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
    """Read until two valid readings in a row agree. Returns
    (value or None, status, list of (time, value, text)). Crops go to crop_base_<n>.png."""
    reads = []
    prev = None
    for n in range(1, MAX_READS + 1):
        t = time.time()
        num_crop, unit_crop = grab_region(region)
        num_crop.save("%s_%d.png" % (crop_base, n))
        unit_crop.save("%s_%d_unit.png" % (crop_base, n))
        num, ntext = ocr_number(num_crop)
        unit, utext = ocr_unit(unit_crop)
        val = None if (num is None or unit is None) else num * UNIT_MW[unit]
        shown = "%s %s" % ("?" if num is None else "%g" % num, unit or "?")
        reads.append((t, val, shown))
        log("    read %d: %s  (ocr '%s' '%s')" % (n, shown, ntext, utext))
        if val is not None and prev is not None and close(val, prev):
            return 0.5 * (val + prev), "ok", reads
        prev = val
        time.sleep(READ_INTERVAL_S)
    valid = [r[1] for r in reads if r[1] is not None]
    if not valid:
        return None, "unreadable", reads
    return valid[-1], "unstable", reads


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
          "video large.\nExample of the two boxes: %s" % SAMPLE_PATH)
    print("Taking a screenshot in 3 s: bring the webcam page to the front.")
    time.sleep(3)
    img = grab_screen()
    boxes = {"number": pick_box(img, "1 of 2: drag a box around the Vega's NUMBER only"),
             "unit": pick_box(img, "2 of 2: drag a box around the UNIT only (mW, uW ...)")}
    n, u = boxes["number"], boxes["unit"]
    if (n["x"] <= u["x"] and u["x"] + u["w"] <= n["x"] + n["w"]
            and n["y"] <= u["y"] and u["y"] + u["h"] <= n["y"] + n["h"]):
        sys.exit("The unit box lies inside the number box: the number box must hold the digits "
                 "only (see %s). Nothing saved; run pick again." % SAMPLE_PATH)
    if n["h"] > 3 * u["h"] or n["w"] > 8 * n["h"]:
        print("Warning: the number box looks larger than the digits (%dx%d px); draw it "
              "tight around the digits if 'test' below does not read them." % (n["w"], n["h"]))
    with open(REGION_PATH, "w") as fh:
        json.dump(boxes, fh)
    print("saved in %s" % REGION_PATH)
    cmd_test()


def cmd_test():
    region = load_region()
    num_crop, unit_crop = grab_region(region)
    num_crop.save("/tmp/awg_powercal_test_number.png")
    unit_crop.save("/tmp/awg_powercal_test_unit.png")
    prepare_for_ocr(num_crop).save("/tmp/awg_powercal_test_number_ocr.png")
    prepare_for_ocr(unit_crop).save("/tmp/awg_powercal_test_unit_ocr.png")
    num, ntext = ocr_number(num_crop)
    unit, utext = ocr_unit(unit_crop)
    print("number: %s   (tesseract: '%s')" % ("unreadable" if num is None else "%g" % num, ntext))
    print("unit:   %s   (tesseract: '%s')" % (unit or "unreadable", utext))
    if num is not None and unit:
        print("=> %.5g mW" % (num * UNIT_MW[unit]))
    print("crops: /tmp/awg_powercal_test_*.png (the *_ocr.png files are what tesseract sees)")


def cmd_scan(args):
    freq_file, mv_list, settle, out_dir, dry, force = FREQ_FILE, None, SETTLE_S, None, False, False
    unit = "mW"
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
        cap = awg_cap_mv()
        if cap is None:
            cap = 400
            print("The AWG status port did not answer; assuming the server caps at 400 mV.")
        above = [v for v in mv_list if v > cap]
        if above:
            print("The AWG server caps 'cw' at %d mV, so %s mV would come out at %d mV: "
                  "left out. (Update awg_dnp_server.m on the AWG PC to reach 450 mV.)"
                  % (cap, ",".join(str(v) for v in above), cap))
            mv_list = [v for v in mv_list if v <= cap]
    region = load_region()
    num_crop, unit_crop = grab_region(region)
    num, ntext = ocr_number(num_crop)
    unit, utext = ocr_unit(unit_crop)
    if num is None or unit is None:
        sys.exit("The meter cannot be read from the saved boxes (number: '%s', unit: %s); "
                 "nothing sent. Run  python3 %s pick  again (boxes tight around the digits and "
                 "the unit, see %s)." % (ntext, utext, sys.argv[0], SAMPLE_PATH))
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
