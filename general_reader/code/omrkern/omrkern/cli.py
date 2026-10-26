"""omrkern command line.

    omrkern prepare PAGE.png OUT/            measure the page (layout.json, system images, heads.txt)
    omrkern crop OUT/ 2 85 545               clean zoomed crop of system 2 between x=85 and 545
    omrkern tiles OUT/ 7a6 16b1 ...           zoomed crops of chosen heads (tiles.png)
    omrkern encode OUT/ reading.txt          reading -> OUT/page.krn (+ page.polish.krn, page.krn.flags.txt)
    omrkern verify OUT/                      OUT/compare_system{n}.png (original above, rendered kern below)
    omrkern score PRED.krn REF.krn           note-level and CER/SER/LER scores
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


def tiles(out_dir, ids, zoom=4.0, name="tiles.png"):
    import cv2
    import numpy as np
    out = Path(out_dir)
    L = json.loads((out / "layout.json").read_text())
    H = {h["id"]: h for h in L["heads"]}
    sp = L["spacing"]
    g = cv2.imread(str(out / L["deskewed"]), cv2.IMREAD_GRAYSCALE)
    ts = []
    for i in ids:
        if i not in H:
            continue
        h = H[i]
        x, y = int(h["x"]), int(h["y"])
        c = g[max(0, y - int(3.5 * sp)):y + int(3.5 * sp), max(0, x - int(3.2 * sp)):x + int(2 * sp)].copy()
        c = cv2.cvtColor(c, cv2.COLOR_GRAY2BGR)
        cv2.circle(c, (min(x, int(3.2 * sp)), min(y, int(3.5 * sp))), int(sp * 0.7), (0, 0, 255), 1)
        c = cv2.resize(c, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC)
        cv2.putText(c, i, (3, 16), 0, 0.55, (0, 0, 255), 2)
        ts.append(c)
    if not ts:
        return None
    h0 = max(t.shape[0] for t in ts)
    w0 = max(t.shape[1] for t in ts)
    ts = [cv2.copyMakeBorder(t, 0, h0 - t.shape[0] + 4, 0, w0 - t.shape[1] + 4, cv2.BORDER_CONSTANT,
                             value=(255, 255, 255)) for t in ts]
    per = 7
    ts += [np.full_like(ts[0], 255)] * ((per - len(ts) % per) % per)
    img = np.vstack([np.hstack(ts[k:k + per]) for k in range(0, len(ts), per)])
    p = out / name
    cv2.imwrite(str(p), img)
    return str(p)


def crop(out_dir, system, x0, x1, zoom=2.5, name=None):
    """Clean (unannotated) crop of one system between page x0 and x1, with an x ruler every 20 px."""
    import cv2
    out = Path(out_dir)
    L = json.loads((out / "layout.json").read_text())
    sp = L["spacing"]
    s = L["systems"][system - 1]
    g = cv2.imread(str(out / L["deskewed"]), cv2.IMREAD_GRAYSCALE)
    ys = [v for st in s["staves"] for v in st["lines"]]
    y0, y1 = max(0, int(min(ys) - sp * 5)), int(max(ys) + sp * 5)
    c = cv2.resize(g[y0:y1, int(x0):int(x1)], None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC)
    c = cv2.cvtColor(c, cv2.COLOR_GRAY2BGR)
    for x in range(int(x0) // 20 * 20, int(x1), 20):
        xx = int((x - x0) * zoom)
        if xx < 0:
            continue
        cv2.line(c, (xx, 0), (xx, 6 if x % 100 else 14), (0, 0, 255), 1)
        if x % 100 == 0:
            cv2.putText(c, str(x), (xx + 2, 12), 0, 0.35, (0, 0, 255), 1)
    p = out / (name or f"crop_s{system}_{int(x0)}_{int(x1)}.png")
    cv2.imwrite(str(p), c)
    return str(p)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="omrkern")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("image")
    p.add_argument("out")
    p.add_argument("--staves-per-system", type=int, default=2)
    p.add_argument("--clefs", default="G2,F4", help="default clef per staff, top to bottom")
    t = sub.add_parser("tiles")
    t.add_argument("out")
    t.add_argument("ids", nargs="+")
    c = sub.add_parser("crop")
    c.add_argument("out")
    c.add_argument("system", type=int)
    c.add_argument("x0", type=float)
    c.add_argument("x1", type=float)
    c.add_argument("--zoom", type=float, default=2.5)
    e = sub.add_parser("encode")
    e.add_argument("out")
    e.add_argument("reading")
    v = sub.add_parser("verify")
    v.add_argument("out")
    s = sub.add_parser("score")
    s.add_argument("pred")
    s.add_argument("ref")
    s.add_argument("--json", default=None)
    a = ap.parse_args(argv)

    if a.cmd == "prepare":
        from .prepare import prepare
        L = prepare(a.image, a.out, a.staves_per_system, tuple(a.clefs.split(",")))
        n_heads = len(L["heads"])
        n_sus = sum(1 for h in L["heads"] if h["suspect"])
        print(f"angle {L['angle']} deg, spacing {L['spacing']:.2f} px, systems {len(L['systems'])}, "
              f"bars {sum(len(s['bars']) for s in L['systems'])}, heads {n_heads} ({n_sus} flagged), "
              f"signs {len(L['accidentals'])}")
        for w in L["warnings"]:
            print("WARNING", w)
        print(f"read: {a.out}/system*.png, {a.out}/heads.txt, {a.out}/accidentals.png")
    elif a.cmd == "crop":
        print(crop(a.out, a.system, a.x0, a.x1, a.zoom))
    elif a.cmd == "tiles":
        print(tiles(a.out, a.ids))
    elif a.cmd == "encode":
        from .encode import encode, to_polish, write_flags
        kern, F = encode(str(Path(a.out) / "layout.json"), Path(a.reading).read_text())
        (Path(a.out) / "page.krn").write_text(kern)
        (Path(a.out) / "page.polish.krn").write_text(to_polish(kern))
        txt = write_flags(F, Path(a.out) / "page.krn.flags.txt")
        c = Counter(f["level"] for f in F.items)
        print(f"ERROR {c['ERROR']}  WARN {c['WARN']}  INFO {c['INFO']}  -> {a.out}/page.krn")
        print("\n".join(l for l in txt.splitlines() if not l.startswith("INFO")))
        return 1 if c["ERROR"] else 0
    elif a.cmd == "verify":
        from .verify import verify
        for p_ in verify(a.out, str(Path(a.out) / "page.krn")):
            print(p_)
    elif a.cmd == "score":
        from .score import score_notes, text_rates
        pred, ref = Path(a.pred).read_text(), Path(a.ref).read_text()
        summ, det = score_notes(pred, ref)
        rates = text_rates(pred, ref)
        print(json.dumps(summ, indent=1))
        print(json.dumps(rates, indent=1))
        for d in det:
            print(d)
        if a.json:
            Path(a.json).write_text(json.dumps(dict(summary=summ, rates=rates, details=det), indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
