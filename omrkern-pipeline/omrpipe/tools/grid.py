"""grid: zoomed crop of one system (page x XA..XB) with every staff step drawn and labelled.

    grid JOB SYSTEM XA XB [ZOOM=5]      (also: grid JOB SYSTEM --bar N [ZOOM])

Staff lines are drawn solid at their measured per-column position. Ledger positions are drawn as a
solid short segment where prep measured a printed ledger stroke (at the measured y) and as a thin
dashed line where the position is only extrapolated (label with '~'). Spaces are dotted. Labels give
the pitch for the clef of the staff at the system start. Page x ticks every 20 px at the top.
"""
from __future__ import annotations

import os
import sys

import cv2
import numpy as np

from omrpipe.lib import LET, bar_of, lines_at, load, step_y, sys_box
from omrkern.prepare import pitch_name


def make(job, S, xa, xb, Z=5.0, name=None):
    d, L, g = load(job); sp = L["spacing"]; s = L["systems"][S - 1]; clefs = s.get("clefs") or ["G2"] * len(s["staves"])
    y0, y1 = sys_box(s, sp, L, g); xa, xb = max(0, int(xa)), min(g.shape[1], int(xb))
    Z = min(float(Z), 12.0)
    LM = 100
    c = cv2.cvtColor(g[y0:y1, xa:xb], cv2.COLOR_GRAY2BGR); c = cv2.resize(c, None, fx=Z, fy=Z, interpolation=cv2.INTER_CUBIC)
    c = cv2.copyMakeBorder(c, 22, 0, LM, LM, cv2.BORDER_CONSTANT, value=(255, 255, 255)); W = c.shape[1]
    sts = s["staves"]

    def px(x, y):
        return int((x - xa) * Z) + LM, int((y - y0) * Z) + 22
    for si, st in enumerate(sts):
        clef = clefs[si] if si < len(clefs) else "G2"
        lo = (sts[si - 1]["lines"][4] + st["lines"][0]) / 2 if si > 0 else -1e9
        hi = (st["lines"][4] + sts[si + 1]["lines"][0]) / 2 if si + 1 < len(sts) else 1e9
        # staff lines: polyline through the per-column measurement
        for k in range(5):
            pts = [px(x, lines_at(st, x)[k]) for x in range(xa, xb + 1, 8)]
            cv2.polylines(c, [np.array(pts, np.int32)], False, (0, 0, 220), 1)
        xm = (xa + xb) / 2
        for k in range(-14, 23):
            y = step_y(st, xm, k)
            if not (lo < y < hi) or not (y0 + 1 < y < y1 - 1):
                continue
            inside = 0 <= k <= 8; line = k % 2 == 0
            nm = pitch_name(clef, k); col = (0, 0, 220) if line else (210, 120, 0)
            if line and not inside:
                n = (k - 8) // 2 if k > 8 else (-k) // 2
                side = "above" if k > 8 else "below"
                strokes = [m for m in L.get("ledgers", []) if m["system"] == S and m["staff"] == si and m["side"] == side and m["n"] == n
                           and m["x1"] > xa and m["x0"] < xb]
                for m in strokes:
                    (x0_, yy), (x1_, _) = px(m["x0"], m["y"]), px(m["x1"], m["y"])
                    cv2.line(c, (x0_, yy), (x1_, yy), (0, 160, 0), 2)
                yy = px(xm, y)[1]
                for x in range(LM, W - LM, 16):
                    cv2.line(c, (x, yy), (min(x + 6, W - LM), yy), col, 1)
                tag = f"{nm} L{n}" + ("" if strokes else "~")
            elif line:
                yy = px(xm, y)[1]; tag = nm
            else:
                yy = px(xm, y)[1]
                for x in range(LM, W - LM, 10):
                    c[yy, x] = col
                tag = nm
            cv2.putText(c, tag, (2, yy + 4), 0, 0.4, col, 1); cv2.putText(c, tag, (W - LM + 2, yy + 4), 0, 0.4, col, 1)
        cv2.putText(c, LET[si] + " " + clef, (2, px(xm, st["lines"][0])[1] - 10), 0, 0.5, (0, 120, 0), 2)
    for x in range((xa // 20 + 1) * 20, xb, 20):
        xx = px(x, 0)[0]; cv2.line(c, (xx, 0), (xx, 8), (0, 0, 255), 1); cv2.putText(c, str(x), (xx + 2, 18), 0, 0.4, (0, 0, 255), 1)
    cv2.putText(c, "green = measured ledger stroke; dashed with ~ = extrapolated", (LM + 10, c.shape[0] - 6), 0, 0.45, (0, 120, 0), 1)
    os.makedirs(d / "zoom", exist_ok=True); p = str(d / "zoom" / (name or f"grid{S}_{xa}_{xb}.png")); cv2.imwrite(p, c)
    return p


def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    job, S = a[0], int(a[1])
    if a[2] == "--bar":
        _, L, _ = load(job); sp = L["spacing"]; s, b = bar_of(L, S, int(a[3])); Z = float(a[4]) if len(a) > 4 else 5
        print(make(job, S, b["x0"] - sp, b["x1"] + sp, Z, name=f"grid{S}_bar{a[3]}.png"))
    else:
        print(make(job, S, float(a[2]), float(a[3]), float(a[4]) if len(a) > 4 else 5))


if __name__ == "__main__":
    main()
