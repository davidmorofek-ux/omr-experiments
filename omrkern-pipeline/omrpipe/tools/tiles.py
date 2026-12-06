"""tiles: one tile per bar segment of a system (all its staves), with a pitch grid per staff.

    tiles JOB SYSTEM [BARS=all|2,3] [ZOOM]       BARS are positions within the system (1-based)

Sheets (BARS=all) go to jobs/JOB/sheets, zooms to jobs/JOB/zoom. Zoom up to 10.
"""
from __future__ import annotations

import os
import sys

import cv2
import numpy as np

from omrpipe.lib import LET, ledger_y, lines_at, load, step_y, sys_box
from omrkern.prepare import pitch_name


def make(job, S, which="all", Z=None):
    d, L, g = load(job); sp = L["spacing"]; s = L["systems"][S - 1]
    Z = float(Z) if Z else round(max(1.5, min(3.5, 24 / sp * (2.4 if len(s["staves"]) == 1 else 1.6))), 1)
    Z = min(Z, 10.0)
    segs = s["bars"]; sel = [b for i, b in enumerate(segs, 1) if which == "all" or i in [int(v) for v in which.split(",")]]
    y0, y1 = sys_box(s, sp, L, g); y0 = max(0, y0); y1 = min(g.shape[0], y1)
    clefs = s.get("clefs") or ["G2"] * len(s["staves"])

    def tile(b):
        xa = int(max(0, b["x0"] - sp * 0.4)); xb = int(min(g.shape[1], b["x1"] + sp * 0.4)); xm = (xa + xb) / 2
        c = cv2.cvtColor(g[y0:y1, xa:xb], cv2.COLOR_GRAY2BGR); c = cv2.resize(c, None, fx=Z, fy=Z, interpolation=cv2.INTER_CUBIC)
        c = cv2.copyMakeBorder(c, 24, 0, 40, 40, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        sts = s["staves"]
        for si, st in enumerate(sts):
            lo = (sts[si - 1]["lines"][4] + st["lines"][0]) / 2 if si > 0 else -1e9
            hi = (st["lines"][4] + sts[si + 1]["lines"][0]) / 2 if si + 1 < len(sts) else 1e9
            clef = clefs[si] if si < len(clefs) else "G2"
            for kk in range(-12, 21):
                measured = False
                if kk % 2 == 0 and not (0 <= kk <= 8):
                    ym = ledger_y(L, s, si, xm, kk)
                    if ym is not None:
                        y, measured = ym, True
                    else:
                        y = step_y(st, xm, kk)
                else:
                    y = lines_at(st, xm)[4 - kk // 2] if (kk % 2 == 0 and 0 <= kk <= 8) else step_y(st, xm, kk)
                if not (lo < y < hi):
                    continue
                yy = int((y - y0) * Z) + 24
                if 24 < yy < c.shape[0]:
                    col = (0, 160, 0) if measured else ((0, 0, 200) if kk % 2 == 0 else (200, 100, 0))
                    for xx in range(40, c.shape[1] - 40, 9):
                        c[yy, xx] = col
                    nm = pitch_name(clef, kk)
                    cv2.putText(c, nm, (1, yy + 4), 0, 0.33, col, 1); cv2.putText(c, nm, (c.shape[1] - 38, yy + 4), 0, 0.33, col, 1)
            if len(sts) > 1:
                cv2.putText(c, LET[si], (2, int((st["lines"][0] - y0) * Z) + 10), 0, 0.5, (0, 120, 0), 2)
        lab = (f"bars {b['n']}-{b['n'] + b['rest_bars'] - 1} ({b['rest_bars']}-bar rest)" if b.get("rest_bars") else f"bar {b['n']}") + \
              (" (2nd part)" if b.get("cont_from_prev") else "") + (" (continues)" if b.get("continues") else "")
        cv2.putText(c, lab, (42, 18), 0, 0.6, (180, 0, 180), 2); cv2.rectangle(c, (0, 0), (c.shape[1] - 1, c.shape[0] - 1), (180, 0, 180), 1)
        return c
    W = 1500; rows, cur, cw = [], [], 0
    for b in sel:
        t = tile(b)
        if t.shape[1] <= W:
            parts = [t]
        else:
            n_ = int(np.ceil((t.shape[1] - 80) / (W - 80))); step = (t.shape[1] - 80) / n_
            parts = [t[:, int(i * step):min(t.shape[1], int(i * step + step + 80))] for i in range(n_)]
        for p in parts:
            if cur and cw + p.shape[1] > W:
                rows.append(cur); cur, cw = [], 0
            cur.append(p); cw += p.shape[1] + 8
    if cur:
        rows.append(cur)
    od = d / ("sheets" if which == "all" else "zoom"); os.makedirs(od, exist_ok=True); paths = []
    maxh = 1600; buf = []; k = [0]

    def flush(buf):
        k[0] += 1; im = np.vstack(buf); p = str(od / f"s{S}_{which.replace(',', '-')}_z{Z}_{k[0]}.png"); cv2.imwrite(p, im); paths.append(p)
    for r in rows:
        H = max(p.shape[0] for p in r); out = np.full((H + 10, W, 3), 255, np.uint8); x = 0
        for p in r:
            out[:p.shape[0], x:x + p.shape[1]] = p; x += p.shape[1] + 8
        if buf and sum(b_.shape[0] for b_ in buf) + out.shape[0] > maxh:
            flush(buf); buf = []
        buf.append(out)
    if buf:
        flush(buf)
    first, last = segs[0], segs[-1]
    info = f"system {S}: {len(s['staves'])} staff(s), bars {first['n']}-{last['n']}"
    if first.get("cont_from_prev"):
        info += f"; bar {first['n']} is the second part of a bar begun at the end of the previous system"
    if last.get("continues"):
        info += f"; bar {last['n']} continues into the next system (no bar line at the right edge)"
    return info, paths


def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    info, paths = make(a[0], int(a[1]), a[2] if len(a) > 2 else "all", a[3] if len(a) > 3 else None)
    print(info); print("\n".join(paths))


if __name__ == "__main__":
    main()
