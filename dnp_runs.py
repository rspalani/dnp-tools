#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dnp_runs.py  -  a window listing every DNP run on the spectrometer PC, newest first
(system Python 3.6+, tkinter; standard library only)

    python3 dnp_runs.py [--root /opt/nmrdata] [--edits /opt/nmrdata/dnp_run_edits.tsv]
                        [--runlog ~/Desktop/dnp-run-log.txt] [--viewer /opt/dnptools/dnp_viewer.py]
    python3 dnp_runs.py --list      print the table in the terminal instead (no window)

Every <root>/<user>/<dataset>/dnp_runs/<run>/run.txt (and the older fs_runs/) is one row:
date and time it started, type, a short description (frequencies, points, the viewer's last
result), sample, rotor, MAS rate, temperature, dataset, status and notes. 'Open' starts the
viewer (dnp_viewer.py) on the run; 'Edit' corrects the sample, rotor, MAS rate, temperature
or notes.

Edits never change run.txt or anything in the data folders. Each saved change is one line
appended to the edits file (time, who, run id, field, old value, new value, run folder);
the newest line for a run and field is what the window shows. The file is plain text, so
the whole history of corrections stays readable, and a correction is undone by editing the
field back.

The Edit window lists the run's earlier edits. Cells in orange are
worth a look: a rotor that is not in rotors.txt (the rotor log's sheet names), or a value that the
hand-written run log gives differently (the log value is offered in the Edit window).
The list rescans every minute, so a run that is going on shows up and its status changes.
"""
import argparse
import datetime
import getpass
import glob
import io
import os
import re
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
for _d in (HERE, os.path.join(HERE, "workbench")):
    if os.path.isfile(os.path.join(_d, "dnp_catalog.py")) and _d not in sys.path:
        sys.path.insert(0, _d)
import dnp_catalog as cat  # noqa: E402  (parsing shared with the catalog)

ROOT = "/opt/nmrdata"
EDITS = "/opt/nmrdata/dnp_run_edits.tsv"
RUNLOG = os.path.expanduser("~/Desktop/dnp-run-log.txt")
VIEWER = "/opt/dnptools/dnp_viewer.py"
ROTORS_FILE = os.path.join(HERE, "rotors.txt")      # every rotor label (the rotor log's sheet names)
SHORTLIST = "C1-1,C1-3,C1-4,A5-1,zirconia"          # always offered in the Edit window's list
NAME_FILE = os.path.expanduser("~/.dnp_runs_name")
RUNNING_QUIET_S = 3 * 3600      # no end line and run.txt changed within this: 'Running'

FIELDS = [("sample", "Sample"), ("rotor", "Rotor"), ("mas_khz", "MAS (kHz)"),
          ("temp", "Temperature"), ("notes", "Notes")]
TYPE_NAME = {"fs": "Freq. profile", "buildup": "Build-up", "decay": "Decay",
             "powdep": "Power dep.", "chirp2d": "Chirp 2D", "onoff": "ON/OFF loop"}
EDIT_HEAD = ("# DNP run edits, written by dnp_runs.py. One line per change; for each run and field the\n"
             "# newest line wins. run.txt and the data are never changed.\n"
             "# time\twho\trun_id\tfield\told\tnew\tfolder\n")


# ---------------------------------------------------------------------------- data
def find_runs(root):
    """Run folders under root/<user>/<dataset>/{dnp_runs,fs_runs}/<run>/run.txt."""
    out = []
    for sub in ("dnp_runs", "fs_runs"):
        for p in glob.glob(os.path.join(glob.escape(root), "*", "*", sub, "*", "run.txt")):
            out.append(os.path.dirname(p))
    return sorted(set(out))


def signature(root, edits):
    """Changes when a run is added or grows, or an edit is saved (cheap: stats only)."""
    sig = []
    for f in find_runs(root):
        for n in ("run.txt", "values.tsv"):
            sig.append((f, n, cat.mtime(os.path.join(f, n))))
    sig.append(cat.mtime(edits))
    return sig


def read_edits(path):
    """{run_id: {field: (value, who, time, old)}}, the newest line winning."""
    out = {}
    text = cat.read_text(path) or ""
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f) < 6:
            continue
        t, who, rid, field, old, new = f[:6]
        out.setdefault(rid, {})[field] = (new, who, t, old)
    return out


def clean(v):
    return re.sub(r"[\t\r\n]+", " ", (v or "")).strip()


def append_edits(path, who, run, changes):
    """changes: [(field, old, new)]. One line each, appended (the file is created if needed)."""
    new = not os.path.exists(path)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with io.open(path, "a", encoding="utf-8") as fh:
        if new:
            fh.write(EDIT_HEAD)
        for field, old, val in changes:
            fh.write("\t".join(clean(x) for x in (now, who, run["run_id"], field, old, val, run["folder"])) + "\n")
    if new:
        try:
            os.chmod(path, 0o666)       # every account on the PC may add corrections
        except OSError:
            pass


def count_kinds(rows):
    on = sum(1 for r in rows if len(r) > 1 and r[1] == "ON")
    off = sum(1 for r in rows if len(r) > 1 and r[1] == "OFF")
    return on, off


def describe(rtype, meta, rows, freq, result):
    on, off = count_kinds(rows)
    n = len(rows)
    fq = freq or ""
    if fq and fq != "-" and "," not in fq and "-" not in fq[1:]:
        try:
            fq = "%.3f GHz" % float(fq)
        except ValueError:
            pass
    elif fq and "," in fq:
        fs = sorted(float(x) for x in fq.split(","))
        fq = "%d freqs (%.3f\u2013%.3f GHz)" % (len(fs), fs[0], fs[-1])
    elif fq and re.match(r"^[\d.]+-[\d.]+$", fq):
        a, b = fq.split("-")
        fq = "%s\u2013%s GHz" % (a, b)
    if rtype == "fs":
        d = "%s, %d points" % (fq or "no frequencies yet", on)
    elif rtype == "buildup":
        d = "at %s, %d delays" % (fq, n)
    elif rtype == "decay":
        d = "at %s, %d delays" % (fq, n)
    elif rtype == "powdep":
        d = "at %s, %d powers" % (fq, on)
    elif rtype == "chirp2d":
        d = "at %s, %d chirps" % (fq, max(on - 1, 0))
    elif rtype == "onoff":
        d = "at %s, %d ON/OFF cycles" % (fq, min(on, off))
    else:
        d = "%d records" % n
    if result:
        d += " \u00b7 " + short_result(result)
    return d


def num(x):
    return "%.0f" % x if abs(x) >= 100 else "%.3g" % x


def short_result(r):
    """The viewer's result, shortened for the table (the tooltip has it in full)."""
    ts = re.findall(r"\b(T_B|T_1)\s+([\d.]+)\s*(?:\+/-\s*[\d.]+\s*)?s\b", r)
    if ts:
        name = ts[0][0]
        v = sorted(float(x) for _n, x in ts)
        nd = " (some not determined)" if "not determined" in r else ""
        if len(v) == 1:
            return "%s %s s%s" % (name, num(v[0]), nd)
        return "%s %s\u2013%s s (%d fits)%s" % (name, num(v[0]), num(v[-1]), len(v), nd)
    m = re.match(r"^largest \|y\| (\S+)(?: at ([\d.]+) GHz)?", r)
    if m:
        return "peak %s%s" % (m.group(1), (" at %.3f GHz" % float(m.group(2))) if m.group(2) else "")
    r = re.sub(r"\s*\+/-\s*[\d.]+", "", r)                 # uncertainties
    r = re.sub(r"\bresult: ", "", r)
    r = re.sub(r"(\d\.\d{3})\d+", r"\1", r)
    return r if len(r) <= 70 else r[:68].rstrip() + "\u2026"


def load_runs(root, edits_path, runlog_path, known):
    runlog = cat.parse_runlog(runlog_path) if runlog_path and os.path.isfile(runlog_path) else {}
    edits = read_edits(edits_path)
    runs = []
    for folder in find_runs(root):
        ds_dir = os.path.dirname(os.path.dirname(folder))
        dataset = os.path.basename(ds_dir)
        user = os.path.basename(os.path.dirname(ds_dir))
        try:
            row = cat.catalog_row(ds_dir, dataset, folder, runlog, known)
            meta, rows, end = cat.read_run(os.path.join(folder, "run.txt"))
        except Exception as e:      # one unreadable run must not stop the list
            print("could not read %s: %s" % (folder, e), file=sys.stderr)
            continue
        rtype = meta.get("type", "fs")
        started = cat.parse_time(meta.get("started", ""))
        t_run = cat.mtime(os.path.join(folder, "run.txt")) or 0
        if end is None:
            status = "Running" if time.time() - t_run < RUNNING_QUIET_S else "Unfinished"
        elif end.startswith("complete"):
            status = "Done"
        else:
            status = "Stopped"
        base = {"sample": meta.get("sample", ""), "rotor": row["rotor_runtxt"],
                "mas_khz": row["mas_runtxt"], "temp": row["temp_runtxt"], "notes": ""}
        logv = {"rotor": row["rotor_log"], "mas_khz": row["mas_log"], "temp": row["temp_log"]}
        ed = edits.get(row["run_id"], {})
        val, edited, hint = {}, {}, {}
        for k, _ in FIELDS:
            if k in ed:
                val[k] = ed[k][0]
                edited[k] = ed[k]
            else:
                val[k] = base[k]
        for k in ("rotor", "mas_khz", "temp"):
            if k not in ed and logv[k] and base[k] and logv[k] != base[k]:
                hint[k] = "The hand-written run log says %s %s%s" % (
                    {"rotor": "rotor", "mas_khz": "MAS", "temp": "temperature"}[k], logv[k],
                    " kHz" if k == "mas_khz" else "")
        if val["rotor"] and val["rotor"].lower() not in known:
            hint["rotor"] = ("%s is not a rotor in the rotor log (rotors.txt)" % val["rotor"]
                             + ("; " + hint["rotor"] if "rotor" in hint else ""))
        elif not val["rotor"]:
            hint["rotor"] = "No rotor in run.txt" + ("; " + hint["rotor"] if "rotor" in hint else "")
        runs.append({
            "run_id": row["run_id"], "folder": folder, "user": user, "dataset": dataset,
            "type": rtype, "type_name": TYPE_NAME.get(rtype, rtype),
            "started": started, "date": started.strftime("%Y-%m-%d  %H:%M") if started else "?",
            "expnos": row["expnos"], "status": status, "end": end or "",
            "desc": describe(rtype, meta, rows, row["freq_GHz"], row["result"]),
            "conditions": meta.get("conditions", ""), "title": cat.topspin_title(ds_dir, row["expnos"].split("-")[0]),
            "base": base, "log": logv, "val": val, "edited": edited, "hint": hint,
            "records": len(rows), "result": row["result"],
        })
    runs.sort(key=lambda r: r["started"] or datetime.datetime.min, reverse=True)
    return runs


def edit_history(path, run_id):
    """The edits of one run, oldest first, one line each: '2026-12-10 16:40  Ravi  rotor: C3-1 -> C1-1'."""
    out = []
    names = dict(FIELDS)
    for line in (cat.read_text(path) or "").splitlines():
        f = line.split("\t")
        if line.startswith("#") or len(f) < 6 or f[2] != run_id:
            continue
        out.append("%s  %s  %s: %s \u2192 %s" % (f[0][:16], f[1], names.get(f[3], f[3]), f[4] or "(empty)", f[5] or "(empty)"))
    return out


def read_rotors(path):
    """Known rotor labels (lower case) from rotors.txt; one per line, '#' comments."""
    out = set()
    for line in (cat.read_text(path) or "").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.add(cat.rotor_name(line).lower())
    return out


def rotor_choices(runs, known, shortlist):
    """The Edit window's list: the shortlist and every known rotor already used in a run
    (so a rotor typed in once is offered from then on). Any other value can be typed."""
    names = [cat.rotor_name(x) for x in shortlist.split(",") if x.strip()]
    for r in runs:
        v = r["val"].get("rotor", "")
        if v and v.lower() in known and v not in names:
            names.append(v)
    return sorted(set(names), key=lambda n: (n == "zirconia", n))


def open_viewer(viewer, run, conditions=False):
    """Starts the viewer on the run (with --conditions: the spin rate and gas temperatures
    over the run, from the DNP monitor's logs)."""
    py = "python3" if os.name != "nt" else sys.executable
    kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if os.name != "nt":
        kw["start_new_session"] = True
    cmd = [py, viewer, os.path.join(run["folder"], "run.txt")] + (["--conditions"] if conditions else [])
    return subprocess.Popen(cmd, **kw)


# ---------------------------------------------------------------------------- terminal
def print_list(runs):
    for r in runs:
        v = r["val"]
        print("%-17s %-13s %-9s %-8s %-5s %-5s %-22s %s" % (
            r["date"], r["type_name"], r["status"], v["rotor"] or "-", v["mas_khz"] or "-",
            v["temp"] or "-", "%s/%s" % (r["user"], r["dataset"]), r["desc"]))
        if r["hint"]:
            print("%17s   check: %s" % ("", "; ".join(r["hint"].values())))
    print("%d runs" % len(runs))


# ---------------------------------------------------------------------------- window
# ---------------------------------------------------------------------------- one window per screen
# The same guard as dnp_logviewer.py: an abstract Unix socket per program, user and X display
# (the kernel frees it when the program ends, so a crash leaves nothing behind).
INSTANCE_NAME = "runs"


def instance_address(name):
    display = os.environ.get("DISPLAY", "")
    display = display[:-2] if display.endswith(".0") else display
    return "\0dnp_{}:{}:{}".format(name, os.getuid(), display)


def claim_instance(name):
    """A listening socket if no copy of <name> is open on this screen, None if one is,
    False where no check is possible (not Linux)."""
    if not sys.platform.startswith("linux") or not hasattr(socket, "AF_UNIX"):
        return False
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(instance_address(name))
    except OSError:
        server.close()
        return None
    server.listen(4)
    server.setblocking(False)
    return server


def raise_running_copy(name, timeout=15.0):
    """Ask the copy open on this screen to come to the front; True if it answered."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(timeout)
            client.connect(instance_address(name))
            client.sendall(b"raise\n")
            return client.recv(16).startswith(b"ok")
    except OSError:
        return False


def serve_instance(server, on_raise):
    """Answer pending 'raise' requests (called from the Tk loop; never blocks for long)."""
    if not server:
        return
    while True:
        try:
            conn, _ = server.accept()
        except OSError:              # nobody waiting
            return
        try:
            conn.settimeout(1.0)
            if conn.recv(16).startswith(b"raise"):
                on_raise()
                conn.sendall(b"ok\n")
        except OSError:
            pass
        finally:
            conn.close()


def run_window(args, known):
    import tkinter as tk
    from tkinter import ttk, messagebox
    import tkinter.font as tkfont

    instance = False
    if not args.screenshot:
        instance = claim_instance(INSTANCE_NAME)
        if instance is None:
            if raise_running_copy(INSTANCE_NAME):
                print("DNP runs is already open on this screen: brought it to the front.", file=sys.stderr)
                return
            print("Another DNP runs window holds this screen but did not answer; opening a new one.",
                  file=sys.stderr)

    root = tk.Tk()
    root.title("DNP runs")
    root.geometry("1500x860")
    base_font = tkfont.nametofont("TkDefaultFont")
    base_font.configure(size=10)
    font = base_font
    bold = font.copy()
    bold.configure(weight="bold")
    small = font.copy()
    small.configure(size=9)
    big = font.copy()
    big.configure(size=14, weight="bold")

    BG, STRIPE, HEAD_BG = "#ffffff", "#f3f5f8", "#e3e7ee"
    WARN_BG, GREY = "#ffd9a8", "#666666"
    STATUS_FG = {"Done": "#1b7a2e", "Running": "#c00000", "Stopped": "#b35900", "Unfinished": GREY}
    # (key, heading, width px, wrap)
    COLS = [("date", "Date / time", 132, False), ("type", "Type", 100, False),
            ("desc", "Description", 320, True), ("sample", "Sample", 170, True),
            ("rotor", "Rotor", 78, False), ("mas_khz", "MAS kHz", 62, False),
            ("temp", "Temp.", 58, False), ("dataset", "Dataset", 150, True),
            ("status", "Status", 82, False), ("notes", "Notes", 160, True), ("act", "", 226, False)]
    PADX = 5
    # the widths above fit the fonts of Windows; wider fonts (the Linux PC's) get all columns scaled
    scale = max(1.0, font.measure("Freq. profile ON/OFF loop Diamond P1 center") / 268.0,
                bold.measure("2026-12-10  12:47") / 106.0)
    COLS = [(k, h, int(w * scale + 0.5), wr) for k, h, w, wr in COLS]
    root.geometry("%dx%d" % (min(int(1600 * scale), root.winfo_screenwidth() - 40), 860))

    state = {"runs": [], "rows": [], "sig": None, "who": ""}
    try:
        state["who"] = (cat.read_text(NAME_FILE) or "").strip()
    except Exception:
        pass

    # ---- tooltip
    tip = {"w": None}

    def tip_hide(_e=None):
        if tip["w"] is not None:
            tip["w"].destroy()
            tip["w"] = None

    def tip_show(widget, text):
        tip_hide()
        if not text:
            return
        w = tk.Toplevel(root)
        w.wm_overrideredirect(True)
        tk.Label(w, text=text, justify="left", bg="#ffffe6", relief="solid", bd=1, font=small,
                 wraplength=520, padx=6, pady=4).pack()
        x = widget.winfo_rootx() + 10
        y = widget.winfo_rooty() + widget.winfo_height() + 2
        w.wm_geometry("+%d+%d" % (x, y))
        tip["w"] = w

    def add_tip(widget, text_fn):
        widget.bind("<Enter>", lambda e: tip_show(widget, text_fn()))
        widget.bind("<Leave>", tip_hide)

    def fit(text, f, width):
        """text cut with an ellipsis to fit width px."""
        if f.measure(text) <= width:
            return text
        while text and f.measure(text + "\u2026") > width:
            text = text[:-1]
        return text + "\u2026"

    # ---- top bar
    top = tk.Frame(root, padx=10, pady=8)
    top.pack(fill="x")
    tk.Label(top, text="DNP runs", font=big).pack(side="left")
    tk.Label(top, text="   Search", font=font).pack(side="left")
    q = tk.StringVar(value=args.search or "")
    ent = tk.Entry(top, textvariable=q, width=26, font=font)
    ent.pack(side="left", padx=(4, 12))
    tk.Label(top, text="User", font=font).pack(side="left")
    user_v = tk.StringVar(value="All users")
    user_cb = ttk.Combobox(top, textvariable=user_v, width=12, state="readonly")
    user_cb.pack(side="left", padx=(4, 12))
    tk.Label(top, text="Type", font=font).pack(side="left")
    type_v = tk.StringVar(value="All types")
    type_cb = ttk.Combobox(top, textvariable=type_v, width=13, state="readonly",
                           values=["All types"] + sorted(set(TYPE_NAME.values())))
    type_cb.pack(side="left", padx=(4, 12))
    check_v = tk.IntVar(value=0)
    tk.Checkbutton(top, text="Only runs to check (orange)", variable=check_v, font=font).pack(side="left")
    count_l = tk.Label(top, text="", fg=GREY, font=font)
    count_l.pack(side="left", padx=12)
    tk.Button(top, text="Refresh", command=lambda: reload(force=True), font=font).pack(side="right")

    # ---- table: header canvas + body canvas, scrolled together sideways
    mid = tk.Frame(root)
    mid.pack(fill="both", expand=True, padx=10)
    head_c = tk.Canvas(mid, height=28, highlightthickness=0, bg=HEAD_BG)
    body_c = tk.Canvas(mid, highlightthickness=0, bg=BG)
    vs = tk.Scrollbar(mid, orient="vertical", command=body_c.yview)

    def xview(*a):
        head_c.xview(*a)
        body_c.xview(*a)
    hs = tk.Scrollbar(mid, orient="horizontal", command=xview)

    def body_xset(a, b):
        hs.set(a, b)
        head_c.xview_moveto(a)
    body_c.configure(yscrollcommand=vs.set, xscrollcommand=body_xset)
    head_c.grid(row=0, column=0, sticky="ew")
    body_c.grid(row=1, column=0, sticky="nsew")
    vs.grid(row=1, column=1, sticky="ns")
    hs.grid(row=2, column=0, sticky="ew")
    mid.grid_rowconfigure(1, weight=1)
    mid.grid_columnconfigure(0, weight=1)

    def colsetup(frame):
        for i, c in enumerate(COLS):
            frame.grid_columnconfigure(i, minsize=c[2], weight=0)

    head = tk.Frame(head_c, bg=HEAD_BG)
    colsetup(head)
    for i, c in enumerate(COLS):
        tk.Label(head, text=c[1], font=bold, bg=HEAD_BG, anchor="w").grid(row=0, column=i, sticky="w", padx=PADX, pady=4)
    head_c.create_window(0, 0, window=head, anchor="nw")
    total_w = sum(c[2] for c in COLS)
    head_c.configure(scrollregion=(0, 0, total_w, 28))

    body = tk.Frame(body_c, bg=BG)
    body_c.create_window(0, 0, window=body, anchor="nw")

    def on_body_conf(_e=None):
        body_c.configure(scrollregion=(0, 0, max(total_w, body.winfo_reqwidth()), body.winfo_reqheight()))
    body.bind("<Configure>", on_body_conf)

    def wheel(e):
        if getattr(e, "num", None) == 4:
            body_c.yview_scroll(-3, "units")
        elif getattr(e, "num", None) == 5:
            body_c.yview_scroll(3, "units")
        else:
            body_c.yview_scroll(int(-e.delta / 40) or (-1 if e.delta > 0 else 1), "units")
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_all(seq, wheel)

    foot = tk.Label(root, anchor="w", fg=GREY, font=small, padx=10, pady=4,
                    text="Orange = worth a look: a rotor that is not in the rotor log, or a value the hand-written run log "
                         "gives differently (hover for details).   Edits are kept in %s; run.txt is never changed." % args.edits)
    foot.pack(fill="x")

    # ---- rows
    def cell_text(r, key):
        if key == "date":
            return r["date"]
        if key == "type":
            return r["type_name"]
        if key == "desc":
            return r["desc"]
        if key == "dataset":
            return "%s / %s\n%s" % (r["user"], r["dataset"], ("expno " + r["expnos"]) if r["expnos"] else "")
        if key == "status":
            return r["status"]
        v = r["val"].get(key, "")
        if key == "mas_khz" and v:
            return v
        return v

    def cell_tip(r, key):
        lines = []
        if key in r["edited"]:
            val, who, t, old = r["edited"][key]
            lines.append("Edited by %s on %s (was: %s)" % (who or "?", t, old or "empty"))
            lines.append("run.txt says: %s" % (r["base"].get(key) or "nothing"))
        if key in r["hint"]:
            lines.append(r["hint"][key])
        if key in ("rotor", "mas_khz", "temp") and r["conditions"]:
            lines.append("Conditions in run.txt: %s" % r["conditions"])
        if key == "status":
            if r["end"]:
                lines.append("End line: %s" % r["end"])
            lines.append("%d records" % r["records"])
        if key == "desc" and r["result"]:
            lines.append("Viewer's result: %s" % r["result"])
        if key in ("date", "type", "desc"):
            lines.append("Run %s\n%s" % (r["run_id"], r["folder"]))
            if r["title"]:
                lines.append("TopSpin title: %s" % r["title"])
        if key == "dataset":
            lines.append(r["folder"])
        return "\n".join(lines)

    def build_row(r):
        fr = tk.Frame(body, bg=BG)
        colsetup(fr)
        cells = []
        for i, (key, _h, w, wrap) in enumerate(COLS):
            if key == "act":
                bf = tk.Frame(fr, bg=BG)
                tk.Button(bf, text="Open \u25b6", font=small, padx=6, pady=1,
                          command=lambda r=r: do_open(r)).pack(side="left", padx=(0, 4))
                tk.Button(bf, text="Edit", font=small, padx=6, pady=1,
                          command=lambda r=r: edit_dialog(r)).pack(side="left", padx=(0, 4))
                tk.Button(bf, text="Conditions", font=small, padx=6, pady=1,
                          command=lambda r=r: do_open(r, conditions=True)).pack(side="left")
                bf.grid(row=0, column=i, sticky="w", padx=PADX, pady=3)
                cells.append(bf)
                continue
            text = cell_text(r, key)
            if key == "dataset":
                text = "\n".join(fit(t, small, w - 2 * PADX - 8) for t in text.split("\n"))
            f = bold if key == "date" else (small if key == "dataset" else font)
            fg = "#000000"
            if key == "status":
                fg = STATUS_FG.get(text, "#000")
                f = bold
            if key == "dataset":
                fg = GREY
            if wrap:
                lab = tk.Label(fr, text=text, font=f, fg=fg, bg=BG, anchor="w", justify="left",
                               wraplength=w - 2 * PADX - 8)
            else:
                lab = tk.Label(fr, text=fit(text or "\u2013" if key in ("rotor", "mas_khz", "temp") else text,
                                            f, w - 2 * PADX - 8),
                               font=f, fg=fg, bg=BG, anchor="w")
            lab.grid(row=0, column=i, sticky="nsew" if key in r["hint"] else "w", padx=PADX if key not in r["hint"] else (1, 1), pady=3)
            if key in r["hint"]:
                lab.configure(bg=WARN_BG, padx=PADX - 1)
            add_tip(lab, lambda r=r, key=key: cell_tip(r, key))
            cells.append(lab)
        fr.bind("<Double-Button-1>", lambda e, r=r: do_open(r))
        return fr

    def paint(fr, color):
        fr.configure(bg=color)
        for w in fr.winfo_children():
            if str(w.cget("bg")) not in (WARN_BG,):
                try:
                    w.configure(bg=color)
                except tk.TclError:
                    pass
            for c in w.winfo_children():
                if isinstance(c, tk.Frame):
                    c.configure(bg=color)

    def matches(r):
        s = q.get().strip().lower()
        if user_v.get() not in ("All users", "") and r["user"] != user_v.get():
            return False
        if type_v.get() not in ("All types", "") and r["type_name"] != type_v.get():
            return False
        if check_v.get() and not r["hint"]:
            return False
        if s:
            hay = " ".join([r["date"], r["type_name"], r["desc"], r["user"], r["dataset"], r["status"],
                            r["run_id"], r["conditions"]] + list(r["val"].values())).lower()
            return all(w in hay for w in s.split())
        return True

    def refilter(*_a):
        n = 0
        for r, fr in zip(state["runs"], state["rows"]):
            fr.pack_forget()
        for r, fr in zip(state["runs"], state["rows"]):
            if matches(r):
                fr.pack(fill="x")
                paint(fr, STRIPE if n % 2 else BG)
                n += 1
        count_l.configure(text="%d of %d runs" % (n, len(state["runs"])))
        body.update_idletasks()
        on_body_conf()

    def reload(force=False):
        sig = signature(args.root, args.edits)
        if not force and sig == state["sig"]:
            return
        state["sig"] = sig
        y = body_c.yview()[0]
        runs = load_runs(args.root, args.edits, args.runlog, known)
        for fr in state["rows"]:
            fr.destroy()
        state["runs"] = runs
        state["rows"] = [build_row(r) for r in runs]
        users = sorted(set(r["user"] for r in runs))
        user_cb.configure(values=["All users"] + users)
        refilter()
        body_c.yview_moveto(y)

    def tick():
        try:
            reload()
        except Exception as e:
            print("rescan failed: %s" % e, file=sys.stderr)
        root.after(60000, tick)

    def do_open(r, conditions=False):
        try:
            open_viewer(args.viewer, r, conditions)
            count_l.configure(text="opening %s for %s ..." % ("the conditions" if conditions else "the viewer",
                                                              r["run_id"]))
            root.after(4000, refilter)
        except Exception as e:
            messagebox.showerror("Could not start the viewer", "%s\n\n%s" % (e, args.viewer), parent=root)

    # ---- edit window
    def edit_dialog(r):
        d = tk.Toplevel(root)
        d.title("Edit run details")
        d.transient(root)
        d.configure(padx=14, pady=12)
        tk.Label(d, text="%s   %s" % (r["date"], r["type_name"]), font=big, anchor="w").grid(
            row=0, column=0, columnspan=4, sticky="w")
        info = "%s\n%s\nConditions in run.txt: %s" % (r["run_id"], r["folder"], r["conditions"] or "none")
        if r["title"]:
            info += "\nTopSpin title: %s" % r["title"]
        tk.Label(d, text=info, font=small, fg=GREY, justify="left", anchor="w", wraplength=640).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(2, 10))
        tk.Label(d, text="", font=small).grid(row=2, column=0)
        tk.Label(d, text="Value", font=bold).grid(row=2, column=1, sticky="w")
        tk.Label(d, text="run.txt / run log", font=bold).grid(row=2, column=2, columnspan=2, sticky="w")
        d.grid_columnconfigure(1, minsize=330)
        vars_ = {}
        for i, (k, label) in enumerate(FIELDS):
            row = 3 + i
            tk.Label(d, text=label, font=font).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=3)
            v = tk.StringVar(value=r["val"].get(k, ""))
            vars_[k] = v
            if k == "rotor":
                e = ttk.Combobox(d, textvariable=v, values=rotor_choices(state["runs"], known, args.shortlist))
            elif k == "temp":
                e = ttk.Combobox(d, textvariable=v, values=["RT", "100 K"])
            else:
                e = tk.Entry(d, textvariable=v, font=font)
            e.grid(row=row, column=1, sticky="ew", pady=3)
            hints = tk.Frame(d)
            hints.grid(row=row, column=2, sticky="w", padx=(10, 0))
            if k != "notes":
                b = r["base"].get(k, "")
                tk.Button(hints, text="run.txt: %s" % (b or "nothing"), font=small, relief="flat", fg=GREY,
                          cursor="hand2", command=lambda v=v, b=b: v.set(b)).pack(side="left")
            lg = r["log"].get(k, "")
            if lg and lg != r["base"].get(k, ""):
                tk.Button(hints, text="run log: %s" % lg, font=small, relief="flat", bg=WARN_BG,
                          cursor="hand2", command=lambda v=v, lg=lg: v.set(lg)).pack(side="left", padx=4)
        row = 3 + len(FIELDS)
        tk.Label(d, text="Click a grey or orange value to use it.", font=small, fg=GREY).grid(
            row=row, column=1, columnspan=3, sticky="w", pady=(0, 8))
        tk.Label(d, text="Your name", font=font).grid(row=row + 1, column=0, sticky="w")
        who = tk.StringVar(value=state["who"])
        tk.Entry(d, textvariable=who, width=20, font=font).grid(row=row + 1, column=1, sticky="w")
        tk.Label(d, text="Not you? Write your own name. To forget the name shown, clear it and Save.",
                 font=small, fg=GREY).grid(row=row + 1, column=2, columnspan=2, sticky="w", padx=(10, 0))
        hist = edit_history(args.edits, r["run_id"])
        if hist:
            tk.Label(d, text="Earlier edits", font=bold).grid(row=row + 2, column=0, columnspan=4, sticky="w", pady=(12, 0))
            tk.Label(d, text="\n".join(hist[-6:]), font=small, fg=GREY, justify="left", anchor="w").grid(
                row=row + 3, column=0, columnspan=4, sticky="w")
        btns = tk.Frame(d)
        btns.grid(row=row + 4, column=0, columnspan=4, sticky="e", pady=(14, 0))

        def norm(k, s):
            s = s.strip()
            if k == "temp" and re.match(r"^\d+(\.\d+)?$", s):
                s += " K"
            if k == "temp" and s.lower() in ("rt", "room temp", "room temperature"):
                s = "RT"
            if k == "mas_khz":
                s = re.sub(r"\s*khz$", "", s, flags=re.I)
            if k == "rotor":
                s = cat.rotor_name(s)
            return s

        def save():
            name = who.get().strip()
            ch = []
            for k, _l in FIELDS:
                new = norm(k, vars_[k].get())
                old = r["val"].get(k, "")
                if new != old:
                    if k == "mas_khz" and new and not re.match(r"^\d+(\.\d+)?$", new):
                        messagebox.showwarning("MAS", "MAS should be a number in kHz, e.g. 13", parent=d)
                        return
                    ch.append((k, old, new))
            if ch and not name:
                messagebox.showwarning("Your name", "Please write your name, so the edit can be traced.", parent=d)
                return
            if not ch and not name and state["who"]:
                # name cleared and nothing else changed: forget the remembered name
                state["who"] = ""
                try:
                    os.remove(NAME_FILE)
                except OSError:
                    pass
                d.destroy()
                count_l.configure(text="Name cleared; the next Edit window starts with an empty name.")
                root.after(8000, refilter)
                return
            if ch:
                try:
                    append_edits(args.edits, name, r, ch)
                except (IOError, OSError) as e:
                    messagebox.showerror("Not saved", "Could not write %s:\n%s" % (args.edits, e), parent=d)
                    return
            if name != state["who"]:
                state["who"] = name
                try:
                    with io.open(NAME_FILE, "w", encoding="utf-8") as fh:
                        fh.write(name + "\n")
                except (IOError, OSError):
                    pass
            d.destroy()
            reload(force=True)
            if ch:
                count_l.configure(text="Saved: " + "; ".join("%s %s \u2192 %s" % (dict(FIELDS)[k], o or "(empty)", n or "(empty)")
                                                            for k, o, n in ch))
                root.after(8000, refilter)

        tk.Button(btns, text="Cancel", width=10, command=d.destroy, font=font).pack(side="right", padx=(8, 0))
        tk.Button(btns, text="Save", width=10, command=save, font=bold).pack(side="right")
        d.bind("<Return>", lambda e: save())
        d.bind("<Escape>", lambda e: d.destroy())
        d.grab_set()

    q.trace_add("write", refilter) if hasattr(q, "trace_add") else q.trace("w", refilter)
    for cb in (user_cb, type_cb):
        cb.bind("<<ComboboxSelected>>", refilter)
    check_v.trace_add("write", refilter) if hasattr(check_v, "trace_add") else check_v.trace("w", refilter)
    reload(force=True)
    root.after(60000, tick)
    if args.screenshot:
        def shots():
            shot(root, args.screenshot)
            if args.screenshot_edit is not None:
                r = [x for x in state["runs"] if x["run_id"].startswith(args.screenshot_edit)][0]
                edit_dialog(r)
                root.after(800, lambda: (shot(root.winfo_children()[-1], args.screenshot.replace(".png", "_edit.png")),
                                         root.destroy()))
            else:
                root.destroy()
        root.after(1500, shots)

    def bring_to_front():
        try:
            root.deiconify()
            root.lift()
            root.attributes("-topmost", True)
            root.after(400, lambda: root.attributes("-topmost", False))
            root.focus_force()
        except tk.TclError:
            pass
        reload(force=True)              # a run may have started since

    def answer_raise():
        serve_instance(instance, bring_to_front)
        root.after(500, answer_raise)

    if instance:
        root.after(500, answer_raise)
    root.mainloop()


def shot(root, path):
    """--screenshot: save the window as an image (for the docs; needs Pillow)."""
    root.update()
    from PIL import ImageGrab
    x, y = root.winfo_rootx(), root.winfo_rooty()
    ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height()), all_screens=True).save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="List every DNP run, newest first; open the viewer or correct the details.")
    ap.add_argument("--root", default=ROOT, help="data folder holding <user>/<dataset>/dnp_runs (default %s)" % ROOT)
    ap.add_argument("--edits", default=EDITS, help="file the edits are appended to (default %s)" % EDITS)
    ap.add_argument("--runlog", default=RUNLOG, help="hand-written run log (default %s)" % RUNLOG)
    ap.add_argument("--viewer", default=VIEWER, help="viewer started by 'Open' (default %s)" % VIEWER)
    ap.add_argument("--rotors-file", default=ROTORS_FILE, help="known rotor labels, one per line (default %s)" % ROTORS_FILE)
    ap.add_argument("--shortlist", default=SHORTLIST, help="rotors always offered in the Edit window (default %s)" % SHORTLIST)
    ap.add_argument("--search", help="start with this text in the search box")
    ap.add_argument("--list", action="store_true", help="print the table instead of opening the window")
    ap.add_argument("--screenshot", help=argparse.SUPPRESS)
    ap.add_argument("--screenshot-edit", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    known = read_rotors(a.rotors_file) or set(x.lower() for x in SHORTLIST.split(","))
    if a.list:
        print_list(load_runs(a.root, a.edits, a.runlog, known))
        return
    run_window(a, known)


if __name__ == "__main__":
    main()
