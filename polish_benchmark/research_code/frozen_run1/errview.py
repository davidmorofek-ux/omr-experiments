# errview.py JOB : line-by-line view of our kern next to the reference, with pitch / duration / missing / extra marks
import sys, json, re, html
sys.path.insert(0, '/home/claude/omr'); from lib import *
job = sys.argv[1]; d = J(job)
S = json.load(open(f'{d}/score.json'))
pred = open(f'{d}/page.polish.krn').read().rstrip('\n').split('\n')
ref = open(f'{d}/reference.krn').read().rstrip('\n').split('\n')

def kname(p):
    m = re.match(r'([A-G])([#\-n]*)(-?\d+)', p); L, acc, o = m.group(1), m.group(2).replace('n', ''), int(m.group(3))
    s = L.lower() * (o - 3) if o >= 4 else L.upper() * (4 - o)
    return s + acc
def bars(lines):
    out, cur = [[]], 0
    for l in lines:
        if l.startswith('='): out[-1].append(l); out.append([]); continue
        out[-1].append(l)
    return out          # out[0] = bar 1 (header lines included), out[k] = bar k+1
PB, RB = bars(pred), bars(ref)
NOTE = re.compile(r'^[({\[]*([\d.]*q*)([a-gA-G]+)([#\-n]*)')
def find(lines, spine, name, used):
    """first token in this bar/spine whose pitch is name (accidental-insensitive if needed) and not yet marked"""
    for strict in (True, False):
        for i, l in enumerate(lines):
            if l.startswith(('*', '!', '=')): continue
            cols = l.split('\t')
            if spine >= len(cols): continue
            for j, t in enumerate(cols[spine].split(' ')):
                m = NOTE.match(t)
                if not m: continue
                nm = m.group(2) + m.group(3).replace('n', '')
                ok = nm == name if strict else m.group(2) == re.sub(r'[#\-]', '', name)
                if ok and (i, spine, j) not in used: used.add((i, spine, j)); return (i, spine, j)
    return None
marks_p, marks_r = {}, {}   # bar -> {(line, spine, tok): (cls, note)}
for e in S['examples']:
    b = int(e[0]); sp = int(e[1]); kind = e[2].split()[0]; bi = b - 1
    if bi >= len(PB) or bi >= len(RB): continue
    mp = marks_p.setdefault(b, {}); mr = marks_r.setdefault(b, {})
    up = set(mp); ur = set(mr)
    if kind == 'pitch':
        r = find(RB[bi], sp, kname(e[3]), ur); p = find(PB[bi], sp, kname(e[4]), up)
        if r: mr[r] = ('pitch', f'reference {e[3]}')
        if p: mp[p] = ('pitch', f'we wrote {e[4]} instead of {e[3]}')
    elif kind == 'accidental':
        r = find(RB[bi], sp, kname(e[3]), ur); p = find(PB[bi], sp, kname(e[4]), up)
        if r: mr[r] = ('pitch', f'reference {e[3]}')
        if p: mp[p] = ('pitch', f'accidental: we wrote {e[4]} instead of {e[3]}')
    elif kind == 'duration':
        r = find(RB[bi], sp, kname(e[3]), ur); p = find(PB[bi], sp, kname(e[3]), up)
        if r: mr[r] = ('dur', f'{e[3]} lasts {e[4]} beats')
        if p: mp[p] = ('dur', f'{e[3]}: we wrote {e[5]} beats, reference {e[4]}')
    elif kind == 'missing':
        r = find(RB[bi], sp, kname(e[3]), ur)
        if r: mr[r] = ('miss', f'{e[3]} ({e[4]} beats) missing in our reading')
    elif kind == 'extra':
        p = find(PB[bi], sp, kname(e[3]), up)
        if p: mp[p] = ('extra', f'{e[3]} ({e[4]} beats) not in the reference')
def render(lines, marks):
    out = []
    for i, l in enumerate(lines):
        if l.startswith('='): continue
        cols = []
        for s, c in enumerate(l.split('\t')):
            toks = []
            for j, t in enumerate(c.split(' ')):
                m = marks.get((i, s, j))
                toks.append(f'<span class="{m[0]}" title="{html.escape(m[1])}">{html.escape(t)}</span>' if m else html.escape(t))
            cols.append(' '.join(toks))
        out.append(cols)
    return out
CSS = """:root{--bg:#fafaf8;--fg:#1d1d1b;--mut:#6b6b66;--line:#e2e2dc;--pitch:#c62828;--dur:#d97706;--miss:#7c3aed;--extra:#0369a1;--row:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecece8;--mut:#9a9a94;--line:#33332f;--pitch:#ff6b6b;--dur:#fbbf24;--miss:#c4b5fd;--extra:#7dd3fc;--row:#1e1e1c}}
body{background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,sans-serif;margin:0;padding:16px}
h1{font-size:20px;margin:0 0 4px} p{color:var(--mut);margin:4px 0 12px}
.legend span{display:inline-block;margin-right:14px}
.bar{border:1px solid var(--line);border-radius:8px;margin:10px 0;background:var(--row);overflow-x:auto}
.bh{padding:6px 10px;border-bottom:1px solid var(--line);font-weight:600}
.bh small{font-weight:400;color:var(--mut);margin-left:8px}
table{border-collapse:collapse;font:13px/1.5 ui-monospace,Menlo,monospace;width:100%}
td,th{padding:1px 10px;white-space:nowrap;text-align:left} th{color:var(--mut);font:12px system-ui;font-weight:600}
td.sep{border-left:2px solid var(--line)}
.pitch,.dur,.miss,.extra{font-weight:700;border-radius:3px;padding:0 2px}
.pitch{color:var(--pitch);outline:1.5px solid var(--pitch)} .dur{color:var(--dur);outline:1.5px dashed var(--dur)}
.miss{color:var(--miss);outline:1.5px dotted var(--miss)} .extra{color:var(--extra);outline:1.5px dotted var(--extra)}
.notes{padding:4px 10px 8px;color:var(--mut);font-size:12.5px}
.ok{display:none} body.all .ok{display:block}
button{font:inherit;padding:4px 10px;border-radius:6px;border:1px solid var(--line);background:var(--row);color:var(--fg);cursor:pointer}"""
body = []
nb = max(len(PB), len(RB))
for k in range(nb):
    b = k + 1; P = PB[k] if k < len(PB) else []; R = RB[k] if k < len(RB) else []
    if not any(not l.startswith(('*', '!', '=')) for l in P + R): continue
    mp, mr = marks_p.get(b, {}), marks_r.get(b, {})
    pr, rr = render(P, mp), render(R, mr)
    n = len([v for v in mp.values()] + [v for v in mr.values() if v[0] == 'miss'])
    cnt = {}
    for v in list(mp.values()) + [v for v in mr.values() if v[0] == 'miss']: cnt[v[0]] = cnt.get(v[0], 0) + 1
    lab = ', '.join(f'{c} {dict(pitch="pitch",dur="duration",miss="missing",extra="extra")[t]}' for t, c in cnt.items()) or 'no note errors'
    rows = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in (pr[i] if i < len(pr) else ['', ''])) + ''.join(f'<td class="{"sep" if j == 0 else ""}">{c}</td>' for j, c in enumerate(rr[i] if i < len(rr) else ['', ''])) + '</tr>' for i in range(max(len(pr), len(rr))))
    notes = '<br>'.join(html.escape(v[1]) for v in list(mp.values()) + [v for v in mr.values() if v[0] == 'miss'])
    body.append(f'<div class="bar {"err" if n else "ok"}"><div class="bh">Bar {b}<small>{lab}</small></div><table><tr><th>ours: left hand</th><th>ours: right hand</th><th class="sep">reference: left hand</th><th>reference: right hand</th></tr>{rows}</table>' + (f'<div class="notes">{notes}</div>' if notes else '') + '</div>')
n = S['notes']
page = f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Page {job[2:]} errors</title><style>{CSS}</style></head><body>
<h1>Polish page {int(job[2:])}: note errors line by line</h1>
<p>Our kern (left) next to the reference (right), bar by bar. Pitch {n['pitch_correct']:.1%}, pitch+duration {n['exact']:.1%}. Hover a marked token for the detail. Bars without note errors are hidden.</p>
<p class="legend"><span class="pitch">pitch</span><span class="dur">duration</span><span class="miss">missing (reference only)</span><span class="extra">extra (ours only)</span>
<button onclick="document.body.classList.toggle('all')">show / hide bars without errors</button></p>
{''.join(body)}</body></html>"""
open(f'/mnt/user-data/outputs/{job}_errors_line_by_line.html', 'w').write(page)
# plain text version
txt = []
for k in range(nb):
    b = k + 1; mp, mr = marks_p.get(b, {}), marks_r.get(b, {})
    if not mp and not [v for v in mr.values() if v[0] == 'miss']: continue
    txt.append(f'== bar {b}')
    P = PB[k]; R = RB[k]
    for i in range(max(len(P), len(R))):
        a = P[i] if i < len(P) else ''; r = R[i] if i < len(R) else ''
        if a.startswith('=') or r.startswith('='): continue
        tag = []
        for (li, s, j), v in mp.items():
            if li == i: tag.append({'pitch': 'P', 'dur': 'D', 'extra': 'X'}[v[0]] + ': ' + v[1])
        for (li, s, j), v in mr.items():
            if li == i and v[0] == 'miss': tag.append('M: ' + v[1])
        txt.append(f'{a:<42} | {r:<42}' + ('   <== ' + '; '.join(tag) if tag else ''))
open(f'/mnt/user-data/outputs/{job}_errors_line_by_line.txt', 'w').write('ours (left hand, right hand) | reference (left hand, right hand)\nP pitch, D duration, M missing, X extra\n\n' + '\n'.join(txt) + '\n')
print('marked', sum(len(v) for v in marks_p.values()), sum(len(v) for v in marks_r.values()), 'of', len(S['examples']))
