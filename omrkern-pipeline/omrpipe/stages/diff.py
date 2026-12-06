"""diff: reading A vs reading B per system and bar (key accidentals ignored) -> cmp/disS.txt, summary"""
from __future__ import annotations

import collections
import os
import re
import sys

from omrpipe.lib import J, facts, load
from omrkern.reading import parse_reading


def notes(R, b, kt, KEYSET):
    c = collections.Counter()
    for st, voices in R.bars.get(b, {}).items():
        for evs in voices:
            for e in evs:
                if e.rest:
                    c[(st, "rest", e.dur_text)] += 1; continue
                for hid, man, acc in e.heads:
                    if man:
                        a = man[1] or ""
                        a = "" if (a == kt and man[0] in KEYSET) else a
                        c[(st, f"{man[0]}{a}{man[2]}", ("q" if e.grace else "") + e.dur_text)] += 1
    return c


def block(txt, b):
    m = re.search(rf"(?ms)^\s*bar\s+{b}\b.*?(?=^\s*bar\s+\d+|\Z)", txt)
    return m.group(0).strip() if m else "(none)"


def run(job, dirs=("readA", "readB")):
    d, L, _ = load(job); fa = facts(job) or {}; k = fa.get("key", "0")
    kn = int(k[:-1]) if k[:-1].isdigit() else 0; kt = k[-1] if kn else ""
    KEYSET = set(("BEADGCF" if kt == "-" else "FCGDAEB")[:kn])
    os.makedirs(d / "cmp", exist_ok=True); summ = []; tot = dis = 0; disagree = {}
    for s in L["systems"]:
        S = s["n"]; pa, pb = d / dirs[0] / f"s{S}.txt", d / dirs[1] / f"s{S}.txt"
        if not (pa.exists() and pb.exists()):
            continue
        ta, tb = open(pa).read(), open(pb).read(); A, B = parse_reading(ta), parse_reading(tb); out = []
        bars = sorted(set(A.bars) | set(B.bars)); disagree[S] = []
        for b in bars:
            tot += 1
            if notes(A, b, kt, KEYSET) != notes(B, b, kt, KEYSET):
                dis += 1; disagree[S].append(b)
                out.append(f"bar {b}:\n  A: " + block(ta, b).replace("\n", "\n     ") + "\n  B: " + block(tb, b).replace("\n", "\n     "))
        open(d / "cmp" / f"dis{S}.txt", "w").write("\n".join(out) or "no disagreements")
        summ.append(f"S{S} {len(out)}/{len(bars)}")
    msg = f"STAGE 3a diff: readers disagree on {dis} of {tot} bars; per system " + ", ".join(summ)
    return disagree, msg


if __name__ == "__main__":
    print(run(sys.argv[1])[1])
