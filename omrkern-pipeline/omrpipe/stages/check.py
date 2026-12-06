"""check: parse a reading file, report parse errors, bar numbers, voice sums, triplet hints, hard spots
and doubts.

    check JOB SYSTEM FILE            (prints a report; returns a dict when imported)

Hard spots (what the dial spends verification on): heads beyond the first ledger line, grace notes,
printed accidentals, chords of 3 or more heads, tuplets, inline clef changes, note-rest-note figures
inside a beat, bars tagged conf=L, and every doubt line.
"""
from __future__ import annotations

import re
import sys
from fractions import Fraction as F

from omrpipe.lib import J, LET, facts, load
from omrkern.prepare import step_of_pitch
from omrkern.reading import parse_reading


def analyse(job, S, path):
    d, L, _ = load(job); s = L["systems"][S - 1]; segs = s["bars"]; txt = open(path).read()
    want_bars = sorted({b["n"] + k for b in segs for k in range(b.get("rest_bars", 1))})
    partial = {b["n"] for b in segs if b.get("cont_from_prev") or b.get("continues")}
    R = parse_reading(txt)
    rep = dict(system=S, errors=list(R.errors), bars=sorted(R.bars), missing=[], extra=[], sums=[], hints=[], hard={}, doubts=R.doubts,
               conf={int(m.group(1)): m.group(2) for m in re.finditer(r"//\s*b(\d+)\s+conf=([HML])", txt)}, evidence=R.evidence)
    got = sorted(R.bars)
    rep["missing"] = [b for b in want_bars if b not in got]; rep["extra"] = [b for b in got if b not in want_bars]
    fa = facts(job) or {}
    m = R.meter or tuple(map(int, fa.get("meter", "4/4").split("/")))

    def meter_at(bar):
        mm = m
        for b0, m0 in sorted(R.meter_changes):
            if bar >= b0:
                mm = m0
        return F(4 * mm[0], mm[1])
    clefs = {LET[i]: c for i, c in enumerate(s.get("clefs", []))}
    for b in got:
        for st, voices in R.bars[b].items():
            cl = clefs.get(st, "G2")
            for vi, evs in enumerate(voices, 1):
                t = sum((e.dur for e in evs if not e.grace), F(0)); w = meter_at(b)
                if t != w and b not in partial:
                    rep["sums"].append(dict(bar=b, staff=st, voice=vi, quarters=float(t), wants=float(w)))
                elif b in partial and t > w:
                    rep["sums"].append(dict(bar=b, staff=st, voice=vi, quarters=float(t), wants=float(w), note="more than a full bar"))
                # hard spots
                hs = rep["hard"].setdefault(b, [])
                tt = F(0); beat = {}
                for n_, e in enumerate(evs, 1):
                    if e.clef:
                        cl = e.clef; hs.append(f"{st}{vi}:{n_} clef change")
                    if e.grace:
                        hs.append(f"{st}{vi}:{n_} grace")
                    if not e.rest:
                        ps = [mm for _, mm, _ in e.heads if mm]
                        if any(mm[1] for mm in ps):
                            hs.append(f"{st}{vi}:{n_} accidental")
                        if len(ps) >= 3:
                            hs.append(f"{st}{vi}:{n_} chord of {len(ps)}")
                        for mm in ps:
                            try:
                                stp = step_of_pitch(cl, mm[0], mm[2])
                            except Exception:
                                stp = 4
                            if stp <= -2 or stp >= 10:
                                hs.append(f"{st}{vi}:{n_} ledger {mm[0]}{mm[1]}{mm[2]}"); break
                        if e.dur and e.dur.denominator not in (1, 2, 4, 8, 16, 32, 64):
                            hs.append(f"{st}{vi}:{n_} tuplet")
                    if not e.grace:
                        beat.setdefault(tt // 1, []).append(e); tt += e.dur
                for k, es in beat.items():
                    notes = [e for e in es if not e.rest]; rests = [e for e in es if e.rest]
                    if len(es) >= 4 and rests and len(notes) == 3 and all(e.dur <= F(1, 4) for e in es):
                        rep["hints"].append(dict(bar=b, staff=st, voice=vi, beat=int(k) + 1,
                                                 msg="3 notes plus short rest(s) in one beat: unprinted triplet? (marks between beamed notes may be accidentals)"))
                        hs.append(f"{st}{vi} beat {int(k) + 1} note-rest-note")
                    if rests and notes and any(e.dur <= F(1, 4) for e in es) and len(es) == 3:
                        hs.append(f"{st}{vi} beat {int(k) + 1} note-rest-note")
    for b, c in rep["conf"].items():
        if c == "L":
            rep["hard"].setdefault(b, []).append("conf=L")
    for dd in R.doubts:
        rep["hard"].setdefault(dd["bar"], []).append(f"doubt {dd['staff']}:{dd['event']} {dd['chosen']} / {dd['alt']}")
    rep["hard"] = {b: v for b, v in rep["hard"].items() if v}
    rep["partial"] = sorted(partial)
    return rep


def report(rep):
    out = []
    for e in rep["errors"]:
        out.append("PARSE ERROR " + e)
    if rep["missing"] or rep["extra"]:
        out.append(f"BAR NUMBERS: missing {rep['missing']}, unexpected {rep['extra']}" + (" (a multi-bar rest may add bars: fine if printed)" if rep["extra"] else ""))
    for s_ in rep["sums"]:
        out.append(f"bar {s_['bar']} staff {s_['staff']} voice {s_['voice']}: {s_['quarters']:g} quarters (meter wants {s_['wants']:g}){' ' + s_['note'] if s_.get('note') else ''}")
    for h in rep["hints"]:
        out.append(f"bar {h['bar']} staff {h['staff']} voice {h['voice']} beat {h['beat']}: {h['msg']}")
    out.append(f"check done: {len(rep['bars'])} bars, {len(rep['sums'])} sum problems, {len(rep['hints'])} triplet hints, "
               f"{sum(len(v) for v in rep['hard'].values())} hard spots in {len(rep['hard'])} bars, {len(rep['doubts'])} doubts"
               + (f"; bars {rep['partial']} are split over two systems (part sums are not checked)" if rep["partial"] else ""))
    return "\n".join(out)


if __name__ == "__main__":
    print(report(analyse(sys.argv[1], int(sys.argv[2]), sys.argv[3])))
