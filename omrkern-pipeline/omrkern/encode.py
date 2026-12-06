"""encode: layout.json + reading -> **kern, with every measurable check enforced.

- pitch letter and octave come from the reading (written from measured staff positions); the
  encoder spells the accidental: key signature, then printed signs carried to the end of the bar per
  staff and letter+octave, ties across the bar line keep the accidental
- sub-spines of a split staff are ordered by stem direction when heads are known, else by voice order
- every voice must fill the bar
- beams: explicit L/J from the reading win; otherwise engraver-style groups by beat
"""
from __future__ import annotations

import json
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
    dc = layout.get("default_clefs") or ["G2"]
    clef = dc[j] if j < len(dc) else dc[-1]
    for (b_, x_, c) in sorted(reading.clefs.get(staff_letter, []), key=lambda t: (t[0], t[1] or 0)):
        if b_ < bar or (b_ == bar and (x_ is None or x is None or x >= x_)):
            clef = c
    return clef


def encode(layout_path: str, reading_text: str, convention: str = "polish", beams: bool = True):
    layout = json.loads(Path(layout_path).read_text())
    heads = {h["id"]: h for h in layout.get("heads", [])}
    R = parse_reading(reading_text)
    F = Flags()
    for e in R.errors:
        F.add("ERROR", None, f"reading: {e}")
    sp = layout["spacing"]
    nstaves = max(len(s["staves"]) for s in layout["systems"])
    letters = LET[:nstaves]
    spine_order = list(reversed(letters))
    bars_layout = {b["n"]: (s, b) for s in layout["systems"] for b in s["bars"]}
    all_bars = sorted(bars_layout)
    if set(R.bars) - set(all_bars):
        F.add("ERROR", None, f"reading has bars not in the layout: {sorted(set(R.bars) - set(all_bars))}")
    missing_bars = [b for b in all_bars if b not in R.bars]
    if missing_bars:
        F.add("ERROR", None, f"bars with no reading: {missing_bars}")

    def key_at(bar):
        kc, kt = R.key_count, R.key_type
        for b0, c0, t0 in sorted(R.key_changes):
            if bar >= b0:
                kc, kt = c0, t0
        return kc, kt

    def meter_at(bar):
        m = R.meter
        for b0, m0 in sorted(R.meter_changes):
            if bar >= b0:
                m = m0
        return m

    used = defaultdict(list)
    carry = {}
    encoded = {}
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
        timeline = []
        for st_letter, voices in staffs.items():
            for vi, evs in enumerate(voices):
                t = Fraction(0)
                for ei, ev in enumerate(evs):
                    timeline.append((t, ev.grace, st_letter, vi, ei, ev))
                    t += ev.dur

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
                if manual:
                    letter, macc, octv = manual
                    head_staff = LET[h["staff"]] if h else st_letter
                    if h:
                        printed = h.get("acc") if h.get("acc") != "?" else None
                        x = h["x"]
                    else:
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
                        printed = None
                    x = h["x"]
                if acc_over is not None:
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
                kp = kern_pitch(letter, octv, acc, explicit_n)
                out.append(dict(kp=kp, d=NAMES.index(letter) + 7 * octv, head=hid, x=x, acc=acc, tie=_t))
                if _t in ("[", "_"):
                    new_carry[(head_staff, letter, octv)] = acc
            out.sort(key=lambda n: n["d"])
            notes_out[(st_letter, vi, ei)] = out
        carry = new_carry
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
                vlist = [vlist[i] for i in order]
            enc_bar[st_letter] = vlist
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

    where = {}
    layout["_dyn"], layout["_ped"], layout["_txt"] = {}, {}, {}
    layout["_manual"] = not heads
    layout["_img"], layout["_heads"] = None, heads
    if convention != "polish":
        for bar, eb in encoded.items():
            for st, vl in eb.items():
                for v in vl:
                    for it in v["items"]:
                        if it["ev"].dyn:
                            layout["_dyn"].setdefault((bar, it["onset"], st), []).extend(it["ev"].dyn)
                        if it["ev"].text:
                            layout["_txt"].setdefault((bar, it["onset"], st), []).extend(it["ev"].text)
    kern = _emit(layout, R, encoded, spine_order, letters, convention, beams, bars_layout)
    return kern, F


def _beam_groups(meter):
    if not meter:
        return Fraction(1)
    n, d = meter
    if d == 8 and n % 3 == 0 and n > 3:
        return Fraction(3, 2)
    return Fraction(4, d) if d >= 4 else Fraction(1)


POLISH_DROP = "'`^z"


def _nbeams(ev):
    m = re.match(r"(\d+)", ev.dur_text)
    n = int(m.group(1)) if m else 4
    if n % 3 == 0:
        n = n * 2 // 3
    k = 0
    while n > 4:
        n //= 2
        k += 1
    return k


def _is_tup(x):
    q = Fraction(x).denominator
    while q % 2 == 0:
        q //= 2
    return q != 1


def _beam_runs_by_beat(items, group, meter=None):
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
            elif fsum >= group and fsum % group == 0:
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


def _explicit_runs(items):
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


def _auto_beams(items, group, meter=None, runs=None):
    marks = {}
    if runs is None:
        runs = _beam_runs_by_beat(items, group, meter)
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
                marks[id(it)] = (side + m0) if side == "K" else (m0 + side)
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
        if ev.grace:
            tok = f"{ev.dur_text}qq{n['kp']}" if ev.grace_mark == "qq" else f"{ev.dur_text}{n['kp']}q"
        else:
            tok = f"{ev.dur_text}{n['kp']}"
        tok += artic + ")" * ev.slur_close + "(" * ev.slur_open + n.get("tie", ev.tie)
        parts.append(tok)
    if not parts:
        return f"{ev.dur_text}r"
    if beam_mark:
        parts[-1] += beam_mark
    return " ".join(parts)


def _emit(layout, R, encoded, spine_order, letters, convention, beams, bars_layout):
    lines = []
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
        c = _clef_at(R, layout, s, 0, None)
        clefs0[s] = c
    lines.append(row({s: [CLEF_KERN.get(clefs0[s], "*clef" + clefs0[s])] for s in spine_order}))
    lines.append(row({s: [key_token(R.key_count, R.key_type)] for s in spine_order}))
    if R.meter and not R.meter_hidden:
        lines.append(row({s: [f"*M{R.meter[0]}/{R.meter[1]}"] for s in spine_order}))
    bars = sorted(encoded)
    explicit_any = any("L" in e.beam for st in R.bars.values() for vs in st.values() for evs in vs for e in evs)
    for bi, bar in enumerate(bars):
        eb = encoded[bar]
        changes = {}
        for s in spine_order:
            c = _clef_at(R, layout, s, bar, -1)
            if c != clefs0[s]:
                changes[s] = c
                clefs0[s] = c
        need = {s: max(1, len(eb.get(s, []))) for s in spine_order}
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
        onsets = set()
        graces = defaultdict(list)
        for s in spine_order:
            for v in eb.get(s, []):
                for it in v["items"]:
                    if it["ev"].grace:
                        graces[it["onset"]].append((s, v, it))
                    else:
                        onsets.add(it["onset"])
        marks = {}
        if beams:
            for s in spine_order:
                for v in eb.get(s, []):
                    if explicit_any or any("L" in it["ev"].beam for it in v["items"] if not it["ev"].grace):
                        marks.update(_auto_beams(v["items"], 1, runs=_explicit_runs(v["items"])))
                    else:
                        _m = R.meter
                        for b0, m0 in sorted(R.meter_changes):
                            if bar >= b0:
                                _m = m0
                        marks.update(_auto_beams(v["items"], _beam_groups(_m), _m))
        inl = {}
        for s_ in spine_order:
            for v in eb.get(s_, []):
                for it in v["items"]:
                    if getattr(it["ev"], "clef", ""):
                        inl.setdefault(s_, []).append((it["onset"], it["ev"].clef))
        for s_ in inl:
            inl[s_].sort(key=lambda z: z[0])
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
            if graces.get(t):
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
        nxt = encoded.get(bars[bi + 1]) if bi + 1 < len(bars) else None
        target = {s: (max(1, len(nxt.get(s, []))) if nxt is not None else 1) for s in spine_order}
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
    """polish-scores storage convention: no **kern header and no *- terminator, only **kern spines,
    no layout comments, no staccato/accent/sforzando."""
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
