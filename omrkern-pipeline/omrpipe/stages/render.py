"""render: scan over rendering, per system or for the whole page.

    render JOB sys S          -> cmp/compareS.png (scan strip over a rendering of reading A for that system)
    render JOB page [KRN]     -> out/layout_N.png (every system, doubtful bars boxed in red) + out/score_page{n}.png

Renderer: verovio (python package) + cairosvg; falls back to the verovio JS toolkit (see omrpipe/fallback) when missing.
"""
from __future__ import annotations

import io
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

from omrpipe.lib import J, LET, load
from omrkern.encode import encode


_RES = None


def _toolkit():
    try:
        import verovio
        return verovio
    except ImportError:
        from omrpipe import fallback
        return fallback.verovio()


def _new_tk():
    """A verovio toolkit with its font resources found. The pip wheel ships them in verovio/data; on some
    machines (Windows) the default lookup misses them, so the path is set explicitly."""
    global _RES
    mod = _toolkit()
    tk = mod.toolkit()
    if hasattr(tk, "getResourcePath") and hasattr(tk, "setResourcePath"):
        import os
        if _RES is None:
            cands = [os.path.join(os.path.dirname(getattr(mod, "__file__", "") or ""), "data"), os.environ.get("VEROVIO_RESOURCES", "")]
            _RES = next((c for c in cands if c and os.path.isfile(os.path.join(c, "Bravura.xml"))), "")
        if _RES and not os.path.isfile(os.path.join(tk.getResourcePath() or "", "Bravura.xml")):
            tk.setResourcePath(_RES)
    return tk


def _svg2png(svg, **kw):
    """SVG to PNG bytes: cairosvg when it has its native cairo library, else PyMuPDF (pure pip, works on
    Windows), else rsvg-convert through the fallback module."""
    try:
        import cairosvg
        return cairosvg.svg2png(bytestring=svg.encode(), **kw)
    except (ImportError, OSError):
        pass
    try:
        import fitz
        doc = fitz.open(stream=svg.encode(), filetype="svg"); pg = doc[0]
        pix = pg.get_pixmap(dpi=96, alpha=False)      # verovio SVG units are px at 96 dpi, so this keeps 1:1
        return pix.tobytes("png")
    except ImportError:
        from omrpipe import fallback
        return fallback.svg2png(svg, **kw)


def _measure_index(kern):
    """Map kern bar numbers (1 = first measure, pickup included) to the renderer's measure positions. Verovio turns a
    run of two or more all-rest bars into ONE multi-bar rest, so after such a run the positions shift (2026-11-15:
    the violin page with printed 2- and 3-bar rests drifted by one, then three systems)."""
    bars, cur, started = [], [], False
    for line in kern.splitlines():
        if line.startswith("="):
            if cur or started:
                bars.append(cur)
            cur = []; started = True; continue
        if not line or line.startswith(("*", "!")):
            continue
        cur.append(line)
    if cur:
        bars.append(cur)

    def all_rest(rows):
        toks = [t for r in rows for f in r.split("\t") for t in f.split(" ") if t and t != "."]
        return bool(toks) and all("r" in t and not any(c in t for c in "abcdefgABCDEFG") for t in toks)
    idx, pos, i = {}, 0, 0
    while i < len(bars):
        j = i
        if all_rest(bars[i]):
            while j + 1 < len(bars) and all_rest(bars[j + 1]):
                j += 1
        pos += 1
        for k in range(i, j + 1):
            idx[k + 1] = pos
        i = j + 1
    return idx


def rend(kern, m0, m1, lin, scale):
    mi = _measure_index(kern)
    m0, m1 = mi.get(m0, m0), mi.get(m1, m1)
    tk = _new_tk()
    tk.setOptions({"breaks": "none", "scale": scale, "adjustPageHeight": True, "adjustPageWidth": True, "pageWidth": 60000,
                   "header": "none", "footer": "none", "spacingLinear": lin, "spacingNonLinear": 0.55})
    tk.loadData(kern); tk.select({"measureRange": f"{m0}-{m1}"}); tk.redoLayout()
    R = Image.open(io.BytesIO(_svg2png(tk.renderToSVG(1), background_color="white"))).convert("RGB")
    bb = Image.eval(R.convert("L"), lambda v: 255 - v).getbbox()
    return R.crop((max(0, bb[0] - 8), max(0, bb[1] - 8), bb[2] + 8, bb[3] + 8))


def block(G_, sp, s, kern, m0, m1, doubtful=()):
    ys = [y for st in s["staves"] for y in st["lines"]]
    x0 = max(0, int(s["x0"]) - 15); y0 = max(0, int(min(ys) - 5 * sp))
    O = G_.crop((x0, y0, min(G_.width, int(s["x1"]) + 15), min(G_.height, int(max(ys) + 5 * sp))))
    scale = 100 * sp / 18.0; lin = 0.25; target = O.width
    R = None; err = None
    for _ in range(4):
        try:
            R = rend(kern, m0, m1, lin, scale)
        except Exception as e:
            err = e; lin = lin * 0.5; continue
        r = target / R.width
        if abs(r - 1) < 0.04:
            break
        lin = max(0.02, min(2.0, lin * r ** 1.3))
    if R is None:
        raise RuntimeError(f"verovio produced no image for bars {m0}-{m1}: {err}")
    R = R.resize((target, max(1, int(R.height * target / R.width))))
    B = Image.new("RGB", (O.width + 70, O.height + R.height + 24), "white"); B.paste(O, (70, 0)); B.paste(R, (70, O.height + 6))
    dr = ImageDraw.Draw(B)
    for b in s["bars"]:
        if b["n"] in doubtful:
            dr.rectangle((70 + int(b["x0"]) - x0, 2, 70 + int(b["x1"]) - x0, O.height - 2), outline=(220, 0, 0), width=3)
            dr.text((70 + int(b["x0"]) - x0 + 4, 4), f"?{b['n']}", fill=(220, 0, 0), font=ImageFont.load_default(size=18))
    dr.text((6, O.height // 2 - 10), f"S{s['n']}", fill=(170, 0, 170), font=ImageFont.load_default(size=22))
    dr.text((6, O.height + R.height // 2), "kern", fill=(0, 90, 200), font=ImageFont.load_default(size=16))
    dr.line((0, B.height - 9, B.width, B.height - 9), fill=(200, 200, 200), width=2)
    return B


def rng(s):
    return s["bars"][0]["n"], s["bars"][-1]["n"] + s["bars"][-1].get("rest_bars", 1) - 1


def run(job, mode, arg=None, profile="full"):
    d, L, g0 = load(job); sp = L["spacing"]; G_ = Image.open(d / "page.png").convert("RGB")
    if mode == "sys":
        S = int(arg); from omrpipe.stages import merge
        reading, E = merge.build(job, "readA", [S]); json.dump(E, open(d / f"layout_sys{S}.json", "w"), default=float)
        kern, _ = encode(str(d / f"layout_sys{S}.json"), reading, convention=profile)
        m0, m1 = rng(L["systems"][S - 1]); first = min(b["n"] for s in E["systems"] for b in s["bars"])
        os.makedirs(d / "cmp", exist_ok=True); p = str(d / "cmp" / f"compare{S}.png")
        block(G_, sp, L["systems"][S - 1], kern, m0 - first + 1, m1 - first + 1).save(p); return [p]
    kern = open(arg if arg else d / "page.krn").read()
    doubtful = set()
    if (d / "doubts.json").exists():
        doubtful = {dd["bar"] for dd in json.load(open(d / "doubts.json"))}
    if (d / "risk.json").exists():
        doubtful |= {int(k) for k, v in json.load(open(d / "risk.json")).items() if v.get("open")}
    blocks = []
    for s in L["systems"]:
        m0, m1 = rng(s); blocks.append(block(G_, sp, s, kern, m0, m1, doubtful))
        os.makedirs(d / "out", exist_ok=True); blocks[-1].save(str(d / "out" / f"system_{s['n']:02d}.png"))
    W = max(b.width for b in blocks); pages = []; cur = []; h = 0
    for b in blocks:
        if cur and h + b.height > 4200:
            pages.append(cur); cur, h = [], 0
        cur.append(b); h += b.height
    pages.append(cur); outs = []; os.makedirs(d / "out", exist_ok=True)
    for i, pg in enumerate(pages, 1):
        C = Image.new("RGB", (W, sum(b.height for b in pg)), "white"); y = 0
        for b in pg:
            C.paste(b, (0, y)); y += b.height
        p = str(d / "out" / f"layout_{i}.png"); C.save(p); outs.append(p)
    tk = _new_tk(); tk.setOptions({"pageWidth": 2100, "pageHeight": 2970, "scale": 40, "footer": "none"}); tk.loadData(kern)
    for i in range(1, tk.getPageCount() + 1):
        png = _svg2png(tk.renderToSVG(i), background_color="white"); p = str(d / "out" / f"score_page{i}.png")
        open(p, "wb").write(png); outs.append(p)
    return outs


if __name__ == "__main__":
    print("\n".join(run(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)))
