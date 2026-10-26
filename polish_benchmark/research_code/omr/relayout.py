# relayout.py JOB : apply the checked bar lines (facts.json) to the layout. A bar that continues into the next system
# keeps its number there (two segments, one bar). A k-bar rest segment gets k bar numbers (rest_bars = k).
import sys, json, cv2, numpy as np
sys.path.insert(0, '/home/claude/omr'); from lib import *
job = sys.argv[1]; d = J(job); L = json.load(open(f'{d}/layout_detected.json')); C = facts(job); sp = L['spacing']
g = cv2.imread(f'{d}/page.png', 0); VS = cv2.morphologyEx(binar(g), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, int(sp * 3))))
def snap(s, x):
    lo, hi = int(x - sp * 1.2), int(x + sp * 1.2) + 1
    cov = np.min([VS[int(st['lines'][0]) + 1:int(st['lines'][4]), max(0, lo):hi].mean(0) for st in s['staves']], axis=0)
    return float(max(0, lo) + int(np.argmax(cov))) if cov.size and cov.max() > 0.6 else float(x)
REP = {'repeat_end': ['left'], 'repeat_start': ['right'], 'repeat_both': ['left', 'right']}
n = int(C.get("first_bar", 1)) - 1; carry = bool(C.get("cont_from_prev_page"))
for s, c in zip(L['systems'], C['systems']):
    if c.get('x0'): s['x0'] = float(c['x0'])
    mr = {m['segment']: m['count'] for m in c.get('multirest', []) or []}
    bars = []; prev = s['x0']; xs = [dict(b, x=snap(s, b['x'])) for b in c['barlines']]
    ends = xs + ([None] if (c.get('continues') or not xs) else [])
    if xs: s['x1'] = float(max(s['x1'], xs[-1]['x'] + (sp * 0.5 if not c.get('continues') else 0)))
    for i, b in enumerate(ends):
        seg = i + 1; first_cont = carry and i == 0
        if not first_cont: n += 1
        x1 = b['x'] if b else float(s['x1'])
        bl = dict(x=b['x'], x_left=b['x'], x_right=b['x'], kind='heavy' if b.get('kind') in ('end', 'double') else 'single',
                  repeat=REP.get(b.get('kind'), []), kindname=b.get('kind', 'single')) if b else None
        bar = dict(n=n, x0=float(prev), x1=float(x1), barline=bl, cont_from_prev=first_cont)
        if b is None: bar['continues'] = bool(c.get('continues'))
        if mr.get(seg, 1) > 1: bar['rest_bars'] = mr[seg]; n += mr[seg] - 1
        bars.append(bar); prev = x1
    carry = bool(c.get('continues'))
    s['bars'] = bars
    s['clefs'] = [st.get('clef', 'G2') for st in c.get('staves', [])] or ['G2'] * len(s['staves'])
    s['names'] = [st.get('name', '') for st in c.get('staves', [])]
json.dump(L, open(f'{d}/layout.json', 'w'), indent=1)
print(f'bars {n}; segments per system {[len(s["bars"]) for s in L["systems"]]}')
