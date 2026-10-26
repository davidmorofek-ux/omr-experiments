"""prepare: image -> layout.json + annotated system images + heads table.

Everything measurable is measured here so the reader (Claude or a person) only decides
what code cannot: durations, voices, ties, grace notes, and which detections to ignore.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from . import detect, geometry as G

NAMES = "CDEFGAB"
CLEF_BASE = {"G2": 4 * 7 + 2, "F4": 2 * 7 + 4, "C1": 4 * 7 + 0, "C2": 3 * 7 + 5, "C3": 3 * 7 + 3, "C4": 3 * 7 + 1, "G2_8vb": 3 * 7 + 2}
# diatonic index (octave*7+letter) of the BOTTOM staff line for each clef


def pitch_name(clef: str, step: int) -> str:
    d = CLEF_BASE[clef] + step
    return f"{NAMES[d % 7]}{d // 7}"


def prepare(image: str, out: str, staves_per_system: int | None = 2, clefs=("G2", "F4"), zoom: float = 2.0):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    gray0 = G.load_gray(image)
    gray, angle = G.deskew(gray0)
    cv2.imwrite(str(out / "page_deskewed.png"), gray)
    b = G.binarize(gray)
    sp = G.staff_spacing(b)
    staves = G.find_staves(b, sp)
    if not staves:
        raise RuntimeError("no staves found")
    geoms = []
    warnings = []
    for i, s in enumerate(staves):
        xs, Y = G.local_lines(b, s, sp)
        g = G.StaffGeom(xs, Y)
        geoms.append(g)
        s["slant_px"] = round(g.slant(), 1)
        if abs(g.slant()) > sp / 4:
            warnings.append(f"staff {i}: top line differs by {g.slant():.1f} px between ends (local lines used)")
    systems_idx = G.group_systems(staves, staves_per_system, b, sp)
    lm = G.line_mask(b, int(sp * 2.5))
    bnl = detect.remove_staff_lines(b, lm, sp)
    vm = detect.stem_mask(b, sp)

    heads_all = detect.detect_heads(b, sp)
    systems = []
    bar_no = 0
    all_heads = []
    for si, idx in enumerate(systems_idx):
        x0 = min(staves[i]["x0"] for i in idx)
        x1 = max(staves[i]["x1"] for i in idx)
        bls = G.find_barlines(b, geoms, idx, sp, x0, x1)
        # drop a bar line at the very start (system bracket)
        bls = [bl for bl in bls if bl["x"] > x0 + sp * 1.5]
        edges = [x0] + [bl["x"] for bl in bls]
        if not bls or bls[-1]["x"] < x1 - sp * 1.5:
            edges.append(x1)
        bars = []
        for k in range(len(edges) - 1):
            bar_no += 1
            bars.append(dict(n=bar_no, x0=float(edges[k]), x1=float(edges[k + 1]),
                             barline=(bls[k] if k < len(bls) else None)))
        ytop = staves[idx[0]]["top"] - sp * 7
        ybot = staves[idx[-1]]["bottom"] + sp * 7
        sys_heads = []
        for h in heads_all:
            if not (ytop < h["y"] < ybot and x0 - sp < h["x"] < x1 + sp):
                continue
            best = None
            for j, i in enumerate(idx):
                st = geoms[i].step_of(h["x"], h["y"])
                if -12 <= st <= 20:
                    d = abs(st - 4)
                    if best is None or d < best[0]:
                        best = (d, j, st)
            if best is None:
                continue
            _, j, st = best
            bar = next((bb for bb in bars if bb["x0"] <= h["x"] < bb["x1"]), None)
            if bar is None:
                continue
            h = dict(h)
            h.update(system=si + 1, staff=j, bar=bar["n"], step_f=round(float(st), 2), step=int(round(st)),
                     step_conf=round(1 - 2 * abs(st - round(st)), 2))
            h["stem"] = detect.stem_direction(vm, h, sp)
            if st < -1 or st > 9:
                st2 = _ledger_step(b, geoms[idx[j]], h, sp, st)
                if st2 is not None:
                    h["step_from_ledgers"] = st2
                    h["step"] = st2
                    h["step_conf"] = 1.0
            h["ledger_ok"] = _ledger_ok(b, geoms[idx[j]], h, sp)
            h["beam_like"] = _beam_like(bnl, h, sp)
            sys_heads.append(h)
        # chord members inherit the stem of a neighbour at the same x
        for h in sys_heads:
            if h["stem"] == "none":
                for o in sys_heads:
                    if o is not h and o["staff"] == h["staff"] and o["stem"] != "none" \
                            and abs(o["x"] - h["x"]) < sp * 0.7 and abs(o["y"] - h["y"]) < sp * 4.5:
                        h["stem"] = o["stem"] if o["stem"] != "both" else "up"
                        h["stem_from"] = "chord"
                        break
        # header (clef, key and time signature): nothing before the first stemmed head minus room
        # for its accidental; the clef itself occupies the first ~3.5 spacings
        stemmed = [h["x"] for h in sys_heads if h["stem"] != "none" and h["x"] > x0 + sp * 3.5]
        header_end = (min(stemmed) - sp * 1.2) if stemmed else x0
        dropped = [h for h in sys_heads if h["x"] < header_end and h["bar"] == bars[0]["n"]]
        sys_heads = [h for h in sys_heads if h not in dropped]
        # ids: bar + staff letter + index (x order, then top to bottom)
        for bar in bars:
            for j in range(len(idx)):
                hs = sorted([h for h in sys_heads if h["bar"] == bar["n"] and h["staff"] == j],
                            key=lambda h: (round(h["x"] / (sp * 0.6)), -h["step"]))
                for k, h in enumerate(hs, 1):
                    h["id"] = f"{bar['n']}{'abcd'[j]}{k}"
        # first bar: clef / key / time region -> mark heads without stems there as suspects
        for h in sys_heads:
            h["suspect"] = []
            if h["kind"] == "filled" and h["stem"] == "none":
                h["suspect"].append("no stem")
            if h["step_conf"] < 0.3:
                h["suspect"].append("between line and space")
            if not h["ledger_ok"]:
                h["suspect"].append("missing ledger line (beam, text or wrong step?)")
            if h["beam_like"]:
                h["suspect"].append("beam-like shape (beam fragment?)")
            if h["small"]:
                h["suspect"].append("small (grace or cue?)")
        all_heads += sys_heads
        # key signature per staff: between clef (about 3.2 sp after start) and first head
        keys = []
        for j, i in enumerate(idx):
            first = min([h["x"] for h in sys_heads if h["staff"] == j] + [x1])
            ce = detect.clef_end(bnl, geoms[i], x0, sp)
            t, c, gl = detect.key_signature(bnl, geoms[i], ce, min(header_end, x0 + sp * 14), sp)
            keys.append(dict(staff=j, type=t, count=c, glyph_x=[round(g_["x"], 1) for g_ in gl]))
        systems.append(dict(n=si + 1, header_end=float(header_end), staves=[dict(index=i, lines=[float(v) for v in staves[i]["lines"]],
                                                   slant_px=staves[i]["slant_px"]) for i in idx],
                            x0=float(x0), x1=float(x1), bars=bars, key_signature=keys))
        k0 = keys[0]
        if any((k["type"], k["count"]) != (k0["type"], k0["count"]) for k in keys):
            warnings.append(f"system {si + 1}: key signature differs between staves {keys}; check the crop")

    heads_by_id = {h["id"]: h for h in all_heads}
    accs = detect.find_accidentals(bnl, all_heads, sp, geoms)
    for a in accs:
        heads_by_id[a["head"]]["acc"] = a["type"]
        heads_by_id[a["head"]]["acc_conf"] = a["conf"]
        if a["type"] == "?" or a["conf"] < 0.67:
            heads_by_id[a["head"]]["suspect"].append(f"accidental unclear ({a['type']}, {a['conf']})")
    with_acc = {a["head"] for a in accs}
    for h in all_heads:
        if h["id"] in with_acc:
            continue
        xl = h["x"] - h["w"] / 2
        win = bnl[int(h["y"] - sp * 0.8):int(h["y"] + sp * 0.8), int(xl - sp * 1.5):int(xl - sp * 0.15)]
        if win.size:
            # vertical strokes of a sign: columns with ink in most rows of the window
            colcov = win.mean(0)
            if (colcov > 0.7).sum() >= 1 and win.mean() > 0.16:
                h["possible_sign"] = round(float(win.mean()), 2)
    _acc_sheet(out, gray, all_heads, accs, sp)
    layout = dict(image=str(image), deskewed="page_deskewed.png", angle=angle, spacing=round(sp, 3),
                  default_clefs=list(clefs), systems=systems, warnings=warnings,
                  heads=[{k: v for k, v in h.items()} for h in all_heads], accidentals=accs)
    (out / "layout.json").write_text(json.dumps(layout, indent=1, default=float))
    _write_table(out, layout, clefs)
    _annotate(out, gray, layout, geoms, systems_idx, zoom, clefs)
    return layout


def _beam_like(b, h, sp):
    """A beam fragment is wide over its whole height; a notehead is an ellipse about 1.2 spacings wide."""
    x0 = int(round(h["x"]))
    widths = []
    for k in range(-3, 4):
        yy = int(round(h["y"] + k * sp * 0.12))
        if not 0 <= yy < b.shape[0]:
            continue
        row = b[yy]
        best = 0
        for x in range(x0 - 2, x0 + 3):
            if 0 <= x < b.shape[1] and row[x]:
                l = r = x
                while l > 0 and row[l - 1] and x - l < sp * 4:
                    l -= 1
                while r < b.shape[1] - 1 and row[r + 1] and r - x < sp * 4:
                    r += 1
                best = max(best, r - l + 1)
        widths.append(best)
    wide = sum(w_ >= 1.55 * sp for w_ in widths)
    return bool(wide >= 4)


def _ledger_step(b, geom, h, sp, st):
    """Pitch of a head outside the staff. Ledger lines decide the parity: a thin line through the
    head centre means the head sits ON a ledger (even step), otherwise it hangs between (odd step);
    the measured position then only has to be right to within one step."""
    hw = h["w"] / 2
    on_line = False
    for yy in range(int(round(h["y"] - sp * 0.22)), int(round(h["y"] + sp * 0.22)) + 1):
        if not 0 <= yy < b.shape[0]:
            continue
        best = 0
        for x in range(int(h["x"] - hw), int(h["x"] + hw) + 1):
            if 0 <= x < b.shape[1] and b[yy, x]:
                l = r = x
                while l > 0 and b[yy, l - 1] and x - l < sp * 4:
                    l -= 1
                while r < b.shape[1] - 1 and b[yy, r + 1] and r - x < sp * 4:
                    r += 1
                best = max(best, r - l + 1)
        if h["w"] + sp * 0.25 <= best <= h["w"] + sp * 1.8:
            on_line = True
            break
    f = h["step_f"] if "step_f" in h else st
    if abs(f - round(f)) < 0.15:
        # a clear measurement wins: a head centred on a ledger hides that ledger completely
        return int(round(f))
    lo, hi = int(np.floor(f)), int(np.ceil(f))
    cands = [c for c in (lo - 1, lo, hi, hi + 1) if (c % 2 == 0) == on_line]
    return min(cands, key=lambda c: abs(c - f))


def _ledger_ok(b, geom, h, sp):
    """Every ledger line needed for the head's step must show ink on both sides of the head."""
    st = h["step"]
    need = list(range(-2, st - 1, -2)) if st <= -2 else (list(range(10, st + 1, 2)) if st >= 10 else [])
    hw = h["w"] / 2
    for s_ in need:
        y = geom.y_of(h["x"], s_)
        ok = False
        for dy in (-2, -1, 0, 1, 2):
            yy = int(round(y)) + dy
            if not 0 <= yy < b.shape[0]:
                continue
            row = b[max(0, yy - 1):yy + 2].max(0)
            left = row[int(h["x"] - hw - sp * 0.35):int(h["x"] - hw)]
            right = row[int(h["x"] + hw):int(h["x"] + hw + sp * 0.35)]
            if left.size and right.size and (left.mean() > 0.6 or right.mean() > 0.6) and \
                    (left.mean() + right.mean()) > 0.9:
                ok = True
                break
        if not ok:
            return False
    return True


def _acc_sheet(out, gray, heads, accs, sp):
    """One tile per detected sign and per head with unexplained ink on its left, for quick review."""
    H = {h["id"]: h for h in heads}
    items = [(a["head"], a["type"]) for a in accs] + [(h["id"], "?ink") for h in heads if h.get("possible_sign")]
    tiles = []
    for hid, t in items:
        h = H[hid]
        x, y = int(h["x"]), int(h["y"])
        c = gray[max(0, y - int(2.6 * sp)):y + int(2.6 * sp), max(0, x - int(3.0 * sp)):x + int(1.0 * sp)]
        if c.size == 0:
            continue
        c = cv2.resize(c, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        c = cv2.cvtColor(c, cv2.COLOR_GRAY2BGR)
        cv2.putText(c, f"{hid} {t}", (2, 13), 0, 0.42, (0, 0, 220) if t == "?ink" else (200, 30, 30), 1)
        tiles.append(c)
    if not tiles:
        return
    h0 = max(t.shape[0] for t in tiles)
    w0 = max(t.shape[1] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, h0 - t.shape[0] + 4, 0, w0 - t.shape[1] + 4, cv2.BORDER_CONSTANT,
                                value=(255, 255, 255)) for t in tiles]
    per = 10
    rows = []
    for k in range(0, len(tiles), per):
        r = tiles[k:k + per]
        r += [np.full_like(tiles[0], 255)] * (per - len(r))
        rows.append(np.hstack(r))
    cv2.imwrite(str(out / "accidentals.png"), np.vstack(rows))


def _write_table(out: Path, layout, clefs):
    lines = ["# heads table: id  x  staff  step  pitch(default clef)  stem  acc  flags"]
    for s in layout["systems"]:
        lines.append(f"## system {s['n']}  bars {s['bars'][0]['n']}-{s['bars'][-1]['n']}  key {s['key_signature']}")
        for bar in s["bars"]:
            bl = bar["barline"]
            lines.append(f"### bar {bar['n']}  x {bar['x0']:.0f}-{bar['x1']:.0f}  end: "
                         f"{(bl['kind'] + ' repeat ' + ','.join(bl['repeat'])) if bl else 'system end'}")
            hs = [h for h in layout["heads"] if h["bar"] == bar["n"]]
            for h in sorted(hs, key=lambda h: (h["staff"], h["x"], -h["step"])):
                clef = clefs[h["staff"]] if h["staff"] < len(clefs) else clefs[-1]
                lines.append(f"{h['id']:>6} {h['x']:7.1f}  {'abcd'[h['staff']]}  {h['step']:3d}  "
                             f"{pitch_name(clef, h['step']):>4}  {h['stem']:5} {h.get('acc', ''):2} "
                             f"{'; '.join(h['suspect'] + (['ink left of head: sign?'] if h.get('possible_sign') else []))}")
    (out / "heads.txt").write_text("\n".join(lines) + "\n")


def _annotate(out: Path, gray, layout, geoms, systems_idx, zoom, clefs):
    sp = layout["spacing"]
    col = [(200, 40, 40), (30, 120, 30), (40, 40, 200), (150, 60, 150)]
    for s, idx in zip(layout["systems"], systems_idx):
        y0 = int(min(geoms[i].Y.min() for i in idx) - sp * 6)
        y1 = int(max(geoms[i].Y.max() for i in idx) + sp * 6)
        x0, x1 = int(s["x0"] - sp * 2), int(s["x1"] + sp * 2)
        y0, x0 = max(0, y0), max(0, x0)
        crop = cv2.cvtColor(gray[y0:y1, x0:x1], cv2.COLOR_GRAY2BGR)
        crop = cv2.resize(crop, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC)
        crop = (crop * 0.75 + 255 * 0.25).astype(np.uint8)  # lighten so labels stand out
        for bar in s["bars"]:
            xx = int((bar["x1"] - x0) * zoom)
            cv2.line(crop, (xx, 0), (xx, 12), (0, 0, 0), 2)
            cv2.putText(crop, str(bar["n"]), (int((bar["x0"] - x0) * zoom) + 4, 14), 0, 0.5, (0, 0, 0), 1)
        hs = [h for h in layout["heads"] if h["system"] == s["n"]]
        for k, h in enumerate(sorted(hs, key=lambda h: h["x"])):
            cx, cy = int((h["x"] - x0) * zoom), int((h["y"] - y0) * zoom)
            c = col[h["staff"] % 4] if not h["suspect"] else (0, 140, 255)
            cv2.circle(crop, (cx, cy), int(sp * zoom * 0.62), c, 1)
            label = h["id"].lstrip("0123456789") + ("" if not h.get("acc") else h["acc"])
            dy = -int(sp * zoom * 0.9) if h["staff"] == 0 else int(sp * zoom * 1.4)
            dy += (k % 2) * (int(sp * zoom * 0.7) if dy > 0 else -int(sp * zoom * 0.7))
            cv2.putText(crop, label, (cx - 8, cy + dy), 0, 0.38, c, 1)
        cv2.imwrite(str(out / f"system{s['n']}.png"), crop)
