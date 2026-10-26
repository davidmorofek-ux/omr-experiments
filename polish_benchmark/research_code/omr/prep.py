# prep.py JOB SOURCE [PAGE] : page image -> deskew -> staves -> systems -> bar line candidates -> overview images
#   SOURCE: a .pdf (PAGE = 1-based page), an image file, or parquet:INDEX (Polish dataset row, also saves the reference)
import sys, os, io, json, subprocess, cv2, numpy as np
from scipy.signal import find_peaks
sys.path.insert(0, '/home/claude/omr'); from lib import *
job, src = sys.argv[1], sys.argv[2]; page = int(sys.argv[3]) if len(sys.argv) > 3 else 1
d = J(job); os.makedirs(f'{d}/seg', exist_ok=True)
if src.lower().endswith('.pdf'):
    subprocess.run(['pdftoppm', '-f', str(page), '-l', str(page), '-r', '300', '-gray', '-png', src, f'{d}/raw'], check=True)
    raw = [f for f in os.listdir(d) if f.startswith('raw') and f.endswith('.png')][0]; g = cv2.imread(f'{d}/{raw}', 0)
elif src.startswith('parquet:'):
    import pyarrow.parquet as pq; from PIL import Image
    t = pq.read_table('/mnt/user-data/uploads/Downloads/train-00000-of-00001.parquet').slice(int(src[8:]), 1).to_pylist()[0]
    g = np.array(Image.open(io.BytesIO(t['image']['bytes'])).convert('L')); open(f'{d}/reference.krn', 'w').write(t['transcription_kern'])
else:
    g = cv2.imread(src, 0)
H0, W0 = g.shape
r = G.deskew(g); g, ang = (r if isinstance(r, tuple) else (r, 0.0))
b = binar(g); sp = G.staff_spacing(b)
if sp < 14:                       # low resolution: upscale so the staff spacing is about 20 px
    f = 20.0 / sp; g = cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC); b = binar(g); sp = G.staff_spacing(b)
cv2.imwrite(f'{d}/page.png', g); H, W = g.shape
# staves: 5-line groups found in vertical strips (tolerates warp), clustered across strips
def staves_in(xa, xb):
    lm = G.line_mask(b[:, xa:xb], int(sp * 3)); prof = np.convolve(lm.sum(1).astype(float), np.ones(3) / 3, 'same')
    pk, _ = find_peaks(prof, height=0.08 * max(prof.max(), 1), distance=max(2, int(sp * 0.5)))
    grp = []
    for y in pk:
        if grp and y - grp[-1][-1] < sp * 1.6: grp[-1].append(int(y))
        else: grp.append([int(y)])
    return [(gp[0], gp[-1]) for gp in grp if 3.6 * sp <= gp[-1] - gp[0] <= 4.6 * sp and len(gp) >= 4]
allst = sorted(st for f in np.arange(0.12, 0.85, 0.06) for st in staves_in(int(W * f), int(W * (f + 0.08))))
clus = []
for t, bt in allst:
    if clus and t - clus[-1][-1][0] < sp * 2: clus[-1].append((t, bt))
    else: clus.append([(t, bt)])
staves = [(float(np.median([c[0] for c in cl])), float(np.median([c[1] for c in cl]))) for cl in clus if len(cl) >= 2]
# staff left/right ends: where the five lines carry ink (broken lines tolerated)
dark = g < 170
def ends(top, bot):
    ys = [int(round(top + k * (bot - top) / 4)) for k in range(5)]
    ok = np.array([sum(dark[y - 2:y + 3, x].any() for y in ys) >= 3 for x in range(W)], float)
    sm = np.convolve(ok, np.ones(30) / 30, 'same'); xs = np.where(sm >= 0.5)[0]
    return (int(xs.min()), int(xs.max())) if len(xs) else (0, W - 1)
staves = [dict(lines=[t + k * (bt - t) / 4 for k in range(5)], x=ends(t, bt)) for t, bt in staves]
DROP = {int(v) for v in os.environ.get('DROPSTAFF', '').split(',') if v}   # 0-based staff indexes to drop (false staves, e.g. dense beams)
staves = [s for i, s in enumerate(staves) if i not in DROP]
for v in [v for v in os.environ.get('ADDSTAFF', '').split(',') if v]:   # 'top:bottom' y of a missed staff (faint lines)
    t0, b0 = map(float, v.split(':')); staves.append(dict(lines=[t0 + k * (b0 - t0) / 4 for k in range(5)], x=ends(int(t0), int(b0))))
staves.sort(key=lambda s: s['lines'][0])
# a staff overlapping the previous one (top inside it) is a false detection
_k = []
for s in staves:
    if _k and s['lines'][0] < _k[-1]['lines'][4] + sp: continue
    _k.append(s)
staves = _k
# systems: consecutive staves belong together when a vertical stroke (system line, brace, bar line) joins them
vk = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, int(sp * 2))))
def joined(a, c):
    ya, yb = int(a['lines'][4]) + 2, int(c['lines'][0]) - 2
    if yb <= ya: return True
    x0 = min(a['x'][0], c['x'][0])
    cols = list(range(max(0, x0 - int(sp * 3)), min(W, x0 + int(sp * 2))))
    left = max(vk[ya:yb, x].mean() for x in cols)
    return left > 0.9
systems = []
GROUP = int(os.environ.get('GROUP', '0'))   # forced staves per system (manuscripts without system lines)
if GROUP: systems = [staves[k:k + GROUP] for k in range(0, len(staves), GROUP)]
else:
    for st in staves:
        if systems and joined(systems[-1][-1], st): systems[-1].append(st)
        else: systems.append([st])
CTH = float(os.environ.get('CANDTH', '0.9'))
# bar line candidates: vertical strokes covering every staff of the system (and the gaps when they are joined)
VS = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, int(sp * 3))))
out = []
for n, sts in enumerate(systems, 1):
    x0 = min(s['x'][0] for s in sts); x1 = max(s['x'][1] for s in sts)
    cov = np.min([VS[int(s['lines'][0]) + 1:int(s['lines'][4]), :].mean(0) for s in sts], axis=0)
    xs = [x for x in range(x0 + int(sp * 3), min(W, x1 + int(sp))) if cov[max(0, x - 1):x + 2].max() > CTH]
    grp = []
    for x in xs:
        if grp and x - grp[-1][-1] <= 2: grp[-1].append(x)
        else: grp.append([x])
    cands = [float(np.mean(gp)) for gp in grp if len(gp) <= sp * 0.8]
    out.append(dict(n=n, staves=[dict(index=i, lines=s['lines'], x0=s['x'][0], x1=s['x'][1]) for i, s in enumerate(sts)], x0=float(x0), x1=float(x1),
                    header_end=float(x0 + sp * 8), cands=cands, key_signature=[],
                    bars=[dict(n=1, x0=float(x0), x1=float(x1), barline=None)]))
L = dict(image=f'{d}/page.png', deskewed=f'{d}/page.png', angle=float(ang), spacing=float(sp), default_clefs=['G2'] * 16, systems=out,
         warnings=[], heads=[], accidentals=[])
json.dump(L, open(f'{d}/layout_detected.json', 'w'), indent=1); json.dump(L, open(f'{d}/layout.json', 'w'), indent=1)
# overviews: up to 3 systems per image, candidates numbered, page x ticks every 100 px
strips = []
for s in out:
    y0, y1 = sys_box(s, sp); y0 = max(0, y0); y1 = min(H, y1)
    c = cv2.cvtColor(g[y0:y1], cv2.COLOR_GRAY2BGR)
    for i, x in enumerate(s['cands'], 1):
        cv2.line(c, (int(x), 0), (int(x), int(sp * 2)), (0, 160, 0), 2); cv2.putText(c, str(i), (int(x) + 3, int(sp * 2)), 0, sp / 22, (0, 140, 0), 2)
    for xt in range(100, W, 100):
        cv2.line(c, (xt, c.shape[0] - 10), (xt, c.shape[0]), (120, 120, 120), 2); cv2.putText(c, str(xt), (xt + 3, c.shape[0] - 3), 0, sp / 40, (120, 120, 120), 1)
    cv2.putText(c, f"S{s['n']} ({len(s['staves'])} staves)", (3, int(sp * 4)), 0, sp / 18, (200, 0, 200), 2)
    strips.append(c)
per = 3 if len(out[0]['staves']) <= 2 else 1; ovs = []
for k in range(0, len(strips), per):
    im = np.vstack([np.vstack([s_, np.full((8, s_.shape[1], 3), 255, np.uint8)]) for s_ in strips[k:k + per]])
    if im.shape[1] > 2000: im = cv2.resize(im, None, fx=2000 / im.shape[1], fy=2000 / im.shape[1], interpolation=cv2.INTER_AREA)
    p = f'{d}/seg/overview_{len(ovs) + 1}.png'; cv2.imwrite(p, im); ovs.append(p)
spp = [len(s['staves']) for s in out]
kind = 'single-staff part' if max(spp) == 1 else ('piano / two-staff' if max(spp) == 2 else f'score with up to {max(spp)} staves')
say(f'STAGE 0 page prep: source {os.path.basename(src)}{" p." + str(page) if src.lower().endswith(".pdf") else ""}; image {W0}x{H0} px, deskew {ang:.2f} deg; '
    f'staff spacing {sp:.1f} px; staves {len(staves)}; systems {len(out)}; staves per system {spp} ({kind}); bar line candidates {[len(s["cands"]) for s in out]}')
say('overviews:', ' '.join(ovs))
