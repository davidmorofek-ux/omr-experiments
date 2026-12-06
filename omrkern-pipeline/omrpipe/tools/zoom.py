"""zoom: plain crop of one system (all its staves) between page x XA and XB, with x ticks every 20 px.

    zoom JOB SYSTEM XA XB [ZOOM=2]
"""
from __future__ import annotations

import os
import sys

import cv2

from omrpipe.lib import load, sys_box


def make(job, S, xa, xb, z=2.0):
    d, L, g = load(job); sp = L["spacing"]; s = L["systems"][S - 1]; y0, y1 = sys_box(s, sp, L, g); y0 = max(0, y0)
    xa, xb = max(0, int(xa)), min(g.shape[1], int(xb)); z = min(float(z), 12.0)
    c = cv2.cvtColor(g[y0:y1, xa:xb], cv2.COLOR_GRAY2BGR); c = cv2.resize(c, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC)
    c = cv2.copyMakeBorder(c, 18, 0, 0, 0, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    for x in range((xa // 20 + 1) * 20, xb, 20):
        xx = int((x - xa) * z); cv2.line(c, (xx, 0), (xx, 8), (0, 0, 255), 1); cv2.putText(c, str(x), (xx + 2, 15), 0, 0.4, (0, 0, 255), 1)
    os.makedirs(d / "zoom", exist_ok=True); p = str(d / "zoom" / f"z{S}_{xa}_{xb}.png"); cv2.imwrite(p, c)
    return p


if __name__ == "__main__":
    a = sys.argv[1:]
    print(make(a[0], int(a[1]), float(a[2]), float(a[3]), float(a[4]) if len(a) > 4 else 2))
