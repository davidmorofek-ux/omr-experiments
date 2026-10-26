# diff.py JOB : reading A vs reading B per system and bar (key accidentals ignored) -> cmp/disS.txt, summary line
import sys, re, collections, os
sys.path.insert(0, '/home/claude/omr'); from lib import *
from omrkern.reading import parse_reading
job = sys.argv[1]; d, L, _ = load(job); fa = facts(job); k = fa.get('key', '0')
kn = int(k[:-1]) if k[:-1].isdigit() else 0; kt = k[-1] if kn else ''
KEYSET = set(('BEADGCF' if kt == '-' else 'FCGDAEB')[:kn])
def norm(letter, acc): return '' if (acc == kt and letter in KEYSET) else acc
def notes(R, b):
    c = collections.Counter()
    for st, voices in R.bars.get(b, {}).items():
        for evs in voices:
            for e in evs:
                if e.rest: c[(st, 'rest', e.dur_text)] += 1; continue
                for hid, man, acc in e.heads:
                    if man: c[(st, f'{man[0]}{norm(man[0], man[1] or "")}{man[2]}', ('q' if e.grace else '') + e.dur_text)] += 1
    return c
def block(txt, b):
    m = re.search(rf'(?ms)^\s*bar\s+{b}\b.*?(?=^\s*bar\s+\d+|\Z)', txt); return m.group(0).strip() if m else '(none)'
os.makedirs(f'{d}/cmp', exist_ok=True); summ = []; tot = dis = 0
for s in L['systems']:
    S = s['n']; fa_, fb_ = f'{d}/readA/s{S}.txt', f'{d}/readB/s{S}.txt'
    ta, tb = open(fa_).read(), open(fb_).read(); A, B = parse_reading(ta), parse_reading(tb); out = []
    bars = sorted(set(A.bars) | set(B.bars))
    for b in bars:
        tot += 1
        if notes(A, b) != notes(B, b):
            dis += 1; out.append(f'bar {b}:\n  A: ' + block(ta, b).replace('\n', '\n     ') + '\n  B: ' + block(tb, b).replace('\n', '\n     '))
    open(f'{d}/cmp/dis{S}.txt', 'w').write('\n'.join(out) or 'no disagreements')
    summ.append(f'S{S} {len([o for o in out])}/{len(bars)}')
print(f'STAGE 3a diff: readers disagree on {dis} of {tot} bars; per system ' + ', '.join(summ))
