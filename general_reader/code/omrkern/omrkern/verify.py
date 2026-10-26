"""verify: render the encoded kern system by system and stack it under the original system,
so a reader (or a vision model) can compare bar by bar. Writes compare_system{n}.png."""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np


def _render(kern: str, first: int, last: int, width_px: int):
    import cairosvg
    import verovio
    tk = verovio.toolkit()
    tk.setOptions({"pageWidth": 2400, "pageHeight": 1200, "adjustPageHeight": True, "scale": 45,
                   "breaks": "none", "header": "none", "footer": "none", "pageMarginLeft": 20,
                   "pageMarginRight": 20, "pageMarginTop": 10, "pageMarginBottom": 10})
    if not tk.loadData(kern):
        raise RuntimeError("verovio could not load the kern")
    tk.select({"measureRange": f"{first}-{last}"})
    tk.redoLayout()
    svg = tk.renderToSVG(1)
    png = cairosvg.svg2png(bytestring=svg.encode(), output_width=width_px, background_color="white")
    arr = np.frombuffer(png, np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def verify(out_dir: str, kern_path: str):
    out = Path(out_dir)
    layout = json.loads((out / "layout.json").read_text())
    gray = cv2.imread(str(out / layout["deskewed"]), cv2.IMREAD_GRAYSCALE)
    kern = Path(kern_path).read_text()
    sp = layout["spacing"]
    paths = []
    for s in layout["systems"]:
        ys = [v for st in s["staves"] for v in st["lines"]]
        y0, y1 = int(min(ys) - sp * 6), int(max(ys) + sp * 6)
        x0, x1 = int(s["x0"] - sp), int(s["x1"] + sp)
        crop = cv2.cvtColor(gray[max(0, y0):y1, max(0, x0):x1], cv2.COLOR_GRAY2BGR)
        W = 1600
        crop = cv2.resize(crop, (W, int(crop.shape[0] * W / crop.shape[1])), interpolation=cv2.INTER_CUBIC)
        first, last = s["bars"][0]["n"], s["bars"][-1]["n"]
        try:
            ren = _render(kern, first, last, W)
        except Exception as e:  # keep going: the comparison image says what failed
            ren = np.full((120, W, 3), 255, np.uint8)
            cv2.putText(ren, f"render failed: {e}", (10, 60), 0, 0.7, (0, 0, 255), 2)
        label = np.full((28, W, 3), 255, np.uint8)
        cv2.putText(label, f"system {s['n']}  bars {first}-{last}   top: original   bottom: encoded kern",
                    (8, 20), 0, 0.6, (0, 0, 0), 1)
        img = np.vstack([label, crop, np.full((6, W, 3), 180, np.uint8), ren])
        p = out / f"compare_system{s['n']}.png"
        cv2.imwrite(str(p), img)
        paths.append(str(p))
    return paths
