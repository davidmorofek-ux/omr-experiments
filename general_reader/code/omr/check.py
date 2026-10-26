# check.py JOB SYSTEM FILE : bar numbers of the system, parse errors, every voice sums to the meter
import sys, re, json
from fractions import Fraction as F
sys.path.insert(0, '/home/claude/omr'); from lib import *
from omrkern.reading import parse_reading
job, S, path = sys.argv[1], int(sys.argv[2]), sys.argv[3]
d, L, _ = load(job); segs = L['systems'][S - 1]['bars']; txt = open(path).read()
want_bars = sorted({b['n'] + k for b in segs for k in range(b.get('rest_bars', 1))}); partial = {b['n'] for b in segs if b.get('cont_from_prev') or b.get('continues')}
R = parse_reading(txt)
for e in R.errors: print('PARSE ERROR', e)
got = sorted(R.bars)
missing = [b for b in want_bars if b not in got]; extra = [b for b in got if b not in want_bars]
if missing or extra:
    print(f'BAR NUMBERS: expected {want_bars}; missing {missing}, unexpected {extra}' + (' (a multi-bar rest may add bars: fine if printed)' if extra else ''))
fa = facts(job) or {}; m = R.meter or tuple(map(int, fa.get('meter', '4/4').split('/')))
def meter_at(bar):
    mm = m
    for b0, m0 in sorted(R.meter_changes):
        if bar >= b0: mm = m0
    return F(4 * mm[0], mm[1])
bad = 0
for b in got:
    for st, voices in R.bars[b].items():
        for vi, evs in enumerate(voices, 1):
            t = sum((e.dur for e in evs if not e.grace), F(0)); w = meter_at(b)
            if t != w and b not in partial:
                bad += 1; print(f'bar {b} staff {st} voice {vi}: {float(t)} quarters (meter wants {float(w)})')
            elif b in partial and t > w:
                bad += 1; print(f'bar {b} staff {st} voice {vi}: {float(t)} quarters is more than a full bar ({float(w)})')
print(f'check done: {len(got)} bars, {bad} sum problems' + (f'; bars {sorted(partial)} are split over two systems (part sums are not checked)' if partial else ''))
