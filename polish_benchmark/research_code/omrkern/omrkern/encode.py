"""encode: layout.json + reading -> **kern, with every measurable check enforced.

- pitch comes from the detected head's staff step and the clef in force (never typed)
- accidentals: key signature, then printed signs carried to the end of the bar per staff
  and letter+octave, ties across the bar line keep the accidental
- sub-spines of a split staff are ordered by stem direction (stems-up voice on the left)
- every voice must fill the bar; every confident detection must be used or ignored
- onset order must agree with horizontal position on the page
"""
from __future__ import annotations

import json
import numpy as np
import re
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from .prepare import CLEF_BASE
from .reading import Event, parse_reading

NAMES = "CDEFGAB"
SHARP_ORDER = "FCGDAEB"
FLAT_ORDER = "BEADGCF"
CLEF_KERN = {"G2": "*clefG2", "F4": "*clefF4", "C1": "*clefC1", "C2": "*clefC2", "C3": "*clefC3", "C4": "*clefC4", "G2_8vb": "*clefGv2"}


LET = "abcdefghijklmnop"


def key_map(count: int, typ: str) -> dict:
    if not count:
        return {}
    order = SHARP_ORDER if typ == "#" else FLAT_ORDER
    return {c: typ for c in order[:count]}


def key_token(count: int, typ: str) -> str:
    order = SHARP_ORDER if typ == "#" else FLAT_ORDER
    return "*k[" + "".join(c.lower() + typ for c in order[:count]) + "]"


def kern_pitch(letter: str, octave: int, acc: str, explicit_natural: bool) -> str:
    if octave >= 4:
        p = letter.lower() * (octave - 3)
    else:
        p = letter.upper() * (4 - octave)
    if acc in ("#", "##", "-", "--"):
        p += acc
    elif acc == "n" and explicit_natural:
        p += "n"
    return p


class Flags:
    def __init__(self):
        self.items = []

    def add(self, level, bar, msg):
        self.items.append(dict(level=level, bar=bar, msg=msg))

    def errors(self):
        return [f for f in self.items if f["level"] == "ERROR"]


def _clef_at(reading, layout, staff_letter, bar, x):
    j = LET.index(staff_letter)
    clef = layout["default_clefs"][j] if j < len(layout["default_clefs"]) else layout["default_clefs"][-1]
    for (b_, x_, c) in sorted(reading.clefs.get(staff_letter, []), key=lambda t: (t[0], t[1] or 0)):
        if b_ < bar or (b_ == bar and (x_ is None or x is None or x >= x_)):
            clef = c
    return clef


def encode(layout_path: str, reading_text: str, convention: str = "polish", beams: bool = True):
    layout = json.loads(Path(layout_path).read_text())
    heads = {h["id"]: h for h in layout["heads"]}
    R = parse_reading(reading_text)
    F = Flags()
    for e in R.errors:
        F.add("ERROR", None, f"reading: {e}")
    sp = layout["spacing"]
    nstaves = max(len(s["staves"]) for s in layout["systems"])
    letters = LET[:nstaves]
    spine_order = list(reversed(letters))       # kern: lowest staff first
    bars_layout = {b["n"]: (s, b) for s in layout["systems"] for b in s["bars"]}
    all_bars = sorted(bars_layout)
    if set(R.bars) - set(all_bars):
        F.add("ERROR", None, f"reading has bars not in the layout: {sorted(set(R.bars) - set(all_bars))}")
    missing_bars = [b for b in all_bars if b not in R.bars]
    if missing_bars:
        F.add("ERROR", None, f"bars with no reading: {missing_bars}")

    # key signature check against the detection
    for s in layout["systems"]:
        for k in s["key_signature"]:
            if k["type"] and (k["type"] != R.key_type or k["count"] != R.key_count):
                F.add("WARN", s["bars"][0]["n"], f"system {s['n']} staff {LET[k['staff']]}: detected key "
                      f"{k['count']}{k['type']} but the reading says {R.key_count}{R.key_type}; check the crop")
    def key_at(bar):
        kc, kt = R.key_count, R.key_type
        for b0, c0, t0 in sorted(R.key_changes):
            if bar >= b0: kc, kt = c0, t0
        return kc, kt
    def meter_at(bar):
        m = R.meter
        for b0, m0 in sorted(R.meter_changes):
            if bar >= b0: m = m0
        return m
    kmap = key_map(R.key_count, R.key_type)
    bar_len = Fraction(R.meter[0] * 4, R.meter[1]) if R.meter else None

    used = defaultdict(list)
    carry = {}          # tie carry: (staff, letter, octave) -> accidental, from the previous bar
    encoded = {}        # bar -> staff -> list of voices -> list of dict(onset, ev, notes=[(kernpitch, head)])
    for bar in all_bars:
        if bar not in R.bars:
            continue
        sysd, bard = bars_layout[bar]
        kmap = key_map(*key_at(bar))
        _m = meter_at(bar)
        bar_len = Fraction(_m[0] * 4, _m[1]) if _m else None
        staffs = R.bars[bar]
        enc_bar = {}
        new_carry = {}
        state = {letter: {} for letter in letters}
        # collect all note events of the bar in onset order to apply accidentals in print order
        timeline = []
        for st_letter, voices in staffs.items():
            for vi, evs in enumerate(voices):
                t = Fraction(0)
                for ei, ev in enumerate(evs):
                    timeline.append((t, ev.grace, st_letter, vi, ei, ev))
                    t += ev.dur
        # x of each event (first head) to order simultaneous accidentals by position
        def ev_x(ev):
            xs = [heads[h]["x"] for h, _, _ in ev.heads if h and h in heads]
            return min(xs) if xs else 0.0
        timeline.sort(key=lambda r: (r[0], 0 if r[1] else 1, ev_x(r[5])))
        notes_out = {}
        for t, _, st_letter, vi, ei, ev in timeline:
            if ev.rest:
                continue
            out = []
            for _hi, (hid, manual, acc_over) in enumerate(ev.heads):
                _t = (ev.head_ties[_hi] if getattr(ev, 'head_ties', None) and any(ev.head_ties) else ev.tie)
                h = None
                if hid is not None:
                    if hid not in heads:
                        F.add("ERROR", bar, f"{ev.raw}: unknown head id {hid}")
                        continue
                    h = heads[hid]
                    used[hid].append((bar, st_letter, vi))
                    if h["bar"] != bar:
                        F.add("WARN", bar, f"{hid} belongs to bar {h['bar']} in the layout")
                    if h.get("suspect"):
                        F.add("INFO", bar, f"{hid} used although flagged: {'; '.join(h['suspect'])}")
                if manual:
                    letter, macc, octv = manual
                    head_staff = LET[h["staff"]] if h else st_letter
                    d = NAMES.index(letter) + 7 * octv
                    if h:
                        clef = _clef_at(R, layout, head_staff, bar, h["x"])
                        dm = CLEF_BASE[clef] + h["step"]
                        F.add("WARN", bar, f"{ev.raw}: pitch of {hid} corrected from step {h['step']} "
                              f"({NAMES[dm % 7]}{dm // 7}) to {letter}{octv}; check the crop")
                        printed = h.get("acc") if h.get("acc") != "?" else None
                        x = h["x"]
                    else:
                        F.add("WARN", bar, f"{ev.raw}: pitch typed by hand ({letter}{macc}{octv}); check the crop")
                        printed = None
                        x = None
                    if macc:
                        printed = macc
                else:
                    head_staff = LET[h["staff"]]
                    clef = _clef_at(R, layout, head_staff, bar, h["x"])
                    d = CLEF_BASE[clef] + h["step"]
                    letter, octv = NAMES[d % 7], d // 7
                    printed = h.get("acc")
                    if printed == "?":
                        F.add("WARN", bar, f"{hid}: accidental sign not classified; treated as none unless overridden")
                        printed = None
                    x = h["x"]
                if acc_over is not None:
                    if acc_over != (printed or ""):
                        F.add("WARN", bar, f"{ev.raw}: accidental override {acc_over or 'none'} "
                              f"(detected {printed or 'none'})")
                    printed = acc_over or None
                key = (letter, octv)
                st_state = state[head_staff]
                if _t in ("]", "_") and (head_staff, letter, octv) in carry and not printed:
                    acc = carry[(head_staff, letter, octv)]
                elif printed:
                    acc = printed
                    st_state[key] = printed
                else:
                    acc = st_state.get(key, kmap.get(letter, ""))
                explicit_n = bool(printed == "n")
                kp = kern_pitch(letter, octv, acc, explicit_n if convention == "polish" else explicit_n)
                out.append(dict(kp=kp, d=NAMES.index(letter) + 7 * octv, head=hid, x=x, acc=acc, tie=_t))
                if _t in ("[", "_"):
                    new_carry[(head_staff, letter, octv)] = acc
            out.sort(key=lambda n: n["d"])
            notes_out[(st_letter, vi, ei)] = out
        carry = new_carry
        # build voices with onsets, order sub-spines by stem direction
        for st_letter in letters:
            voices = staffs.get(st_letter)
            if not voices:
                F.add("ERROR", bar, f"staff {st_letter}: no voice given (write e.g. '{st_letter}: 4.ryy 4.ryy' for an empty staff)")
                voices = []
            vlist = []
            for vi, evs in enumerate(voices):
                t = Fraction(0)
                items = []
                ups = downs = 0
                for ei, ev in enumerate(evs):
                    items.append(dict(onset=t, ev=ev, notes=notes_out.get((st_letter, vi, ei), [])))
                    for n in items[-1]["notes"]:
                        if n["head"]:
                            sd = heads[n["head"]]["stem"]
                            ups += sd == "up"
                            downs += sd == "down"
                    t += ev.dur
                vlist.append(dict(items=items, length=t, ups=ups, downs=downs,
                                  name=R.voice_names[bar][st_letter][vi]))
            if len(vlist) > 1:
                def rank(v):
                    tot = v["ups"] + v["downs"]
                    return 0.5 if tot == 0 else v["downs"] / tot
                order = sorted(range(len(vlist)), key=lambda i: (rank(vlist[i]), i))
                if order != list(range(len(vlist))):
                    F.add("INFO", bar, f"staff {st_letter}: voices reordered by stem direction "
                          f"{[vlist[i]['name'] for i in order]}")
                vlist = [vlist[i] for i in order]
            enc_bar[st_letter] = vlist
        # bar length checks
        lens = {(s_, v["name"]): v["length"] for s_, vl in enc_bar.items() for v in vl}
        if lens:
            L = max(lens.values())
            for k, v in lens.items():
                if v != L:
                    F.add("ERROR", bar, f"voice {k[1]} lasts {v} quarters, other voices {L}")
            if bar_len is not None and L != bar_len:
                first = bar == all_bars[0]
                bl = bard.get("barline") or {}
                rep = bool(bl.get("repeat"))
                nxt = bars_layout.get(bar - 1, (None, {}))[1].get("barline") or {}
                after_rep = "right" in (nxt.get("repeat") or [])
                level = "INFO" if (first or rep or after_rep) else "ERROR"
                F.add(level, bar, f"bar lasts {L} quarters, meter says {bar_len}"
                      + (" (pickup or bar next to a repeat)" if level == "INFO" else ""))
        encoded[bar] = enc_bar

    # usage checks
    for hid, h in heads.items():
        if hid in R.ignore:
            if hid in used:
                F.add("ERROR", h["bar"], f"{hid} is both ignored and used")
            continue
        if hid not in used and h["bar"] in R.bars:
            lvl = "INFO" if h.get("suspect") else "ERROR"
            F.add(lvl, h["bar"], f"{hid} ({h['x']:.0f}, step {h['step']}) not used and not ignored"
                  + (f" [{'; '.join(h['suspect'])}]" if h.get("suspect") else ""))
        if len(used.get(hid, [])) > 1:
            voices_ = {(s_, v) for _, s_, v in used[hid]}
            if len(voices_) > 1 and h["stem"] != "both":
                F.add("WARN", h["bar"], f"{hid} used in {len(voices_)} voices but only one stem was detected")
            elif len(voices_) == 1:
                F.add("ERROR", h["bar"], f"{hid} used twice in the same voice")

    # onset / position consistency inside each bar (all staves: simultaneous notes line up)
    for bar, eb in encoded.items():
        pts = []
        for st_letter, vl in eb.items():
            for v in vl:
                for it in v["items"]:
                    if it["ev"].grace:
                        continue
                    for n in it["notes"]:
                        if n["x"] is not None:
                            pts.append((it["onset"], n["x"], n["head"]))
        for o1, x1, h1 in pts:
            for o2, x2, h2 in pts:
                if o1 < o2 and x1 > x2 + sp * 1.2:
                    F.add("WARN", bar, f"{h1} (onset {o1}) is right of {h2} (onset {o2}): check durations or voices")
    img = None
    try:
        import cv2
        from .geometry import binarize, line_mask
        from .detect import remove_staff_lines
        g = cv2.imread(str(Path(layout_path).parent / layout["deskewed"]), cv2.IMREAD_GRAYSCALE)
        if g is not None:
            bb = binarize(g)
            img = bb.copy()
            # blank the staff-line rows so they do not look like beams (beams are thicker and survive)
            for sy in layout["systems"]:
                for st in sy["staves"]:
                    for y in st["lines"]:
                        yy = int(round(y))
                        img[max(0, yy - 1):yy + 2, :] = 0
    except Exception:
        img = None
    layout["_img"], layout["_heads"] = img, heads
    # dynamics and pedal marks: locate the event that holds the named head
    where = {}
    for bar, eb in encoded.items():
        for st, vl in eb.items():
            for v in vl:
                for it in v["items"]:
                    for n in it["notes"]:
                        if n["head"]:
                            where[n["head"]] = (bar, it["onset"], st)
    layout["_dyn"], layout["_ped"], layout["_txt"] = {}, {}, {}
    layout["_manual"] = not heads
    if convention != "polish":
        for bar, eb in encoded.items():
            for st, vl in eb.items():
                for v in vl:
                    for it in v["items"]:
                        if it["ev"].dyn:
                            layout["_dyn"].setdefault((bar, it["onset"], st), []).extend(it["ev"].dyn)
                        if it["ev"].text:
                            layout["_txt"].setdefault((bar, it["onset"], st), []).extend(it["ev"].text)
    for hid, text in R.dynamics:
        if hid not in where:
            F.add("ERROR", None, f"dyn {hid} {text}: head not used in any event")
        elif convention == "polish":
            F.add("INFO", where[hid][0], f"dynamic {text} not written (polish-scores profile)")
        else:
            layout["_dyn"].setdefault(where[hid], []).append(text)
    for hid, tok in R.pedals:
        if hid not in where:
            F.add("ERROR", None, f"pedal at {hid}: head not used in any event")
        elif convention == "polish":
            F.add("INFO", where[hid][0], f"pedal {tok} not written (polish-scores profile)")
        else:
            layout["_ped"].setdefault(where[hid], []).append(tok)
    kern = _emit(layout, R, encoded, spine_order, letters, convention, beams, bars_layout)
    return kern, F


def _beam_groups(meter):
    if not meter:
        return Fraction(1)
    n, d = meter
    if d == 8 and n % 3 == 0 and n > 3:
        return Fraction(3, 2)
    return Fraction(4, d) if d >= 4 else Fraction(1)


POLISH_DROP = "'`^z"      # polish-scores never encodes staccato, staccatissimo, accent, sforzando


def _nbeams(ev):
    """Number of beams/flags of a note value (triplet values count like their plain value)."""
    m = re.match(r"(\d+)", ev.dur_text)
    n = int(m.group(1)) if m else 4
    if n % 3 == 0:
        n = n * 2 // 3
    k = 0
    while n > 4:
        n //= 2
        k += 1
    return k


def _beam_between(b, a, c, heads, sp):
    """True if a beam joins events a and c in the print: a smooth thick band between their stems."""
    ha = [heads[n["head"]] for n in a["notes"] if n["head"] in heads]
    hc = [heads[n["head"]] for n in c["notes"] if n["head"] in heads]
    if not ha or not hc:
        return None
    dirs = {h["stem"] for h in ha + hc} - {"none"}
    sides = ["up"] if dirs <= {"up"} and dirs else (["down"] if dirs <= {"down"} and dirs else ["up", "down"])
    x1 = max(h["x"] for h in ha) + sp * 0.2
    x2 = min(h["x"] for h in hc) - sp * 0.2
    if x2 - x1 < sp * 0.6:
        return None
    H = b.shape[0]
    for side in sides:
        if side == "up":
            y0 = min(min(h["y"] for h in ha), min(h["y"] for h in hc))
            ya, yb = int(y0 - sp * 7.5), int(y0 - sp * 0.9)
        else:
            y0 = max(max(h["y"] for h in ha), max(h["y"] for h in hc))
            ya, yb = int(y0 + sp * 0.9), int(y0 + sp * 7.5)
        ya, yb = max(0, ya), min(H, yb)
        ok = 0
        prev = None
        total = 0
        for x in range(int(x1), int(x2) + 1):
            total += 1
            col = b[ya:yb, x]
            ink = int(col.sum())
            # beams: 1 to 4 thin or thick bars (total ink 0.3 to 3 spacings); a stem would be longer
            if sp * 0.3 <= ink <= sp * 3.2:
                nz = np.nonzero(col)[0]
                # the beam is the ink farthest from the heads (ledger lines and slurs sit nearer)
                c_ = float(nz.max() if side == "down" else nz.min())
                if prev is None or abs(c_ - prev) < sp * 0.6:
                    ok += 1
                prev = c_
        if total and ok / total >= 0.85:
            return True
    return False


def _is_tup(x):
    q = Fraction(x).denominator
    while q % 2 == 0:
        q //= 2
    return q != 1


def _beam_runs_by_beat(items, group, meter=None):
    """Engraver-style groups: notes shorter than a quarter within one beat; a run of tuplet notes is cut each time
    it completes a regular value (3 x 24 = one 8th); a {...} group stays one beam; in 4/4 and 2/2 two full beats of
    plain eighths in the same half bar are joined (4 eighths under one beam). Rests inside a group are spanned."""
    its = [it for it in items if not it["ev"].grace]
    runs, cur, tacc, forced = [], [], Fraction(0), False
    def close():
        nonlocal cur, tacc
        if cur:
            runs.append(cur)
        cur, tacc = [], Fraction(0)
    for it in its:
        ev, on = it["ev"], it["onset"]
        if ev.group.startswith("{"):
            close(); forced = True
        if forced:
            cur.append(it)
            fsum = sum((x["ev"].dur for x in cur), Fraction(0))
            if ev.group.endswith("}"):
                close(); forced = False
            elif fsum >= group and fsum % group == 0:   # a brace group never spans more than one beat
                close()
            continue
        beamable = ev.dur < 1 and (it["notes"] or (ev.rest and cur))
        if not beamable:
            close(); continue
        if cur and (on // group != cur[-1]["onset"] // group) and not tacc:
            close()
        if _is_tup(ev.dur) and not tacc and cur and not _is_tup(cur[-1]["ev"].dur):
            close()
        cur.append(it)
        if _is_tup(ev.dur) or tacc:
            tacc += ev.dur
            if not _is_tup(tacc):
                close(); continue
        if (on + ev.dur) % group == 0 and not tacc:
            close()
    close()
    runs = [r for r in runs if sum(1 for x in r if not x["ev"].rest) >= 1]
    if meter in ((4, 4), (2, 2)) and group == 1:
        merged = []
        for r in runs:
            def eighths(rr):
                return len(rr) == 2 and all(x["ev"].dur == Fraction(1, 2) and not x["ev"].rest for x in rr)
            if merged and eighths(merged[-1]) and eighths(r) and r[0]["onset"] == merged[-1][-1]["onset"] + Fraction(1, 2) \
                    and r[0]["onset"] // 2 == merged[-1][0]["onset"] // 2 and r[0]["onset"] % 2 == 1:
                merged[-1] = merged[-1] + r
            else:
                merged.append(r)
        runs = merged
    return runs


def _beam_runs_from_print(items, group, img, heads, sp):
    runs, cur = [], []
    last_link = None
    for it in items:
        ev = it["ev"]
        if ev.grace:
            continue
        if ev.rest:
            if cur and ev.dur < 1:
                cur.append(it)
            continue
        if not (ev.dur < 1 and it["notes"]):
            if cur:
                runs.append(cur)
            cur = []
            continue
        prev_note = next((x for x in reversed(cur) if not x["ev"].rest), None)
        joined = _beam_between(img, prev_note, it, heads, sp) if prev_note is not None else False
        if joined is None:
            # a note without a detected head: copy the decision of the neighbouring link
            nxt = next((x for x in items[items.index(it) + 1:] if not x["ev"].rest and not x["ev"].grace), None)
            ahead = _beam_between(img, it, nxt, heads, sp) if nxt is not None else None
            if ahead is None:
                ahead = last_link
            joined = ahead if ahead is not None else ((prev_note["onset"] // group) == (it["onset"] // group))
        last_link = joined
        if joined:
            cur.append(it)
        else:
            if cur:
                runs.append(cur)
            cur = [it]
    if cur:
        runs.append(cur)
    return runs


def _explicit_runs(items):
    """Beam groups exactly as written: L opens a group, J closes it (rests inside are spanned)."""
    runs, cur = [], None
    for it in items:
        if it["ev"].grace:
            continue
        b = it["ev"].beam
        if "L" in b:
            cur = [it]
            if "J" in b:
                runs.append(cur); cur = None
            continue
        if cur is not None:
            cur.append(it)
            if "J" in b:
                runs.append(cur); cur = None
    return runs


def _auto_beams(items, group, img=None, heads=None, sp=None, meter=None, runs=None):
    """Beam marks per item: one primary L/J per printed beam group (rests inside are spanned), plus partial
    beams K (forward) / k (backward) where a note has more beams than both neighbours. Groups come from the
    print when the page image is available, otherwise from the beat."""
    marks = {}
    if runs is None:
        runs = _beam_runs_from_print(items, group, img, heads, sp) if img is not None else _beam_runs_by_beat(items, group, meter)
    for run in runs:
        while run and run[-1]["ev"].rest:
            run.pop()
        notes = [it for it in run if not it["ev"].rest]
        if len(notes) < 2:
            continue
        marks[id(notes[0])] = "L"
        marks[id(notes[-1])] = "J"
        nb = [_nbeams(it["ev"]) for it in notes]
        for i, it in enumerate(notes):
            left = nb[i - 1] if i > 0 else 0
            right = nb[i + 1] if i + 1 < len(notes) else 0
            if nb[i] >= 2 and nb[i] > left and nb[i] > right:
                if i == 0:
                    side = "K"
                elif i == len(notes) - 1:
                    side = "k"
                else:
                    side = "K" if (it["onset"] % Fraction(1, 2)) == 0 else "k"
                m0 = marks.get(id(it), "")
                marks[id(it)] = (side + m0) if side == "K" else (m0 + side)   # dataset order: KL ... Jk
    # grace groups: consecutive grace notes before the same main note share a beam
    run = []
    for it in list(items) + [None]:
        if it is not None and it["ev"].grace and _nbeams(it["ev"]) >= 1:
            if run and run[-1]["onset"] != it["onset"]:
                if len(run) >= 2:
                    marks[id(run[0])], marks[id(run[-1])] = "L", "J"
                run = []
            run.append(it)
        else:
            if len(run) >= 2:
                marks[id(run[0])], marks[id(run[-1])] = "L", "J"
            run = []
    return marks


def _token(it, beam_mark, profile="polish"):
    ev: Event = it["ev"]
    if ev.rest:
        return f"{ev.dur_text}r" + ("yy" if ev.invisible and profile != "polish" else "")
    artic = ev.artic if profile != "polish" else "".join(c for c in ev.artic if c not in POLISH_DROP)
    parts = []
    for n in it["notes"]:
        # polish-scores writes 8ffq for a slashed grace and 16qqe for unslashed grace groups
        if ev.grace:
            tok = f"{ev.dur_text}qq{n['kp']}" if ev.grace_mark == "qq" else f"{ev.dur_text}{n['kp']}q"
        else:
            tok = f"{ev.dur_text}{n['kp']}"
        # dataset order: articulation/ornament, slur end, slur start, tie, beams
        tok += artic + ")" * ev.slur_close + "(" * ev.slur_open + n.get("tie", ev.tie)
        parts.append(tok)
    if not parts:
        return f"{ev.dur_text}r"
    if beam_mark:
        parts[-1] += beam_mark
    return " ".join(parts)


def _emit(layout, R, encoded, spine_order, letters, convention, beams, bars_layout):
    lines = []
    group = _beam_groups(R.meter)
    ncols = {s: 1 for s in spine_order}

    dynam = convention != "polish" and bool(layout.get("_dyn") or layout.get("_txt"))

    def row(cells_by_staff, dcells=None):
        out = []
        for s in spine_order:
            cs = cells_by_staff[s]
            out += cs
            if dynam:
                if dcells is not None:
                    out.append(dcells.get(s, "."))
                else:
                    c0 = cs[0]
                    out.append("=" if c0.startswith("=") else ("*-" if c0 == "*-" else ("*" if c0.startswith("*") else ("!" if c0.startswith("!") else "."))))
        return "\t".join(out)

    lines.append("\t".join(x for s in spine_order for x in (["**kern"] + (["**dynam"] if dynam else []))))
    clefs0 = {}
    for s in spine_order:
        j = LET.index(s)
        c = _clef_at(R, layout, s, 0, None)
        clefs0[s] = c
    lines.append(row({s: [CLEF_KERN.get(clefs0[s], "*clef" + clefs0[s])] for s in spine_order}))
    lines.append(row({s: [key_token(R.key_count, R.key_type)] for s in spine_order}))
    if R.meter and not R.meter_hidden:
        lines.append(row({s: [f"*M{R.meter[0]}/{R.meter[1]}"] for s in spine_order}))
    bars = sorted(encoded)
    for bi, bar in enumerate(bars):
        eb = encoded[bar]
        # clef changes at the start of the bar
        changes = {}
        for s in spine_order:
            c = _clef_at(R, layout, s, bar, -1)
            if c != clefs0[s]:
                changes[s] = c
                clefs0[s] = c
        need = {s: max(1, len(eb.get(s, []))) for s in spine_order}
        # splits
        while any(need[s] > ncols[s] for s in spine_order):
            cells = {}
            for s in spine_order:
                if need[s] > ncols[s]:
                    cells[s] = ["*"] * (ncols[s] - 1) + ["*^"]
                    ncols[s] += 1
                else:
                    cells[s] = ["*"] * ncols[s]
            lines.append(row(cells))
        kc_ = [c for c in R.key_changes if c[0] == bar]
        if kc_:
            lines.append(row({s: [key_token(kc_[-1][1], kc_[-1][2])] * ncols[s] for s in spine_order}))
        mc_ = [c for c in R.meter_changes if c[0] == bar]
        if mc_:
            lines.append(row({s: [f"*M{mc_[-1][1][0]}/{mc_[-1][1][1]}"] * ncols[s] for s in spine_order}))
        if changes:
            lines.append(row({s: [(CLEF_KERN.get(changes[s], "*clef" + changes[s]) if s in changes else "*")] * ncols[s]
                              for s in spine_order}))
        # time grid
        onsets = set()
        graces = defaultdict(list)
        for s in spine_order:
            for v in eb.get(s, []):
                for it in v["items"]:
                    if it["ev"].grace:
                        graces[it["onset"]].append((s, v, it))
                    else:
                        onsets.add(it["onset"])
        # beams per voice: explicit marks in the reading win, otherwise automatic grouping by beat
        marks = {}
        # beams read from the image anywhere in the reading -> every voice is explicit (a voice with no L is unbeamed: flags)
        explicit_any = getattr(R, "_explicit_any", None)
        if explicit_any is None:
            explicit_any = R._explicit_any = any("L" in e.beam for st in R.bars.values() for vs in st.values() for evs in vs for e in evs)
        if beams:
            for s in spine_order:
                for v in eb.get(s, []):
                    if explicit_any or any("L" in it["ev"].beam for it in v["items"] if not it["ev"].grace):
                        # explicit groups from the image (L ... J); partial beams K/k are derived from the values
                        marks.update(_auto_beams(v["items"], 1, runs=_explicit_runs(v["items"])))
                    else:
                        _m = R.meter
                        for b0, m0 in sorted(R.meter_changes):
                            if bar >= b0: _m = m0
                        marks.update(_auto_beams(v["items"], _beam_groups(_m), None if layout.get("_manual") else layout.get("_img"),
                                                 layout.get("_heads"), layout["spacing"], _m))
        # mid-bar clef changes: emitted before the first onset printed at or right of the change
        mid = {}
        for s_ in spine_order:
            for (b_, x_, c_) in R.clefs.get(s_, []):
                if b_ == bar and x_ is not None and x_ < 1e6:
                    mid.setdefault(s_, []).append((x_, c_))
        # inline clef tokens ("*clefG2" before an event): emitted right before that event's onset
        inl = {}
        for s_ in spine_order:
            for v in eb.get(s_, []):
                for it in v["items"]:
                    if getattr(it["ev"], "clef", ""):
                        inl.setdefault(s_, []).append((it["onset"], it["ev"].clef))
        for s_ in inl:
            inl[s_].sort(key=lambda z: z[0])
        onset_x = defaultdict(list)
        for s_ in spine_order:
            for v in eb.get(s_, []):
                for it in v["items"]:
                    for n in it["notes"]:
                        if n["x"] is not None:
                            onset_x[it["onset"]].append(n["x"])
        for t in sorted(onsets | set(graces)):
            for s_ in list(inl):
                due = [c_ for (o_, c_) in inl[s_] if o_ <= t]
                if due:
                    cells = {s: ["*"] * ncols[s] for s in spine_order}
                    cells[s_] = [CLEF_KERN.get(due[-1], "*clef" + due[-1])] * ncols[s_]
                    lines.append(row(cells))
                    clefs0[s_] = due[-1]
                    inl[s_] = [(o_, c_) for (o_, c_) in inl[s_] if o_ > t]
                    if not inl[s_]:
                        del inl[s_]
            xs_t = onset_x.get(t)
            if mid and xs_t:
                for s_ in list(mid):
                    due = [c_ for (x_, c_) in mid[s_] if min(xs_t) >= x_ - 2]
                    if due:
                        cells = {s: ["*"] * ncols[s] for s in spine_order}
                        cells[s_] = [CLEF_KERN.get(due[-1], "*clef" + due[-1])] * ncols[s_]
                        lines.append(row(cells))
                        clefs0[s_] = due[-1]
                        mid[s_] = [(x_, c_) for (x_, c_) in mid[s_] if c_ not in due]
                        if not mid[s_]:
                            del mid[s_]
            if graces.get(t):
                # one line per grace position: the k-th grace of every voice shares a line
                per_voice = defaultdict(list)
                for s, v, it in graces[t]:
                    per_voice[(s, eb[s].index(v))].append(it)
                depth = max(len(x) for x in per_voice.values())
                for gi in range(depth):
                    cells = {s: ["."] * ncols[s] for s in spine_order}
                    for (s, k), its in per_voice.items():
                        if gi < len(its):
                            cells[s][k] = _token(its[gi], marks.get(id(its[gi]), ""), convention)
                    lines.append(row(cells))
            if t not in onsets:
                continue
            peds = {st: layout.get("_ped", {}).get((bar, t, st)) for st in spine_order}
            if any(peds.values()):
                lines.append(row({st: ([peds[st][0]] * ncols[st] if peds[st] else ["*"] * ncols[st]) for st in spine_order}))
            dyn_here = {st: " ".join(layout.get("_dyn", {}).get((bar, t, st), [])) or "." for st in spine_order}
            tx = {st: layout.get("_txt", {}).get((bar, t, st)) for st in spine_order}
            if any(tx.values()):
                cells = {st: ["!"] * ncols[st] for st in spine_order}
                for st in spine_order:
                    if tx[st]:
                        cells[st][0] = "!LO:TX:b:t=" + " ".join(tx[st])
                lines.append(row(cells))
            cells = {s: ["."] * ncols[s] for s in spine_order}
            for s in spine_order:
                for k, v in enumerate(eb.get(s, [])):
                    for it in v["items"]:
                        if it["onset"] == t and not it["ev"].grace:
                            cells[s][k] = _token(it, marks.get(id(it), ""), convention)
            lines.append(row(cells, dyn_here if dynam else None))
        # merges before the bar line if the next bar needs fewer sub-spines
        nxt = encoded.get(bars[bi + 1]) if bi + 1 < len(bars) else None
        target = {s: (max(1, len(nxt.get(s, []))) if nxt is not None else 1) for s in spine_order}
        # one merge line per staff: adjacent *v tokens of two staves would join them into one spine
        for s_m in spine_order:
            if target[s_m] < ncols[s_m]:
                k = ncols[s_m] - target[s_m] + 1
                cells = {s: ["*"] * ncols[s] for s in spine_order}
                cells[s_m] = ["*"] * (ncols[s_m] - k) + ["*v"] * k
                lines.append(row(cells))
                ncols[s_m] = target[s_m]
        bl = R.barlines.get(bar)
        if bl is None:
            info = bars_layout[bar][1].get("barline") or {}
            rep = info.get("repeat") or []
            if "left" in rep and "right" in rep:
                bl = "=:|!|:"
            elif "left" in rep:
                bl = "=:|!"
            elif "right" in rep:
                bl = "=!|:"
            else:
                bl = "="
        lines.append(row({s: [bl] * ncols[s] for s in spine_order}))
    lines.append(row({s: ["*-"] * ncols[s] for s in spine_order}))
    return "\n".join(lines) + "\n"


def to_polish(kern: str) -> str:
    """polish-scores storage convention: no **kern header and no *- terminator line, only **kern spines (no **dynam),
    no layout comments, no staccato/accent/sforzando (the dataset never encodes them)."""
    lines = kern.splitlines()
    head = next((l for l in lines if l.startswith("**")), None)
    types = [t[2:] for t in head.split("\t")] if head else None
    out = []
    for l in lines:
        if l.startswith("**") or not l.strip():
            continue
        c = l.split("\t")
        if types and len(c) == len(types):
            keep = [x for x, t in zip(c, types) if t != "dynam"]
            if l.startswith("*"):
                nt, i = [], 0
                while i < len(c):
                    if c[i] == "*^":
                        nt += [types[i], types[i]]; i += 1
                    elif c[i] == "*v":
                        j = i
                        while j < len(c) and c[j] == "*v":
                            j += 1
                        nt.append(types[i]); i = j
                    else:
                        nt.append(types[i]); i += 1
                types = nt
        else:
            keep = c
        if all(x.startswith("!") for x in keep):
            continue
        if set(keep) <= {"*-"}:
            continue
        if not keep[0].startswith(("*", "=", "!")):
            keep = [x if x == "." else "".join(ch for ch in x if ch not in POLISH_DROP) for x in keep]
        if l.startswith("*") and all(x == "*" for x in keep):
            continue
        out.append("\t".join(keep))
    return "\n".join(out) + "\n"


def write_flags(F: Flags, path):
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    items = sorted(F.items, key=lambda f: (order[f["level"]], f["bar"] or 0))
    txt = "\n".join(f"{f['level']:5} bar {f['bar'] if f['bar'] is not None else '-':>3}  {f['msg']}" for f in items)
    Path(path).write_text(txt + "\n")
    return txt
