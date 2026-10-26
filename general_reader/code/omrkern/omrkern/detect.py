"""Symbol detection: noteheads, stems, accidentals, key signature glyphs."""
from __future__ import annotations

import cv2
import numpy as np


def remove_staff_lines(b: np.ndarray, lm: np.ndarray, sp: float) -> np.ndarray:
    """Erase staff-line pixels except where a symbol crosses the line band (ink just above AND below)."""
    out = b.copy()
    H = b.shape[0]
    m = lm.astype(bool)
    # vertical extent of each line band per column
    up = np.zeros_like(m)
    dn = np.zeros_like(m)
    # top of band: pixel in band whose upper neighbour is not in band
    top = m & ~np.vstack([np.zeros((1, m.shape[1]), bool), m[:-1]])
    bot = m & ~np.vstack([m[1:], np.zeros((1, m.shape[1]), bool)])
    ys, xs = np.nonzero(top)
    keep = np.zeros_like(m)
    for y, x in zip(ys, xs):
        yb = y
        while yb + 1 < H and m[yb + 1, x]:
            yb += 1
        a_ = b[y - 1, x] if y - 1 >= 0 else 0
        c_ = b[yb + 1, x] if yb + 1 < H else 0
        if a_ and c_:
            keep[y:yb + 1, x] = True
    out[m & ~keep] = 0
    return out


def head_kernel_width(b: np.ndarray, sp: float) -> int:
    """Notehead size differs between editions (0.8 to 1.2 spacings wide). Open with growing elliptic
    kernels and stop before the number of head-sized blobs collapses (the kernel no longer fits a head)."""
    default = max(3, int(sp * 0.9))
    prev = None
    widths = sorted({max(3, int(round(sp * f))) for f in np.arange(0.55, 0.96, 0.05)})
    for w in widths:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (w, max(3, int(round(w * 0.78)))))
        o = cv2.morphologyEx(b, cv2.MORPH_OPEN, k)
        n, lab, st, _ = cv2.connectedComponentsWithStats(o)
        c = sum(1 for i in range(1, n) if 0.6 * sp < st[i][2] < 1.6 * sp and 0.5 * sp < st[i][3] < 1.4 * sp)
        if prev is not None and prev[1] > 30 and c < 0.8 * prev[1]:
            return min(default, prev[0])
        prev = (w, c)
    return default


def detect_heads(b: np.ndarray, sp: float):
    """Filled heads by elliptic opening; hollow heads by hole filling then opening."""
    kw = head_kernel_width(b, sp)
    kh = max(3, int(sp * 0.7)) if kw == max(3, int(sp * 0.9)) else max(3, int(round(kw * 0.78)))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kw, kh))
    filled = cv2.morphologyEx(b, cv2.MORPH_OPEN, k)
    # hollow: fill enclosed holes of the ink image
    inv = (1 - b).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    holes = np.zeros_like(b)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if 0.25 * sp < w < 1.4 * sp and 0.15 * sp < h < 1.0 * sp and a < sp * sp:
            holes[lab == i] = 1
    hollow = cv2.morphologyEx(((b | holes) & (holes | b)).astype(np.uint8), cv2.MORPH_OPEN, k)
    hollow = hollow & (1 - filled)
    hollow = cv2.morphologyEx(hollow, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    # staff lines through a hollow head (head on a line) must not count as ink inside the hole
    from .geometry import line_mask
    b_noline = b & (1 - line_mask(b, max(3, int(sp * 3))))
    heads = []
    for mask, kind in ((filled, "filled"), (hollow, "hollow")):
        n, lab, st, cen = cv2.connectedComponentsWithStats(mask)
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if w < 0.75 * sp or h < 0.55 * sp or w > 2.6 * sp:
                continue
            if kind == "hollow":
                if a < 0.35 * sp * sp:
                    continue
                yy, xx = np.mgrid[0:h, 0:w]
                ex = ((xx - w / 2 + 0.5) / (w / 2)) ** 2 + ((yy - h / 2 + 0.5) / (h / 2)) ** 2
                ink = b[y:y + h, x:x + w]
                ring = ink[(ex > 0.45) & (ex <= 1.0)].mean() if ((ex > 0.45) & (ex <= 1.0)).any() else 0
                inner = b_noline[y:y + h, x:x + w][ex < 0.2].mean() if (ex < 0.2).any() else 1
                if ring < 0.6 or inner > 0.25 or w < 1.0 * sp:
                    continue
            fill = a / float(w * h)
            if fill < 0.5:
                continue
            nv = max(1, int(round(h / (sp * 0.95))))  # vertically stacked heads (chords of seconds/thirds)
            nh = max(1, int(round(w / (sp * 1.05))))
            if kind == "hollow":
                # centre a hollow head on its hole (the hole may be split by a staff line); a stem stub or the
                # line itself makes the opened blob taller than the head, which must not split it in two
                hy, hx = np.nonzero(holes[y:y + h, x:x + w])
                if len(hy) and nh == 1:
                    hyc = (hy.min() + hy.max()) / 2.0
                    hxc = (hx.min() + hx.max()) / 2.0
                    nholes_v = len(set(np.round(np.nonzero(np.diff(np.r_[0, np.bincount(hy, minlength=h) > 0, 0].astype(int)) == 1)[0])))
                    if nv <= 2 and nholes_v <= 2 and (hy.max() - hy.min()) < sp * 0.95:
                        heads.append(dict(x=float(x + hxc), y=float(y + hyc), w=int(w), h=int(h), kind=kind,
                                          fill=round(float(a / float(w * h)), 2), small=False, hole_centred=True))
                        continue
            if nv == 1 and nh == 1:
                heads.append(dict(x=float(cen[i][0]), y=float(cen[i][1]), w=int(w), h=int(h), kind=kind,
                                  fill=round(float(fill), 2),
                                  small=bool(w < 0.8 * sp and h < 0.6 * sp)))
                continue
            sub = (lab[y:y + h, x:x + w] == i)
            for jx in range(nh):
                xa, xb = int(jx * w / nh), int((jx + 1) * w / nh)
                for jy in range(nv):
                    ya, yb = int(jy * h / nv), int((jy + 1) * h / nv)
                    part = sub[ya:yb, xa:xb]
                    if part.sum() < 0.3 * sp * sp:
                        continue
                    yy, xx = np.nonzero(part)
                    heads.append(dict(x=float(x + xa + xx.mean()), y=float(y + ya + yy.mean()), w=int(xb - xa),
                                      h=int(yb - ya), kind=kind, small=False, split=True))
    return heads


def stem_mask(b: np.ndarray, sp: float) -> np.ndarray:
    closed = cv2.morphologyEx(b, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 5)))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, int(sp * 2.0)))
    return cv2.morphologyEx(closed, cv2.MORPH_OPEN, vk)


def stem_direction(vm: np.ndarray, head: dict, sp: float) -> str:
    """'up' (stem on the right going up), 'down' (left, going down), 'both', or 'none'."""
    x, y, w = head["x"], head["y"], head["w"]
    H, W = vm.shape

    def run(xc, direction):
        best = 0
        for xx in range(int(xc - 3), int(xc + 4)):
            if not 0 <= xx < W:
                continue
            yy = int(y)
            n = 0
            gap = 0
            started = False
            lim0 = int(sp * 1.3)
            while 0 <= yy < H:
                if vm[yy, xx]:
                    n += 1 + (gap if started else 0)
                    gap = 0
                    started = True
                else:
                    gap += 1
                    if (started and gap > 2) or (not started and gap > lim0):
                        break
                yy += direction
            best = max(best, n)
        return best

    up = run(x + w / 2 - 1, -1)
    dn = run(x - w / 2 + 1, +1)
    up_ok, dn_ok = up > 2.2 * sp, dn > 2.2 * sp
    if up_ok and dn_ok:
        return "both"
    if up_ok:
        return "up"
    if dn_ok:
        return "down"
    return "none"


def classify_accidental(comp: np.ndarray, sp: float):
    """comp: binary crop of one glyph (staff lines removed). Returns (type, confidence, features)."""
    h, w = comp.shape
    cols = comp.sum(0).astype(float)
    # vertical strokes = columns with long runs
    # column coverage: vertical strokes cover much of the glyph height even when the print breaks them
    cov = comp.mean(0)
    strokes = []
    for thr in (0.75, 0.55, 0.42):
        groups = []
        for x in range(w):
            if cov[x] >= thr:
                if groups and x - groups[-1][-1] <= 1:
                    groups[-1].append(x)
                else:
                    groups.append([x])
        # split a group where coverage dips between two peaks
        out_g = []
        for g in groups:
            if len(g) >= 3:
                c = cov[g]
                cut = None
                for k in range(1, len(g) - 1):
                    if c[k] < c[:k].max() - 0.12 and c[k] < c[k + 1:].max() - 0.12:
                        cut = k if cut is None or c[k] < c[cut] else cut
                if cut is not None:
                    out_g += [g[:cut], g[cut + 1:]]
                    continue
            out_g.append(g)
        if len([g for g in out_g if g]) >= 2:
            strokes = [g for g in out_g if g]
            break
        if not strokes:
            strokes = [g for g in out_g if g]
    strokes.sort(key=lambda s_: -cov[s_].max())
    strokes = sorted(strokes[:2], key=lambda s_: s_[0])
    ns = len(strokes)
    wr = w / sp
    hr = h / sp
    feat = dict(width=round(wr, 2), height=round(hr, 2), strokes=ns)
    if ns >= 2:
        # vertical extents of the two strokes
        ext = []
        for s in strokes[:2]:
            c = comp[:, s].max(1)
            yy = np.nonzero(c)[0]
            ext.append((yy.min(), yy.max()))
        (t0, b0), (t1, b1) = ext
        feat.update(left_top=int(t0), left_bot=int(b0), right_top=int(t1), right_bot=int(b1))
        offset = ((t1 - t0) + (b1 - b0)) / (2 * sp)   # natural: right stroke lower than left
        # horizontal ink beyond the strokes (sharp cross bars stick out)
        xl, xr = strokes[0][0], strokes[1][-1]
        outside = (cols[:xl].sum() + cols[xr + 1:].sum()) / max(1.0, cols.sum())
        feat.update(offset=round(offset, 2), outside=round(outside, 2))
        s_sharp = int(wr > 0.85) + int(outside > 0.12) + int(offset < 0.45)
        s_nat = int(wr < 0.85) + int(outside < 0.12) + int(offset > 0.45)
        if s_sharp > s_nat:
            return "#", s_sharp / 3, feat
        if s_nat > s_sharp:
            return "n", s_nat / 3, feat
        return "?", 0.3, feat
    if ns == 1:
        x = strokes[0][-1]
        right = comp[:, x + 1:]
        if right.size == 0 or right.sum() == 0:
            return "?", 0.2, feat
        yy = np.nonzero(right)[0]
        low = float((yy > h * 0.45).mean())
        feat.update(stroke_x=round(strokes[0][0] / w, 2), right_low=round(low, 2))
        # natural with a broken right stroke: ink continues below the bottom of the left stroke
        lb = int(np.nonzero(comp[:, strokes[0][0]:strokes[0][-1] + 1].max(1))[0].max())
        below = comp[lb + 2:, x + 1:]
        if below.size and below.sum() >= 0.35 * sp and below.max(0).sum() <= 3 and strokes[0][0] < 0.4 * w:
            return "n", 0.7, feat
        if low > 0.6 and strokes[0][0] < 0.4 * w and hr > 1.5:
            return "-", min(1.0, 0.6 + 0.4 * (low - 0.6) / 0.3), feat
        return "?", 0.3, feat
    return "?", 0.1, feat


def find_accidentals(b_nolines: np.ndarray, heads, sp: float, geoms):
    """For each head, gather the glyph pieces just left of it (a sign is often split by staff-line
    removal or faint print), classify the union. Returns list of accidental dicts."""
    out = []
    n, lab, st, _ = cv2.connectedComponentsWithStats(b_nolines)
    hk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(3, int(sp * 0.9)), max(3, int(sp * 0.7))))
    H, W = b_nolines.shape
    for hd in heads:
        xl, y = hd["x"] - hd["w"] / 2, hd["y"]
        xa, xb = int(xl - sp * 2.2), int(xl - sp * 0.05)
        ya, yb = int(y - sp * 0.45), int(y + sp * 0.45)
        if xa < 0 or ya < 0 or yb >= H:
            continue
        seeds = [i for i in np.unique(lab[ya:yb, xa:xb]) if i > 0]
        if not seeds:
            continue
        # nearest seed component to the head (by its right edge)
        def ok_piece(i):
            cx, cy, cw, ch, ca = st[i]
            if ch > 4.5 * sp or cw > 1.8 * sp or ca < 0.25 * sp:
                return False
            if cx + cw > xl + 0.35 * sp:
                return False
            for o in heads:
                if o is not hd and cx <= o["x"] <= cx + cw and cy <= o["y"] <= cy + ch:
                    # a stemless, unconfirmed "head" inside a sign is usually part of the sign itself
                    if o.get("stem") == "none" or o.get("kind") == "hollow":
                        continue
                    return False
            return True
        seeds = [i for i in seeds if ok_piece(i)]
        if not seeds:
            continue
        seeds = [i for i in seeds if st[i][2] >= 0.45 * sp]   # not a bare stem
        if not seeds:
            continue
        seeds.sort(key=lambda i: -(st[i][0] + st[i][2]))
        first = seeds[0]
        gx0 = st[first][0]
        gx1 = st[first][0] + st[first][2]
        # add pieces that overlap the first piece horizontally and lie within 2 spacings vertically
        pieces = [first]
        cand = [i for i in np.unique(lab[max(0, int(y - sp * 2.2)):int(y + sp * 2.2), max(0, int(gx0 - 2)):int(gx1 + 2)])
                if i > 0 and i != first]
        for i in cand:
            cx, cy, cw, ch, ca = st[i]
            if not ok_piece(i):
                continue
            ov = min(cx + cw, gx1) - max(cx, gx0)
            if ov < 0.5 * min(cw, gx1 - gx0):
                continue
            if cy > y + sp * 2.2 or cy + ch < y - sp * 2.2:
                continue
            pieces.append(i)
        bx0 = min(st[i][0] for i in pieces)
        by0 = min(st[i][1] for i in pieces)
        bx1 = max(st[i][0] + st[i][2] for i in pieces)
        by1 = max(st[i][1] + st[i][3] for i in pieces)
        cw, ch = bx1 - bx0, by1 - by0
        if not (1.5 * sp < ch < 4.3 * sp and 0.35 * sp < cw < 1.8 * sp):
            continue
        comp = np.isin(lab[by0:by1, bx0:bx1], pieces).astype(np.uint8)
        if cv2.morphologyEx(comp, cv2.MORPH_OPEN, hk).sum() > 0.5 * sp * sp:
            continue  # contains a notehead: a neighbouring note, not an accidental
        comp = cv2.morphologyEx(comp, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 5)))
        t, conf, feat = classify_accidental(comp, sp)
        out.append(dict(head=hd["id"], type=t, conf=round(float(conf), 2), x=float(bx0 + cw / 2),
                        y=float(by0 + ch / 2), bbox=[int(bx0), int(by0), int(cw), int(ch)], feat=feat,
                        pieces=len(pieces), anchor_dy=0.0))
    # one sign belongs to one head: keep the head nearest to the sign's anchor
    by_glyph = {}
    hy = {h["id"]: (h["x"], h["y"]) for h in heads}
    for a in out:
        bx, by, bw, bh = a["bbox"]
        anchor = by + bh * (0.68 if a["type"] == "-" else 0.5)
        hx, hyy = hy[a["head"]]
        a["anchor_dy"] = round(abs(hyy - anchor) / sp, 2)
        key = (bx, by, bw, bh)
        cost = abs(hyy - anchor) + 0.3 * abs(hx - (bx + bw))
        if key not in by_glyph or cost < by_glyph[key][0]:
            by_glyph[key] = (cost, a)
    keep = [v[1] for v in by_glyph.values()]
    return [a for a in keep if a["anchor_dy"] <= 0.7]


def key_signature(b_nolines: np.ndarray, geom, x_from: float, x_to: float, sp: float):
    """Count sharps or flats between the clef and the first symbol. Returns (type, count, glyphs)."""
    L0, L4 = geom.lines_at(x_from)[0], geom.lines_at(x_from)[4]
    ya, yb = int(L0 - sp * 2), int(L4 + sp * 2)
    xa, xb = int(x_from), int(x_to)
    ya, xa = max(0, ya), max(0, xa)
    if xb - xa < 3 or yb - ya < 3:
        return None, 0, []
    sub = np.ascontiguousarray(b_nolines[ya:yb, xa:xb])
    n, lab, st, _ = cv2.connectedComponentsWithStats(sub)
    glyphs = []
    for i in range(1, n):
        cx, cy, cw, ch, ca = st[i]
        if 1.6 * sp < ch < 4.2 * sp and 0.4 * sp < cw < 1.6 * sp:
            comp = (lab[cy:cy + ch, cx:cx + cw] == i).astype(np.uint8)
            t, conf, feat = classify_accidental(comp, sp)
            if t in "#-":
                glyphs.append(dict(type=t, x=float(xa + cx + cw / 2), conf=conf))
    glyphs.sort(key=lambda g: g["x"])
    # consecutive glyphs only (gap < 1.6 sp)
    run = []
    for g in glyphs:
        if run and g["x"] - run[-1]["x"] > 1.6 * sp:
            break
        run.append(g)
    if not run:
        return None, 0, []
    t = max("#-", key=lambda c: sum(g["type"] == c for g in run))
    return t, sum(g["type"] == t for g in run), run


def clef_end(b_nolines: np.ndarray, geom, x0: float, sp: float) -> float:
    """Right edge of the clef: the tall glyph that starts near the system's left edge."""
    L = geom.lines_at(x0)
    ya, yb = max(0, int(L[0] - sp * 3)), int(L[4] + sp * 3)
    xa, xb = max(0, int(x0)), int(x0 + sp * 6)
    if xb - xa < 3 or yb - ya < 3:
        return x0 + sp * 3.0
    sub = np.ascontiguousarray(b_nolines[ya:yb, xa:xb])
    n, lab, st, _ = cv2.connectedComponentsWithStats(sub)
    best = None
    for i in range(1, n):
        cx, cy, cw, ch, ca = st[i]
        if cx < sp * 2.5 and ch > 2.8 * sp and cw > 1.2 * sp:
            e = xa + cx + cw
            best = e if best is None else max(best, e)
    if best is None:
        return x0 + sp * 3.0
    # bass clef dots sit just right of the clef body
    return best + sp * 0.6
