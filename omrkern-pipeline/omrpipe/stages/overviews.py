"""overviews: redraw seg/overview_N.png from layout.json (systems, bar line candidates, page x ticks)."""
from __future__ import annotations

import glob
import json
import os
import sys

import cv2
import numpy as np

from omrpipe.lib import J, sys_box


def draw(job: str):
    d = J(job); L = json.load(open(d / "layout.json")); out = L["systems"]; sp = L["spacing"]
    g = cv2.imread(str(d / "page.png"), 0); H, W = g.shape
    for f in glob.glob(str(d / "seg" / "overview_*.png")):
        os.remove(f)
    strips = []
    for s in out:
        y0, y1 = sys_box(s, sp); y0 = max(0, y0); y1 = min(H, y1)
        c = cv2.cvtColor(g[y0:y1], cv2.COLOR_GRAY2BGR)
        for i, x in enumerate(s["cands"], 1):
            cv2.line(c, (int(x), 0), (int(x), int(sp * 2)), (0, 160, 0), 2); cv2.putText(c, str(i), (int(x) + 3, int(sp * 2)), 0, sp / 22, (0, 140, 0), 2)
        for xt in range(100, W, 100):
            cv2.line(c, (xt, c.shape[0] - 10), (xt, c.shape[0]), (120, 120, 120), 2); cv2.putText(c, str(xt), (xt + 3, c.shape[0] - 3), 0, sp / 40, (120, 120, 120), 1)
        cv2.putText(c, f"S{s['n']} ({len(s['staves'])} staves)", (3, int(sp * 4)), 0, sp / 18, (200, 0, 200), 2)
        strips.append(c)
    per = 3 if len(out[0]["staves"]) <= 2 else 1; ovs = []
    for k in range(0, len(strips), per):
        im = np.vstack([np.vstack([s_, np.full((8, s_.shape[1], 3), 255, np.uint8)]) for s_ in strips[k:k + per]])
        if im.shape[1] > 2000:
            im = cv2.resize(im, None, fx=2000 / im.shape[1], fy=2000 / im.shape[1], interpolation=cv2.INTER_AREA)
        p = str(d / "seg" / f"overview_{len(ovs) + 1}.png"); cv2.imwrite(p, im); ovs.append(p)
    return ovs


if __name__ == "__main__":
    print(" ".join(draw(sys.argv[1])))
