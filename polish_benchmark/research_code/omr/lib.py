# lib.py : shared helpers for the unified OMR pipeline (any number of staves per system)
import json, os, sys, cv2, numpy as np
sys.path.insert(0, '/home/claude/omrkern')
from omrkern import geometry as G
ROOT = '/home/claude/omr'
LET = 'abcdefghijklmnop'
def J(job): return f'{ROOT}/jobs/{job}'
def load(job):
    d = J(job); L = json.load(open(f'{d}/layout.json')); g = cv2.imread(f'{d}/page.png', cv2.IMREAD_GRAYSCALE)
    return d, L, g
def facts(job):
    f = f'{J(job)}/facts.json'
    return json.load(open(f)) if os.path.exists(f) else None
def sys_box(s, sp, L=None, g=None):
    """vertical crop of a system: at least 5.5 spaces beyond the outer staff lines; with the page (L, g) it grows
    while ink continues (ledger notes, 8va marks, high chords), up to the midpoint of the gap to the neighbouring system"""
    st = s['staves']; top, bot = st[0]['lines'][0], st[-1]['lines'][-1]
    y0, y1 = int(top - sp * 5.5), int(bot + sp * 5.5)
    if L is None or g is None: return y0, y1
    H = g.shape[0]; systems = L['systems']; i = next(k for k, x in enumerate(systems) if x['n'] == s['n'])
    lim0 = (systems[i - 1]['staves'][-1]['lines'][-1] + top) / 2 if i > 0 else 0
    lim1 = (bot + systems[i + 1]['staves'][0]['lines'][0]) / 2 if i + 1 < len(systems) else H
    xa = int(min(x['x0'] for x in st)); xb = int(max(x['x1'] for x in st))
    ink = (g[:, xa:xb] < 150).sum(1) > 2
    gapmax = int(sp * 2.5)
    def grow(start, stop, step):
        last, blank, y = start, 0, start
        while (y > stop if step < 0 else y < stop) and 0 <= y < H:
            if ink[y]: last, blank = y, 0
            else:
                blank += 1
                if blank > gapmax: break
            y += step
        return last
    y0 = min(y0, int(grow(int(top - sp * 4), int(lim0), -1) - sp * 0.8))
    y1 = max(y1, int(grow(int(bot + sp * 4), int(lim1), 1) + sp * 0.8))
    return max(0, y0), min(H, y1)
def binar(g): return (cv2.adaptiveThreshold(g, 1, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 12)).astype(np.uint8)
def say(*a): print(*a, flush=True)
