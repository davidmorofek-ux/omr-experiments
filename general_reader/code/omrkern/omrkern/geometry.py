"""Page geometry: deskew, staff detection, local staff lines, systems, bar lines."""
from __future__ import annotations

import cv2
import numpy as np


def load_gray(path: str) -> np.ndarray:
    im = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise FileNotFoundError(path)
    return im


def binarize(gray: np.ndarray) -> np.ndarray:
    """Dark pixels = 1 (Otsu, with a floor so faint scans keep thin lines)."""
    t, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    t = min(max(t, 120), 200)
    return (gray < t).astype(np.uint8)


def line_mask(b: np.ndarray, min_len: int) -> np.ndarray:
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (min_len, 1))
    return cv2.morphologyEx(b, cv2.MORPH_OPEN, k)


def _rotate(gray: np.ndarray, angle: float) -> np.ndarray:
    h, w = gray.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)


def deskew(gray: np.ndarray, max_deg: float = 3.0, step: float = 0.05):
    """Rotation that maximises the peakiness of the horizontal projection."""
    small = cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    b = binarize(small).astype(np.float32)

    def score(a):
        r = _rotate((1 - b) * 255, a)
        p = (r < 128).sum(1).astype(np.float64)
        return float((p ** 2).sum())

    best, best_s = 0.0, -1
    for a in np.arange(-max_deg, max_deg + 1e-9, 0.25):
        s = score(a)
        if s > best_s:
            best, best_s = a, s
    for a in np.arange(best - 0.25, best + 0.25 + 1e-9, step):
        s = score(a)
        if s > best_s:
            best, best_s = a, s
    best = round(float(best), 2)
    return (_rotate(gray, best) if abs(best) > 1e-6 else gray.copy()), best


def staff_spacing(b: np.ndarray) -> float:
    """Most common vertical distance between line rows (run-length histogram)."""
    lm = line_mask(b, max(30, b.shape[1] // 25))
    prof = lm.sum(1)
    rows = np.where(prof > 0.25 * prof.max())[0]
    centers = []
    for r in rows:
        if centers and r - centers[-1][-1] <= 2:
            centers[-1].append(r)
        else:
            centers.append([r])
    c = np.array([np.mean(g) for g in centers])
    d = np.diff(c)
    d = d[(d > 4) & (d < 40)]
    if len(d) == 0:
        raise RuntimeError("no staff lines found")
    hist = np.bincount(np.round(d).astype(int))
    return float(np.average(d[np.abs(d - hist.argmax()) <= 1.5]))


def find_staves(b: np.ndarray, sp: float):
    """Return list of staves: dict(top, bottom, x0, x1, lines=[5 y])."""
    lm = line_mask(b, max(int(sp * 6), b.shape[1] // 25))
    prof = lm.sum(1).astype(float)
    from scipy.signal import find_peaks
    pk, _ = find_peaks(prof, height=0.12 * prof.max(), distance=max(2, int(sp * 0.6)))
    ys = []
    for p_ in pk:
        w = prof[max(0, p_ - 1):p_ + 2]
        ys.append(float(np.average(np.arange(p_ - 1, p_ + 2)[:len(w)], weights=w + 1e-9)))
    ys = np.array(ys)
    groups = [[int(p_)] for p_ in pk]
    W = lm.shape[1]
    def coverage(y):
        band = lm[max(0, int(round(y)) - 1):int(round(y)) + 2].max(0)
        wins = [band[x:x + 40].mean() > 0.5 for x in range(0, W - 40, 40)]
        return float(np.mean(wins))
    strength = np.array([coverage(y) for y in ys])
    cands = []
    for i, y in enumerate(ys):
        pick, err = [i], 0.0
        for k in range(1, 5):
            d = np.abs(ys - (y + k * sp))
            j = int(d.argmin())
            if d[j] > 0.3 * sp:
                break
            pick.append(j)
            err += d[j]
        if len(pick) == 5:
            cands.append((err / sp - 2.0 * strength[pick].sum(), pick))
    cands.sort()
    used, chosen = set(), []
    for err, pick in cands:
        lo, hi = ys[pick[0]] - 0.5 * sp, ys[pick[-1]] + 0.5 * sp
        if any(not (hi < a or lo > b_) for a, b_ in used):
            continue
        used.add((lo, hi))
        chosen.append(pick)
    staves = []
    for pick in sorted(chosen, key=lambda p: ys[p[0]]):
        lines = [float(ys[j]) for j in pick]
        band = lm[int(lines[0]) - 1:int(lines[-1]) + 2]
        cols = np.where(band.sum(0) >= 3)[0]
        x0, x1 = (int(cols.min()), int(cols.max())) if len(cols) else (0, b.shape[1] - 1)
        staves.append(dict(lines=lines, top=lines[0], bottom=lines[-1], x0=x0, x1=x1))
    return staves


def local_lines(b: np.ndarray, staff: dict, sp: float, win: int = 60):
    """Sample the 5 line positions every `win` px; returns (xs, Y[k, 5])."""
    lm = line_mask(b, int(sp * 2.5))
    xs, Y = [], []
    prev = np.array(staff["lines"])
    for xc in range(staff["x0"] + win // 2, staff["x1"], win):
        xa, xb = max(staff["x0"], xc - win // 2), min(staff["x1"], xc + win // 2)
        cur = []
        for y in prev:
            ya, yb = int(y - sp * 0.4), int(y + sp * 0.4) + 1
            seg = lm[ya:yb, xa:xb].sum(1).astype(float)
            if seg.sum() < (xb - xa) * 0.3:
                cur.append(y)
            else:
                cur.append(ya + float(np.average(np.arange(len(seg)), weights=seg)))
        cur = np.array(cur)
        # keep the five lines evenly spaced: fit a line through them
        k = np.arange(5)
        a, c = np.polyfit(k, cur, 1)
        fit = a * k + c
        cur = np.where(np.abs(cur - fit) > sp * 0.25, fit, cur)
        xs.append(xc)
        Y.append(cur)
        prev = cur
    if not xs:
        xs, Y = [staff["x0"]], [np.array(staff["lines"])]
    return np.array(xs, float), np.array(Y, float)


class StaffGeom:
    """Interpolated staff lines; step 0 = bottom line, step 8 = top line."""

    def __init__(self, xs, Y):
        self.xs, self.Y = xs, Y

    def lines_at(self, x):
        return np.array([np.interp(x, self.xs, self.Y[:, k]) for k in range(5)])

    def step_of(self, x, y):
        L = self.lines_at(x)
        half = (L[4] - L[0]) / 8.0
        return (L[4] - y) / half

    def y_of(self, x, step):
        L = self.lines_at(x)
        half = (L[4] - L[0]) / 8.0
        return L[4] - step * half

    def slant(self):
        """Top-line difference between the right and left ends, in pixels."""
        return float(self.Y[-1, 0] - self.Y[0, 0])


def group_systems(staves, per_system: int | None, b: np.ndarray, sp: float):
    """Group staves into systems. Auto: staves joined by a vertical connector at the left."""
    if per_system:
        return [list(range(i, min(i + per_system, len(staves)))) for i in range(0, len(staves), per_system)]
    systems, cur = [], [0]
    for i in range(1, len(staves)):
        a, c = staves[i - 1], staves[i]
        x = max(a["x0"], c["x0"]) + 2
        seg = b[int(a["bottom"]):int(c["top"]), max(0, x - 6):x + 6]
        joined = seg.size and (seg.max(1).mean() > 0.9)
        if joined:
            cur.append(i)
        else:
            systems.append(cur)
            cur = [i]
    systems.append(cur)
    return systems


def find_barlines(b: np.ndarray, geoms, staff_ids, sp: float, x0: int, x1: int):
    """Columns dark through every staff of the system, thin, not a stem (no head at either end)."""
    tops = [geoms[i] for i in staff_ids]
    cand = []
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, int(sp * 3.6)))
    vm = cv2.morphologyEx(b, cv2.MORPH_OPEN, vk)
    for x in range(x0, x1 + 1):
        ok = True
        for g in tops:
            L = g.lines_at(x)
            ya, yb = int(L[0]) + 1, int(L[4])
            col = vm[ya:yb, max(0, x - 1):x + 2].max(1)
            if col.mean() < 0.85:
                ok = False
                break
        if ok and len(tops) > 1:
            # grand-staff bar lines run through the gap between the staves as well
            for ga, gb in zip(tops[:-1], tops[1:]):
                ya, yb = int(ga.lines_at(x)[4]), int(gb.lines_at(x)[0])
                col = b[ya:yb, max(0, x - 1):x + 2].max(1)
                if col.mean() < 0.75:
                    ok = False
        if ok:
            cand.append(x)
    # group adjacent columns
    groups = []
    for x in cand:
        if groups and x - groups[-1][-1] <= 1:
            groups[-1].append(x)
        else:
            groups.append([x])
    lines = []
    for g in groups:
        w = len(g)
        if w > sp * 2.0:  # too wide to be a bar line (beam crossing, text)
            continue
        lines.append(dict(x=float(np.mean(g)), w=w, g0=g[0], g1=g[-1]))
    # stems that span both staves are rare; reject columns with a notehead blob touching the ends
    out = []
    for ln in lines:
        x = int(ln["x"])
        bad = False
        for g in tops:
            L = g.lines_at(x)
            for y in (L[0], L[4]):
                ya_, yb_ = int(y - sp * 0.6), int(y + sp * 0.6)
                left = b[ya_:yb_, ln["g0"] - 2 - int(sp * 1.3):ln["g0"] - 2]
                right = b[ya_:yb_, ln["g1"] + 3:ln["g1"] + 3 + int(sp * 1.3)]
                for blob in (left, right):
                    if blob.size and blob.mean() > 0.5:
                        bad = True
        if not bad or len(tops) > 1:  # with the inter-staff gap test a stem cannot pass
            out.append(ln)
    # merge double / repeat bar lines (within 1.6 spacings)
    merged = []
    for ln in out:
        if merged and ln["x"] - merged[-1]["xs"][-1] < sp * 1.6:
            merged[-1]["xs"].append(ln["x"])
            merged[-1]["ws"].append(ln["w"])
        else:
            merged.append(dict(xs=[ln["x"]], ws=[ln["w"]]))
    res = []
    for m in merged:
        kind = "single" if len(m["xs"]) == 1 and m["ws"][0] <= sp * 0.5 else ("double" if len(m["xs"]) > 1 and max(m["ws"]) <= min(m["ws"]) * 1.8 else "heavy")
        res.append(dict(x=float(np.mean(m["xs"])), x_left=min(m["xs"]), x_right=max(m["xs"]), kind=kind))
    # repeat dots: two dots in the middle spaces next to a heavy bar line
    for r in res:
        r["repeat"] = []
        if r["kind"] == "single":
            continue          # repeat signs always come with a double or heavy bar line
        for side, xx in (("left", r["x_left"] - sp * 0.9), ("right", r["x_right"] + sp * 0.9)):
            g = tops[0]
            y2, y3 = g.y_of(xx, 3), g.y_of(xx, 5)
            pat = [b[int(y - sp * .3):int(y + sp * .3), int(xx - sp * .4):int(xx + sp * .4)] for y in (y2, y3)]
            if all(p.size and p.mean() > 0.35 for p in pat):
                r["repeat"].append(side)
    return res
