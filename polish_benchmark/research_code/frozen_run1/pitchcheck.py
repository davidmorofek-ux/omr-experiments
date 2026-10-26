# pitchcheck.py JOB SYSTEM : the marks pass may only add marks (and tuplet numbers); compare with the frozen reading
import sys, difflib
sys.path.insert(0, '/home/claude/omr'); from lib import *
from omrkern.reading import parse_reading
job, S = sys.argv[1], int(sys.argv[2]); d = J(job)
def seq(p):
    R = parse_reading(open(p).read()); out = []
    for e in R.errors: out.append('PARSE ERROR ' + e)
    for b in sorted(R.bars):
        for st, vs in sorted(R.bars[b].items()):
            for vi, evs in enumerate(vs):
                for e in evs:
                    out.append(f'b{b}{st}{vi + 1} ' + ('rest' if e.rest else '+'.join(f'{m[0]}{m[1]}{m[2]}' for _, m, _ in e.heads if m)) + ('q' if e.grace else '') + ('' if e.dur.denominator in (1, 2, 4, 8, 16, 32) or e.grace else ' tuplet') + (' ' + e.dur_text if e.dur.denominator in (1, 2, 4, 8, 16, 32) else ''))
    return out
a, b = seq(f'{d}/frozen/s{S}.txt'), seq(f'{d}/readA/s{S}.txt')
if a == b: print('pitches, rests and values unchanged:', len(a), 'events')
else: print('CHANGED events (undo unless only a tuplet number changed):'); print('\n'.join(l for l in difflib.unified_diff(a, b, lineterm='', n=0) if not l.startswith(('---', '+++', '@@'))))
