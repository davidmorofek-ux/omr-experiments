"""physcheck: physical consistency of a reading with the measured page, per staff and bar.

    physcheck JOB SYSTEM FILE

Checks that can fail even when every bar adds up:
- ledger lines: the number of distinct ledger positions the written notes need (per staff, per side,
  counting each onset once) against the printed ledger strokes measured in prep for that bar. More
  written than printed means a note was placed a step too far out (or a ledger stroke was missed);
  more printed than written means a ledger note was missed or placed a step too far in.
- beams: for every beamed group of equal values the written value implies a beam count; the thickest
  horizontal band in the bar's x range outside the staff lines is compared with the page's one-beam
  thickness (a 16th group needs about two beams of ink somewhere in the bar).
The output is a list of flags per bar used in the risk score, never an automatic correction.
"""
from __future__ import annotations

import sys
from fractions import Fraction as F

import cv2
import numpy as np

from omrpipe.lib import LET, load
from omrkern.prepare import step_of_pitch
from omrkern.reading import parse_reading


def analyse(job, S, path):
    d, L, g = load(job); sp = L["spacing"]; s = L["systems"][S - 1]; R = parse_reading(open(path).read())
    clefs = {LET[i]: c for i, c in enumerate(s.get("clefs", []))}
    beam1 = L.get("beam_px") or max(3, int(sp * 0.35))
    b = cv2.adaptiveThreshold(g, 1, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 12)
    flags = []
    for seg in s["bars"]:
        n = seg["n"]
        if n not in R.bars:
            continue
        x0, x1 = seg["x0"], seg["x1"]
        for si, st in enumerate(s["staves"]):
            letter = LET[si]; voices = R.bars[n].get(letter, [])
            cl = clefs.get(letter, "G2")
            need = {"above": set(), "below": set()}; maxbeams = 0
            for evs in voices:
                clv = cl
                for e in evs:
                    if e.clef:
                        clv = e.clef
                    if e.rest or e.grace:
                        continue
                    for _, mm, _ in e.heads:
                        if not mm:
                            continue
                        stp = step_of_pitch(clv, mm[0], mm[2])
                        if stp <= -2:
                            need["below"].update(range(1, (-stp) // 2 + 1))
                        elif stp >= 10:
                            need["above"].update(range(1, (stp - 8) // 2 + 1))
                    if e.dur and e.dur < 1:
                        nn = int("".join(ch for ch in e.dur_text if ch.isdigit()) or 4)
                        if nn % 3 == 0:
                            nn = nn * 2 // 3
                        k = 0
                        while nn > 4:
                            nn //= 2; k += 1
                        maxbeams = max(maxbeams, k)
            printed = {"above": set(), "below": set()}
            for m in L.get("ledgers", []):
                if m["system"] == S and m["staff"] == si and m["x1"] > x0 and m["x0"] < x1:
                    printed[m["side"]].add(m["n"])
            for side in ("above", "below"):
                nw, npr = max(need[side], default=0), max(printed[side], default=0)
                if nw != npr:
                    flags.append(dict(bar=n, staff=letter, check="ledger", side=side, written=nw, printed=npr,
                                      msg=f"bar {n} staff {letter}: written notes need {nw} ledger line(s) {side}, print shows {npr}"))
            if maxbeams >= 2:
                ys = [int(v) for v in st["lines"]]
                ya, yb = int(ys[0] - sp * 6), int(ys[4] + sp * 6)
                sub = b[max(0, ya):yb, int(x0):int(x1)].copy()
                for y in ys:
                    yy = y - max(0, ya); sub[max(0, yy - 2):yy + 3, :] = 0
                hor = cv2.morphologyEx(sub, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (int(sp * 1.5), 1)))
                best = 0
                for x in range(0, hor.shape[1], 2):
                    col = hor[:, x]; r = 0
                    for v in col:
                        if v:
                            r += 1; best = max(best, r)
                        else:
                            r = 0
                if best < beam1 * 1.6:
                    flags.append(dict(bar=n, staff=letter, check="beam", written=maxbeams, thickest=int(best), beam1=beam1,
                                      msg=f"bar {n} staff {letter}: written values need {maxbeams} beams but the thickest band is {best} px (one beam {beam1} px)"))
    return flags


if __name__ == "__main__":
    fl = analyse(sys.argv[1], int(sys.argv[2]), sys.argv[3])
    for f in fl:
        print(f["msg"])
    print(f"physcheck done: {len(fl)} flags")
