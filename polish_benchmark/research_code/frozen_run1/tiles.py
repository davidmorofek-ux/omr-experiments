# tiles.py JOB SYSTEM [BARS] [ZOOM] : one tile per bar segment (all staves of the system), pitch grid per staff
#   BARS = all | 2,3 (positions within the system, 1-based)
import sys, cv2, os, numpy as np
sys.path.insert(0, '/home/claude/omr'); from lib import *
sys.path.insert(0, '/home/claude/omrkern'); from omrkern.prepare import pitch_name
job, S = sys.argv[1], int(sys.argv[2]); which = sys.argv[3] if len(sys.argv) > 3 else 'all'
d, L, g = load(job); sp = L['spacing']; s = L['systems'][S - 1]
Z = float(sys.argv[4]) if len(sys.argv) > 4 else round(max(1.2, min(3.0, 24 / sp * (2.4 if len(s['staves']) == 1 else 1.6))), 1)
segs = s['bars']; sel = [b for i, b in enumerate(segs, 1) if which == 'all' or i in [int(v) for v in which.split(',')]]
y0, y1 = sys_box(s, sp, L, g); y0 = max(0, y0); y1 = min(g.shape[0], y1)
BIN = binar(g); clefs = s.get('clefs') or ['G2'] * len(s['staves'])
def local(st, xa, xb):
    lm = cv2.morphologyEx(BIN[:, xa:xb], cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(5, int(sp * 2.5)), 1))); out = []
    for y in st['lines']:
        ya, yb = int(y - sp * 0.45), int(y + sp * 0.45) + 1; prof = lm[ya:yb].sum(1).astype(float)
        out.append(ya + float(np.argmax(prof)) if prof.max() > (xb - xa) * 0.15 else y)
    a, c = np.polyfit(np.arange(5), out, 1); fit = a * np.arange(5) + c
    return [o if abs(o - f) < sp * 0.3 else f for o, f in zip(out, fit)]
def tile(b, k):
    xa = int(max(0, b['x0'] - sp * 0.4)); xb = int(min(g.shape[1], b['x1'] + sp * 0.4))
    c = cv2.cvtColor(g[y0:y1, xa:xb], cv2.COLOR_GRAY2BGR); c = cv2.resize(c, None, fx=Z, fy=Z, interpolation=cv2.INTER_CUBIC)
    c = cv2.copyMakeBorder(c, 24, 0, 34, 34, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    sts = s['staves']
    for si, st in enumerate(sts):
        ln = local(st, xa, xb); half = (ln[4] - ln[0]) / 8
        lo = (sts[si - 1]['lines'][4] + st['lines'][0]) / 2 if si > 0 else -1e9
        hi = (st['lines'][4] + sts[si + 1]['lines'][0]) / 2 if si + 1 < len(sts) else 1e9
        for kk in range(-16, 26):
            y = ln[4] - kk * half
            if not (lo < y < hi): continue
            yy = int((y - y0) * Z) + 24
            if 24 < yy < c.shape[0]:
                col = (0, 0, 200) if kk % 2 == 0 else (200, 100, 0)
                for xx in range(34, c.shape[1] - 34, 9): c[yy, xx] = col
                nm = pitch_name(clefs[si] if si < len(clefs) else 'G2', kk)
                cv2.putText(c, nm, (1, yy + 4), 0, 0.33, col, 1); cv2.putText(c, nm, (c.shape[1] - 32, yy + 4), 0, 0.33, col, 1)
        if len(sts) > 1:
            cv2.putText(c, LET[si], (2, int((st['lines'][0] - y0) * Z) + 10), 0, 0.5, (0, 120, 0), 2)
    lab = (f"bars {b['n']}-{b['n'] + b['rest_bars'] - 1} ({b['rest_bars']}-bar rest)" if b.get('rest_bars') else f"bar {b['n']}") + (' (2nd part)' if b.get('cont_from_prev') else '') + (' (continues)' if b.get('continues') else '')
    cv2.putText(c, lab, (36, 18), 0, 0.6, (180, 0, 180), 2); cv2.rectangle(c, (0, 0), (c.shape[1] - 1, c.shape[0] - 1), (180, 0, 180), 1)
    return c
W = 1500; rows, cur, cw = [], [], 0
for k, b in enumerate(sel, 1):
    t = tile(b, k); parts = []
    if t.shape[1] <= W: parts = [t]
    else:
        n_ = int(np.ceil((t.shape[1] - 80) / (W - 80))); step = (t.shape[1] - 80) / n_
        parts = [t[:, int(i * step):min(t.shape[1], int(i * step + step + 80))] for i in range(n_)]
    for p in parts:
        if cur and cw + p.shape[1] > W: rows.append(cur); cur, cw = [], 0
        cur.append(p); cw += p.shape[1] + 8
if cur: rows.append(cur)
od = f"{d}/{'sheets' if which == 'all' else 'zoom'}"; os.makedirs(od, exist_ok=True); paths = []
maxh = 1600; k = 0; buf = []
def flush(buf):
    global k
    k += 1; im = np.vstack(buf); p = f"{od}/s{S}_{which.replace(',', '-')}_z{Z}_{k}.png"; cv2.imwrite(p, im); paths.append(p)
for r in rows:
    H = max(p.shape[0] for p in r); out = np.full((H + 10, W, 3), 255, np.uint8); x = 0
    for p in r: out[:p.shape[0], x:x + p.shape[1]] = p; x += p.shape[1] + 8
    if buf and sum(b_.shape[0] for b_ in buf) + out.shape[0] > maxh: flush(buf); buf = []
    buf.append(out)
if buf: flush(buf)
first, last = segs[0], segs[-1]
info = f"system {S}: {len(s['staves'])} staff(s), bars {first['n']}-{last['n']}"
if first.get('cont_from_prev'): info += f"; bar {first['n']} is the second part of a bar begun at the end of the previous system"
if last.get('continues'): info += f"; bar {last['n']} continues into the next system (no bar line at the right edge)"
print(info); print('\n'.join(paths))
