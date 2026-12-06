"""Shared helpers: paths, job files, geometry lookups on the measured layout."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np

PKG = Path(__file__).resolve().parent
ROOT = PKG.parent
sys.path.insert(0, str(ROOT))
LET = "abcdefghijklmnop"


def jobs_dir() -> Path:
    return Path(os.environ.get("OMR_JOBS", Path.cwd() / "omr_jobs")).resolve()


def J(job: str) -> Path:
    return jobs_dir() / job


def load(job: str):
    d = J(job)
    L = json.load(open(d / "layout.json"))
    g = cv2.imread(str(d / "page.png"), cv2.IMREAD_GRAYSCALE)
    return d, L, g


def facts(job: str):
    f = J(job) / "facts.json"
    return json.load(open(f)) if f.exists() else None


def save_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=1, default=float))


def binar(g):
    return cv2.adaptiveThreshold(g, 1, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 12).astype(np.uint8)


_LOG = None


def set_log(path):
    """Every say() line is also appended to this file (the run log that goes into the run archive)."""
    global _LOG
    _LOG = str(path)


def say(*a):
    print(*a, flush=True)
    if _LOG:
        try:
            import time as _t
            with open(_LOG, "a", encoding="utf-8") as f:
                f.write(_t.strftime("%H:%M:%S ") + " ".join(str(x) for x in a) + "\n")
        except OSError:
            pass


def lines_at(st: dict, x: float) -> np.ndarray:
    """The five staff-line y positions of staff `st` at page x, interpolated from the per-column fits
    measured in prep (falls back to the global fit)."""
    if st.get("xs") and st.get("Y"):
        xs = np.array(st["xs"], float); Y = np.array(st["Y"], float)
        return np.array([np.interp(x, xs, Y[:, k]) for k in range(5)])
    return np.array(st["lines"], float)


def step_y(st: dict, x: float, step: int) -> float:
    """y of staff step `step` (0 = bottom line, 8 = top line, even = line) at page x, by extrapolation."""
    L = lines_at(st, x)
    half = (L[4] - L[0]) / 8.0
    return float(L[4] - step * half)


def ledger_y(L: dict, s: dict, si: int, x: float, step: int, tol: float = 0.6):
    """Measured y of the ledger line for staff step `step` (even, outside 0..8) near page x, or None.
    Uses the ledger strokes measured in prep (L['ledgers']); a stroke counts when x lies inside its
    horizontal extent widened by tol staff spaces."""
    sp = L["spacing"]
    n = (step - 8) // 2 if step > 8 else (-step) // 2
    side = "above" if step > 8 else "below"
    best = None
    for k in L.get("ledgers", []):
        if k["system"] != s["n"] or k["staff"] != si or k["side"] != side or k["n"] != n:
            continue
        if k["x0"] - tol * sp <= x <= k["x1"] + tol * sp:
            d = abs((k["x0"] + k["x1"]) / 2 - x)
            if best is None or d < best[0]:
                best = (d, k["y"])
    return None if best is None else float(best[1])


def sys_box(s, sp, L=None, g=None):
    """vertical crop of a system: at least 5.5 spaces beyond the outer staff lines; with the page it grows
    while ink continues (ledger notes, 8va marks), up to the midpoint of the gap to the neighbouring system"""
    st = s["staves"]; top, bot = st[0]["lines"][0], st[-1]["lines"][-1]
    y0, y1 = int(top - sp * 5.5), int(bot + sp * 5.5)
    if L is None or g is None:
        return y0, y1
    H = g.shape[0]; systems = L["systems"]; i = next(k for k, x in enumerate(systems) if x["n"] == s["n"])
    lim0 = (systems[i - 1]["staves"][-1]["lines"][-1] + top) / 2 if i > 0 else 0
    lim1 = (bot + systems[i + 1]["staves"][0]["lines"][0]) / 2 if i + 1 < len(systems) else H
    xa = int(min(x["x0"] for x in st)); xb = int(max(x["x1"] for x in st))
    ink = (g[:, xa:xb] < 150).sum(1) > 2
    gapmax = int(sp * 2.5)

    def grow(start, stop, step):
        last, blank, y = start, 0, start
        while (y > stop if step < 0 else y < stop) and 0 <= y < H:
            if ink[y]:
                last, blank = y, 0
            else:
                blank += 1
                if blank > gapmax:
                    break
            y += step
        return last
    y0 = min(y0, int(grow(int(top - sp * 4), int(lim0), -1) - sp * 0.8))
    y1 = max(y1, int(grow(int(bot + sp * 4), int(lim1), 1) + sp * 0.8))
    return max(0, y0), min(H, y1)


def bar_of(L: dict, S: int, n: int):
    """bar segment dict of bar number n in system S"""
    s = L["systems"][S - 1]
    for b in s["bars"]:
        if b["n"] == n:
            return s, b
    raise KeyError(f"bar {n} not in system {S}")


def claude_bin():
    """Path of the Claude Code CLI: $OMR_CLAUDE, then PATH, then the native installer's folder
    (~/.local/bin, also %USERPROFILE%\\.local\\bin on Windows). None when not found."""
    import os, shutil
    from pathlib import Path
    for cand in [os.environ.get("OMR_CLAUDE"), shutil.which("claude")]:
        if cand and Path(cand).exists():
            return str(cand)
    home = Path.home()
    for cand in [home / ".local" / "bin" / "claude.exe", home / ".local" / "bin" / "claude",
                 home / "AppData" / "Local" / "Programs" / "claude" / "claude.exe"]:
        if cand.exists():
            return str(cand)
    return None
