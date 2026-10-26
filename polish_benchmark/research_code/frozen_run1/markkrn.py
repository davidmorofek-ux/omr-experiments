# markkrn.py JOB : page.polish.krn with wrong notes coloured (pitch red, duration orange, extra blue) -> marked.krn, then layout images
import sys, json, re, subprocess
sys.path.insert(0, '/home/claude/omr'); from lib import *
job = sys.argv[1]; d = J(job)
S = json.load(open(f'{d}/score.json'))
pred = open(f'{d}/page.polish.krn').read().rstrip('\n').split('\n')
def kname(p):
    m = re.match(r'([A-G])([#\-n]*)(-?\d+)', p); L_, acc, o = m.group(1), m.group(2).replace('n', ''), int(m.group(3))
    return (L_.lower() * (o - 3) if o >= 4 else L_.upper() * (4 - o)) + acc
starts = [0]
for i, l in enumerate(pred):
    if l.startswith('='): starts.append(i + 1)
NOTE = re.compile(r'^([({\[&]*[\d.]*q*)([a-gA-G]+)([#\-n]*)')
used = {}
def find(b, spine, name):
    lo = starts[b - 1]; hi = starts[b] if b < len(starts) else len(pred)
    for strict in (True, False):
        for i in range(lo, hi):
            l = pred[i]
            if l.startswith(('*', '!', '=')): continue
            cols = l.split('\t')
            if spine >= len(cols): continue
            for j, t in enumerate(cols[spine].split(' ')):
                m = NOTE.match(t)
                if not m: continue
                nm = m.group(2) + m.group(3).replace('n', '')
                if (nm == name if strict else m.group(2) == re.sub(r'[#\-]', '', name)) and (i, spine, j) not in used:
                    return (i, spine, j)
    return None
SIG = {'pitch': '@', 'accidental': '@', 'duration': '|', 'extra': 'i'}
miss = []
for e in S['examples']:
    b = int(e[0]); sp = int(e[1]); kind = e[2].split()[0]
    if kind == 'missing': miss.append(f'bar {b}: {e[3]} ({e[4]} beats)'); continue
    if kind not in SIG or b >= len(starts) + 1: continue
    nm = kname(e[4] if kind in ('pitch', 'accidental') else e[3])
    p = find(b, sp, nm)
    if p: used[p] = SIG[kind]
for (i, s, j), sig in used.items():
    cols = pred[i].split('\t'); toks = cols[s].split(' ')
    m = NOTE.match(toks[j]); k = m.end(); toks[j] = toks[j][:k] + sig + toks[j][k:]
    cols[s] = ' '.join(toks); pred[i] = '\t'.join(cols)
rdf = ['!!!RDF**kern: @ = marked note, color="#e00000"', '!!!RDF**kern: | = marked note, color="#f08c00"', '!!!RDF**kern: i = marked note, color="#0070e0"']
n = len(pred[0].split('\t')); body = [l for l in pred if l.strip()]
if not body[0].startswith('**'): body = ['\t'.join(['**kern'] * n)] + body
if not body[-1].startswith('*-'): body.append('\t'.join(['*-'] * n))
open(f'{d}/marked.krn', 'w').write('\n'.join(body + rdf) + '\n')
print(f'marked {len(used)} notes; missing (not drawable): {len(miss)}'); print('; '.join(miss))
