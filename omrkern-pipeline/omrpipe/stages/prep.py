"""prep: SOURCE [PAGE] -> jobs/JOB/page.png (native pixels), layout_detected.json, layout.json, seg/overview_N.png

Measures everything the readers will later rely on:
- the page image at its native resolution (the embedded scan of a PDF page via pdfimages; pdftoppm at
  300 dpi only when the page is not a single embedded image); no upscaling of the page itself
- deskew angle (applied only when above 0.3 degrees, so small skews keep the native pixels)
- staves from 5-line groups in vertical strips, per-column line fits with outlier rejection
- systems (staves joined by a vertical stroke at the left), bar line candidates
- ledger strokes above and below every staff (measured, with their offset from the extrapolated position)
- one-beam thickness of the page
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from scipy.signal import find_peaks

from omrpipe.lib import J, LET, binar, save_json, say, sys_box
from omrkern import geometry as G


def _native_image_fitz(src: str, page: int):
    """Same as native_image without poppler: PyMuPDF (pip install pymupdf). Embedded image when the page
    holds exactly one, else a 300 dpi render."""
    try:
        import fitz
    except ImportError:
        sys.exit("no pdfimages on PATH and no PyMuPDF: `pip install pymupdf` (or install poppler-utils)")
    doc = fitz.open(src); pg = doc[page - 1]
    imgs = pg.get_images(full=True)
    if len(imgs) == 1:
        pix = fitz.Pixmap(doc, imgs[0][0])
        if pix.n - pix.alpha >= 3:
            pix = fitz.Pixmap(fitz.csGRAY, pix)
        elif pix.alpha:
            pix = fitz.Pixmap(pix, 0)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, -1)[:, :, 0].copy()
        if arr.shape[1] > 400:
            ppi = round(pix.width / max(pg.rect.width, 1) * 72)
            return arr, f"embedded image {arr.shape[1]}x{arr.shape[0]} ({ppi} ppi, PyMuPDF)"
    pix = pg.get_pixmap(dpi=300, colorspace=fitz.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy(), "rendered at 300 dpi (PyMuPDF)"


def native_image(src: str, page: int, out_dir: Path):
    """Return a grayscale page image. For a PDF: the embedded image when the page holds exactly one,
    else a 300 dpi render."""
    src = str(src)
    if not src.lower().endswith(".pdf"):
        g = cv2.imread(src, 0)
        if g is None:
            sys.exit(f"cannot read image {src}")
        return g, "image file"
    if not shutil.which("pdfimages"):
        return _native_image_fitz(src, page)
    with tempfile.TemporaryDirectory() as td:
        lst = subprocess.run(["pdfimages", "-list", "-f", str(page), "-l", str(page), src], capture_output=True, text=True).stdout
        rows = [l.split() for l in lst.splitlines()[2:] if l.strip()]
        if len(rows) == 1:
            subprocess.run(["pdfimages", "-png", "-f", str(page), "-l", str(page), src, f"{td}/im"], check=True)
            files = sorted(Path(td).glob("im*.png"))
            if files:
                g = cv2.imread(str(files[0]), 0)
                if g is not None and g.shape[1] > 400:
                    return g, f"embedded image {g.shape[1]}x{g.shape[0]} ({rows[0][-2] if len(rows[0]) > 2 else '?'} ppi)"
        subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", "300", "-gray", "-png", src, f"{td}/raw"], check=True)
        files = sorted(Path(td).glob("raw*.png"))
        return cv2.imread(str(files[0]), 0), "rendered at 300 dpi"


def staves_in_strip(b, sp, xa, xb):
    lm = G.line_mask(b[:, xa:xb], int(sp * 3)); prof = np.convolve(lm.sum(1).astype(float), np.ones(3) / 3, "same")
    pk, _ = find_peaks(prof, height=0.08 * max(prof.max(), 1), distance=max(2, int(sp * 0.5)))
    # five peaks in a row, each gap 0.75 to 1.3 staff spaces; extra peaks from beams, ledger lines or text next to the
    # staff are skipped instead of spoiling the group (2026-11-15: dense 16th beams hid whole staves)
    pk = [int(y) for y in pk]; out = []; used = set()
    for i, y0 in enumerate(pk):
        if y0 in used:
            continue
        seq = [y0]
        for y in pk[i + 1:]:
            dy = y - seq[-1]
            if dy < 0.75 * sp:
                continue
            if dy <= 1.3 * sp:
                seq.append(y)
            else:
                break
            if len(seq) == 5:
                break
        if len(seq) == 5:
            out.append((seq[0], seq[-1])); used.update(seq)
    return out


def local_fit(b, st, sp, win=40):
    """Per-column five-line positions with outlier rejection: a window whose fit is more than 0.25 space
    from the staff median (it locked onto a ledger line or a beam) is replaced by the median."""
    lm = G.line_mask(b, int(sp * 2.5)); xs, Y = [], []
    base = np.array(st["lines"])
    for xc in range(st["x0"] + win // 2, st["x1"], win):
        xa, xb = max(st["x0"], xc - win // 2), min(st["x1"], xc + win // 2); cur = []
        for y in base:
            ya, yb = int(y - sp * 0.45), int(y + sp * 0.45) + 1; seg = lm[ya:yb, xa:xb].sum(1).astype(float)
            cur.append(ya + float(np.average(np.arange(len(seg)), weights=seg)) if seg.sum() >= (xb - xa) * 0.3 else np.nan)
        cur = np.array(cur); k = np.arange(5); ok = ~np.isnan(cur)
        if ok.sum() >= 3:
            a, c = np.polyfit(k[ok], cur[ok], 1); fit = a * k + c
            cur = np.where(np.isnan(cur) | (np.abs(cur - fit) > sp * 0.25), fit, cur)
        else:
            cur = base.copy()
        xs.append(xc); Y.append(cur)
    xs = np.array(xs, float); Y = np.array(Y, float)
    if len(xs) == 0:
        return [float(st["x0"])], [list(map(float, base))], 0
    # outliers: distance from a straight-line trend of the top line larger than 0.25 space
    trend = np.polyval(np.polyfit(xs, Y[:, 0], 1), xs) if len(xs) > 2 else Y[:, 0]
    bad = np.abs(Y[:, 0] - trend) > sp * 0.25
    for i in np.where(bad)[0]:
        Y[i] = Y[i] - (Y[i, 0] - trend[i])
    return xs.tolist(), Y.tolist(), int(bad.sum())


def ledger_strokes(g, b, L_systems, sp):
    """Short thin horizontal strokes above/below each staff: ledger lines, with the measured offset from
    the position extrapolated from the staff spacing."""
    from omrpipe.lib import lines_at
    H, W = b.shape; out = []
    tmax = max(3, int(round(sp * 0.3)))          # a ledger line is at most this thick; beams are thicker

    def runs(row, xa, xb):
        r = np.flatnonzero(np.diff(np.r_[0, row[xa:xb], 0]))
        return [(xa + r[i], xa + r[i + 1]) for i in range(0, len(r), 2)]
    for s in L_systems:
        xa, xb = int(s["x0"]), int(s["x1"]) + 1
        for si, st in enumerate(s["staves"]):
            lo = (s["staves"][si - 1]["lines"][4] + st["lines"][0]) / 2 if si > 0 else max(0, st["lines"][0] - sp * 7)
            hi = (st["lines"][4] + s["staves"][si + 1]["lines"][0]) / 2 if si + 1 < len(s["staves"]) else min(H - 1, st["lines"][4] + sp * 7)
            found = []
            for side, ya, yb in (("above", int(lo), int(st["lines"][0] - sp * 0.6)), ("below", int(st["lines"][4] + sp * 0.6), int(hi))):
                for y in range(max(1, ya), min(H - 2, yb)):
                    for x0_, x1_ in runs(b[y], xa, xb):
                        w = x1_ - x0_
                        if not (sp * 1.4 <= w <= sp * 3.6):
                            continue
                        # thin: the rows tmax above and below must not carry the same stroke
                        third = max(2, w // 3)

                        def cover(yy):
                            # the outer thirds only: a head sitting on the ledger covers the middle above and below
                            if not 0 <= yy < H:
                                return 0
                            return max(b[yy, x0_:x0_ + third].mean(), b[yy, x1_ - third:x1_].mean())
                        if cover(y - tmax) > 0.6 or cover(y + tmax) > 0.6:
                            continue
                        # a ledger carries ink on both sides of its centre third (a head may hide the middle)
                        if b[y, x0_:x0_ + third].mean() < 0.6 or b[y, x1_ - third:x1_].mean() < 0.6:
                            continue
                        found.append((y, x0_, x1_))
            # merge rows of one stroke (adjacent rows, overlapping x)
            found.sort(); merged = []
            for y, x0_, x1_ in found:
                for m in merged:
                    if y - m["ys"][-1] <= 1 and min(x1_, m["x1"]) - max(x0_, m["x0"]) > 0.5 * (x1_ - x0_):
                        m["ys"].append(y); m["x0"] = min(m["x0"], x0_); m["x1"] = max(m["x1"], x1_); break
                else:
                    merged.append(dict(ys=[y], x0=x0_, x1=x1_))
            for m in merged:
                if len(m["ys"]) > tmax:
                    continue
                yc = float(np.mean(m["ys"])); xc = (m["x0"] + m["x1"]) / 2
                # a ledger line carries a head or a stem: ink above and below it near its centre. A slur
                # apex (thin, nearly horizontal) has neither and is rejected here.
                ra, rb = int(yc - sp * 0.8), int(yc + sp * 0.8) + 1
                rows = [r_ for r_ in range(max(0, ra), min(H, rb)) if r_ < min(m["ys"]) - 1 or r_ > max(m["ys"]) + 1]
                box = b[np.ix_(rows, range(int(m["x0"]), int(m["x1"]) + 1))] if rows else np.zeros((1, 1))
                # longest vertical ink run in any column of the box: a head (about 1 space) or a stem
                best = 0
                for col in box.T:
                    r_ = 0
                    for v in col:
                        r_ = r_ + 1 if v else 0
                        best = max(best, r_)
                if best < sp * 0.45:
                    continue
                Lx = lines_at(st, xc); spx = (Lx[4] - Lx[0]) / 4
                if yc > Lx[4]:
                    k = (yc - Lx[4]) / spx; base = Lx[4]; sgn = 1; side = "below"
                else:
                    k = (Lx[0] - yc) / spx; base = Lx[0]; sgn = -1; side = "above"
                n = int(round(k))
                if n < 1 or abs(k - n) > 0.35:
                    continue
                exp = base + sgn * n * spx
                out.append(dict(system=s["n"], staff=si, side=side, n=n, x0=float(m["x0"]), x1=float(m["x1"]), y=round(yc, 1),
                                y_expected=round(float(exp), 1), offset=round(float(yc - exp), 1), thick=len(m["ys"])))
    return out


def beam_thickness(b, L_systems, sp):
    """Dominant thickness of long horizontal dark bands that are not staff lines: the one-beam thickness."""
    hor = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (int(sp * 2.0), 1)))
    mask = hor.copy()
    for s in L_systems:
        for st in s["staves"]:
            for y in st["lines"]:
                yy = int(round(y)); mask[max(0, yy - 2):yy + 3, :] = 0
    runs = []
    for x in range(0, mask.shape[1], 3):
        col = mask[:, x]; r = 0
        for v in col:
            if v:
                r += 1
            elif r:
                runs.append(r); r = 0
    runs = np.array(runs)
    runs = runs[(runs >= max(3, sp * 0.3)) & (runs <= sp * 0.9)]
    if len(runs) < 20:
        return None
    hist = np.bincount(runs.astype(int))
    return int(hist.argmax())


def run(job: str, src: str, page: int = 1):
    d = J(job); (d / "seg").mkdir(parents=True, exist_ok=True)
    g0, how = native_image(src, page, d)
    H0, W0 = g0.shape
    r = G.deskew(g0); g, ang = (r if isinstance(r, tuple) else (r, 0.0))
    if abs(ang) < 0.3:
        g, ang_applied = g0, 0.0
    else:
        ang_applied = ang
    b = binar(g); sp = G.staff_spacing(b)
    cv2.imwrite(str(d / "page.png"), g); H, W = g.shape
    allst = sorted(st for f in np.arange(0.12, 0.85, 0.06) for st in staves_in_strip(b, sp, int(W * f), int(W * (f + 0.08))))
    clus = []
    for t, bt in allst:
        if clus and t - clus[-1][-1][0] < sp * 2:
            clus[-1].append((t, bt))
        else:
            clus.append([(t, bt)])
    staves = [(float(np.median([c[0] for c in cl])), float(np.median([c[1] for c in cl]))) for cl in clus if len(cl) >= 2]
    dark = (g < 170) | (b > 0)          # adaptive binarisation keeps faint staff lines at the page edge
    border = np.where((g < 100).mean(0) > 0.5)[0]   # scanner border: columns dark over most of the page height
    if len(border):
        dark[:, border] = False

    def ends(top, bot):
        ys = [int(round(top + k * (bot - top) / 4)) for k in range(5)]; tol = max(3, int(sp * 0.5))
        ok = np.array([sum(dark[y - tol:y + tol + 1, x].any() for y in ys) >= 4 for x in range(W)], float)
        sm = np.convolve(ok, np.ones(30) / 30, "same"); xs = np.where(sm >= 0.5)[0]
        return (int(xs.min()), int(xs.max())) if len(xs) else (0, W - 1)
    staves = [dict(lines=[t + k * (bt - t) / 4 for k in range(5)], x=ends(t, bt)) for t, bt in staves]
    DROP = {int(v) for v in os.environ.get("DROPSTAFF", "").split(",") if v}
    staves = [s for i, s in enumerate(staves) if i not in DROP]
    for v in [v for v in os.environ.get("ADDSTAFF", "").split(",") if v]:
        t0, b0 = map(float, v.split(":")); staves.append(dict(lines=[t0 + k * (b0 - t0) / 4 for k in range(5)], x=ends(int(t0), int(b0))))
    staves.sort(key=lambda s: s["lines"][0])
    kept = []
    for s in staves:
        if kept and s["lines"][0] < kept[-1]["lines"][4] + sp:
            continue
        kept.append(s)
    staves = kept
    vk = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, int(sp * 2))))

    def joined(a, c):
        ya, yb = int(a["lines"][4]) + 2, int(c["lines"][0]) - 2
        if yb <= ya:
            return True
        x0 = min(a["x"][0], c["x"][0]); cols = list(range(max(0, x0 - int(sp * 3)), min(W, x0 + int(sp * 2))))
        return max(vk[ya:yb, x].mean() for x in cols) > 0.9
    GROUP = int(os.environ.get("GROUP", "0")); systems = []
    if GROUP:
        systems = [staves[k:k + GROUP] for k in range(0, len(staves), GROUP)]
    else:
        for st in staves:
            if systems and joined(systems[-1][-1], st):
                systems[-1].append(st)
            else:
                systems.append([st])
    CTH = float(os.environ.get("CANDTH", "0.9"))
    VS = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, int(sp * 3))))
    out = []; outliers = 0
    for n, sts in enumerate(systems, 1):
        x0 = min(s["x"][0] for s in sts); x1 = max(s["x"][1] for s in sts)
        cov = np.min([VS[int(s["lines"][0]) + 1:int(s["lines"][4]), :].mean(0) for s in sts], axis=0)
        xs = [x for x in range(x0 + int(sp * 3), min(W, x1 + int(sp))) if cov[max(0, x - 1):x + 2].max() > CTH]
        grp = []
        for x in xs:
            if grp and x - grp[-1][-1] <= 2:
                grp[-1].append(x)
            else:
                grp.append([x])
        cands = [float(np.mean(gp)) for gp in grp if len(gp) <= sp * 0.8]
        stv = []
        for i, s in enumerate(sts):
            xs_, Y_, nbad = local_fit(b, dict(lines=s["lines"], x0=s["x"][0], x1=s["x"][1]), sp); outliers += nbad
            stv.append(dict(index=i, lines=s["lines"], x0=s["x"][0], x1=s["x"][1], xs=xs_, Y=Y_, fit_outliers=nbad))
        out.append(dict(n=n, staves=stv, x0=float(x0), x1=float(x1), header_end=float(x0 + sp * 8), cands=cands, key_signature=[],
                        bars=[dict(n=1, x0=float(x0), x1=float(x1), barline=None)]))
    ledgers = ledger_strokes(g, b, out, sp); beam_px = beam_thickness(b, out, sp)
    L = dict(image=str(d / "page.png"), deskewed=str(d / "page.png"), source=str(src), page=page, image_how=how, angle=float(ang_applied),
             angle_measured=float(ang), spacing=float(sp), image_size=[W, H], default_clefs=["G2"] * 16, systems=out, warnings=[], heads=[],
             accidentals=[], ledgers=ledgers, beam_px=beam_px)
    save_json(d / "layout_detected.json", L); save_json(d / "layout.json", L)
    from omrpipe.stages.overviews import draw
    ovs = draw(job)
    spp = [len(s["staves"]) for s in out]
    kind = "single-staff part" if max(spp) == 1 else ("piano / two-staff" if max(spp) == 2 else f"score with up to {max(spp)} staves")
    off = [k["offset"] for k in ledgers]
    say(f"STAGE 0 page prep: {os.path.basename(str(src))}{' p.' + str(page) if str(src).lower().endswith('.pdf') else ''}; {how}; {W}x{H} px, "
        f"deskew {ang:.2f} deg ({'applied' if ang_applied else 'not applied'}); staff spacing {sp:.1f} px; staves {len(staves)}; systems {len(out)}; "
        f"staves per system {spp} ({kind}); bar line candidates {[len(s['cands']) for s in out]}; staff-fit outliers {outliers}; "
        f"ledger strokes {len(ledgers)} (mean offset {np.mean(off):+.1f} px, max {max(map(abs, off), default=0):.1f}); one beam {beam_px} px")
    say("overviews:", " ".join(ovs))
    return L


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1)
