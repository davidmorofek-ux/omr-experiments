"""pitchcheck: the marks pass may only add marks (and tuplet numbers); compare with the frozen reading.

    pitchcheck JOB SYSTEM
"""
from __future__ import annotations

import difflib
import sys

from omrpipe.lib import J
from omrkern.reading import parse_reading


def seq(p):
    R = parse_reading(open(p).read()); out = []
    for e in R.errors:
        out.append("PARSE ERROR " + e)
    for b in sorted(R.bars):
        for st, vs in sorted(R.bars[b].items()):
            for vi, evs in enumerate(vs):
                for e in evs:
                    reg = e.dur.denominator in (1, 2, 4, 8, 16, 32)
                    out.append(f"b{b}{st}{vi + 1} " + ("rest" if e.rest else "+".join(f"{m[0]}{m[1]}{m[2]}" for _, m, _ in e.heads if m))
                               + ("q" if e.grace else "") + ("" if reg or e.grace else " tuplet") + (" " + e.dur_text if reg else ""))
    return out


def run(job, S):
    d = J(job); a, b = seq(d / "frozen" / f"s{S}.txt"), seq(d / "readA" / f"s{S}.txt")
    if a == b:
        return True, f"pitches, rests and values unchanged: {len(a)} events"
    diff = "\n".join(l for l in difflib.unified_diff(a, b, lineterm="", n=0) if not l.startswith(("---", "+++", "@@")))
    return False, "CHANGED events (undo unless only a tuplet number changed):\n" + diff


if __name__ == "__main__":
    print(run(sys.argv[1], int(sys.argv[2]))[1])
