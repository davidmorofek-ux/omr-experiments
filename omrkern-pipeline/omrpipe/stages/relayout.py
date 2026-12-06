"""relayout: apply the checked bar lines (facts.json) to the layout; pagecheck sanity report.

A bar that continues into the next system keeps its number there (two segments, one bar). A k-bar
rest segment gets k bar numbers (rest_bars = k). A printed bar line at a system's right end is
measured and corrects a false "continues".
"""
from __future__ import annotations

import json
import sys

import cv2
import numpy as np

from omrpipe.lib import J, LET, binar, facts, save_json

REP = {"repeat_end": ["left"], "repeat_start": ["right"], "repeat_both": ["left", "right"]}


def run(job):
    d = J(job); L = json.load(open(d / "layout_detected.json")); C = facts(job); sp = L["spacing"]
    if C is None:
        raise SystemExit("facts.json missing: run the bar check first")
    g = cv2.imread(str(d / "page.png"), 0)
    VS = cv2.morphologyEx(binar(g), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, int(sp * 3))))

    def snap(s, x):
        lo, hi = int(x - sp * 1.2), int(x + sp * 1.2) + 1
        cov = np.min([VS[int(st["lines"][0]) + 1:int(st["lines"][4]), max(0, lo):hi].mean(0) for st in s["staves"]], axis=0)
        return float(max(0, lo) + int(np.argmax(cov))) if cov.size and cov.max() > 0.6 else float(x)

    def end_line(s):
        x1 = int(max(st["x1"] for st in s["staves"])); lo = int(x1 - sp * 2.5); hi = min(VS.shape[1], int(x1 + sp * 12))
        cov = np.min([VS[int(st["lines"][0]) + 1:int(st["lines"][4]), lo:hi].mean(0) for st in s["staves"]], axis=0)
        xs = np.where(cov > 0.85)[0]
        if not len(xs):
            return None
        xe = float(lo + xs[-1]); s["x1"] = max(float(s["x1"]), xe); return xe
    n = int(C.get("first_bar", 1)) - 1; carry = bool(C.get("cont_from_prev_page")); fixed = []
    for s, c in zip(L["systems"], C["systems"]):
        xe = end_line(s); bl = c.get("barlines") or []
        if c.get("continues") and xe is not None and not (bl and abs(bl[-1]["x"] - xe) < sp * 2):
            c["continues"] = False; c["barlines"] = bl + [dict(x=xe, kind="single")]; fixed.append(f"S{s['n']}: bar line measured at the right end (x {xe:.0f}); continues -> false")
    if fixed:
        save_json(d / "facts.json", C)
    for s, c in zip(L["systems"], C["systems"]):
        if c.get("x0"):
            s["x0"] = float(c["x0"])
        mr = {m["segment"]: m["count"] for m in c.get("multirest", []) or []}
        bars = []; prev = s["x0"]; xs = [dict(b, x=snap(s, b["x"])) for b in c["barlines"]]
        ends = xs + ([None] if (c.get("continues") or not xs) else [])
        if xs:
            s["x1"] = float(max(s["x1"], xs[-1]["x"] + (sp * 0.5 if not c.get("continues") else 0)))
        for i, b in enumerate(ends):
            seg = i + 1; first_cont = carry and i == 0
            if not first_cont:
                n += 1
            x1 = b["x"] if b else float(s["x1"])
            bl_ = dict(x=b["x"], x_left=b["x"], x_right=b["x"], kind="heavy" if b.get("kind") in ("end", "double") else "single",
                       repeat=REP.get(b.get("kind"), []), kindname=b.get("kind", "single")) if b else None
            bar = dict(n=n, x0=float(prev), x1=float(x1), barline=bl_, cont_from_prev=first_cont)
            if b is None:
                bar["continues"] = bool(c.get("continues"))
            if mr.get(seg, 1) > 1:
                bar["rest_bars"] = mr[seg]; n += mr[seg] - 1
            bars.append(bar); prev = x1
        carry = bool(c.get("continues"))
        s["bars"] = bars
        s["clefs"] = [st.get("clef", "G2") for st in c.get("staves", [])] or ["G2"] * len(s["staves"])
        s["names"] = [st.get("name", "") for st in c.get("staves", [])]
    save_json(d / "layout.json", L)
    return n, [len(s["bars"]) for s in L["systems"]], fixed


def pagecheck(job):
    d = J(job); L = json.load(open(d / "layout_detected.json")); f = facts(job); sp = L["spacing"]; out = []
    for s, c in zip(L["systems"], f["systems"]):
        x1 = max(t["x1"] for t in s["staves"]); bl = [b["x"] for b in c["barlines"]]
        if bl and not c.get("continues") and x1 - bl[-1] > 2.5 * sp:
            out.append(f"S{s['n']}: last bar line at {bl[-1]:.0f} but staff ends at {x1:.0f} ({(x1 - bl[-1]) / sp:.1f} spaces): check the right end")
    if f.get("grouping_note"):
        out.append(f"grouping note from the bar check: {f['grouping_note']}")
    if len(f["systems"]) != len(L["systems"]):
        out.append(f"facts list {len(f['systems'])} systems, layout has {len(L['systems'])}: fix the layout (GROUP, ADDSTAFF, DROPSTAFF) before reading")
    return out


if __name__ == "__main__":
    n, segs, fixed = run(sys.argv[1])
    if fixed:
        print("relayout fix: " + "; ".join(fixed))
    print(f"bars {n}; segments per system {segs}")
    for l in pagecheck(sys.argv[1]):
        print(l)
