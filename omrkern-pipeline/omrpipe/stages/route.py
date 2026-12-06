"""Bar router: decides per bar, before any reading, which reader model reads it.

Code only (no agent, no usage). For every bar it measures on the native page image:
  ink      dark-pixel fraction after the staff lines are removed (how much is printed)
  objects  connected ink components per staff space of bar width (notes, stems, signs: density)
  small    small components (accidentals, grace heads, dots, flags) per staff space of width
  ledgers  measured ledger strokes in the bar, and how many are the 2nd or further out
  faint    how light the printed ink is (mean grey of ink pixels; worn or faded print is lighter)
  blur     edge softness: share of mid-grey pixels around the ink (blurred or bled print)
A weighted score of the standardized features decides: score >= threshold -> the 'hard' model.
Weights and threshold live in levels.yaml (router: block) so they can be tuned without code changes.
"""
from __future__ import annotations

import json

import cv2
import numpy as np

from omrpipe.lib import J, load

FEATURES = ["ink", "objects", "small", "ledgers", "ledgers2", "faint", "blur"]


def _bar_boxes(L):
    sp = L["spacing"]
    for s in L["systems"]:
        ys = [y for st in s["staves"] for y in st["lines"]]
        y0, y1 = int(min(ys) - 4.5 * sp), int(max(ys) + 4.5 * sp)
        for b in s["bars"]:
            yield s["n"], b["n"], int(b["x0"]), int(b["x1"]), max(0, y0), y1


def features(job):
    d, L, _ = load(job)
    g = cv2.imread(str(d / "page.png"), 0)
    sp = float(L["spacing"])
    ink = (g < 160).astype(np.uint8)
    # remove staff lines and ledger strokes: long horizontal runs
    horiz = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(9, int(1.6 * sp)), 1)))
    music = cv2.subtract(ink, horiz)
    led = L.get("ledgers", [])
    rows = []
    for S, n, x0, x1, y0, y1 in _bar_boxes(L):
        x0 += 2; x1 -= 2
        if x1 - x0 < 4:
            continue
        reg = music[y0:y1, x0:x1]; greg = g[y0:y1, x0:x1]
        w_sp = (x1 - x0) / sp
        ncomp, lab, stats, _ = cv2.connectedComponentsWithStats(reg, 8)
        areas = stats[1:, cv2.CC_STAT_AREA] if ncomp > 1 else np.array([])
        big = areas[areas >= 0.15 * sp * sp]
        small = areas[(areas >= 3) & (areas < 0.6 * sp * sp)]
        inkpx = greg[reg > 0]
        faint = float(inkpx.mean()) / 160.0 if inkpx.size else 0.0
        dil = cv2.dilate(reg, np.ones((3, 3), np.uint8)) - reg
        ring = greg[dil > 0]
        blur = float(((ring > 90) & (ring < 200)).mean()) if ring.size else 0.0
        lb = [l for l in led if l["system"] == S and x0 - 2 <= (l["x0"] + l["x1"]) / 2 <= x1 + 2]
        rows.append(dict(system=S, bar=n, ink=float(reg.mean()), objects=len(big) / w_sp, small=len(small) / w_sp,
                         ledgers=len(lb), ledgers2=sum(1 for l in lb if l.get("n", 1) >= 2), faint=faint, blur=blur))
    return rows


def decide(job, cfg):
    """cfg: router block from the level: {easy, hard, weights{feature: w}, threshold, absorb_single}.
    Writes route.json and returns {bar: model}."""
    rows = features(job)
    w = cfg.get("weights", {})
    stats = cfg.get("norm", {})     # feature -> [mean, sd] measured on the calibration pages
    for r in rows:
        z = 0.0
        for f, wf in w.items():
            m, sd = stats.get(f, [0.0, 1.0])
            z += wf * (r[f] - m) / (sd or 1.0)
        r["score"] = round(z, 3)
        r["route"] = "hard" if z >= cfg.get("threshold", 0.0) else "easy"
    # a single easy bar between two hard bars of the same system joins them (avoids one-bar fragments)
    if cfg.get("absorb_single", True):
        by = {}
        for r in rows:
            by.setdefault(r["system"], []).append(r)
        for S, rs in by.items():
            for i in range(1, len(rs) - 1):
                if rs[i]["route"] == "easy" and rs[i - 1]["route"] == "hard" and rs[i + 1]["route"] == "hard":
                    rs[i]["route"] = "hard"; rs[i]["absorbed"] = True
    out = dict(easy=cfg["easy"], hard=cfg["hard"], threshold=cfg.get("threshold", 0.0), bars=rows)
    json.dump(out, open(J(job) / "route.json", "w"), indent=1)
    return {r["bar"]: (cfg["hard"] if r["route"] == "hard" else cfg["easy"]) for r in rows}


def groups(job, route):
    """Contiguous runs of bars with the same model inside each system: [(system, [bars], model), ...]."""
    _, L, _ = load(job)
    out = []
    for s in L["systems"]:
        cur = None
        for b in s["bars"]:
            m = route.get(b["n"])
            if cur and cur[2] == m:
                cur[1].append(b["n"])
            else:
                cur = [s["n"], [b["n"]], m]; out.append(cur)
    return [tuple(g) for g in out]


def by_system(job, cfg):
    """System-level routing (2026-11-14): a whole system goes to the easy model only if its mean blur is below
    cfg['max_blur'] AND its small-sign density is below cfg['max_small']; otherwise to the hard model.
    No system is split, so routing adds no agents. Writes route.json; returns {system: model}."""
    rows = features(job)
    by = {}
    for r in rows:
        by.setdefault(r["system"], []).append(r)
    out = {}; rep = []
    for S, rs in sorted(by.items()):
        blur = float(np.mean([r["blur"] for r in rs])); small = float(np.mean([r["small"] for r in rs]))
        easy = blur < cfg.get("max_blur", 0.42) and small < cfg.get("max_small", 4.0)
        out[S] = cfg["easy"] if easy else cfg["hard"]
        rep.append(dict(system=S, bars=[r["bar"] for r in rs], blur=round(blur, 3), small=round(small, 2), model=out[S],
                        why="clean and sparse" if easy else ", ".join(x for x, c in (("blurred print", blur >= cfg.get("max_blur", 0.42)), ("many small signs", small >= cfg.get("max_small", 4.0))) if c)))
    json.dump(dict(rule=cfg, systems=rep, bars=rows), open(J(job) / "route.json", "w"), indent=1)
    return out, rep
