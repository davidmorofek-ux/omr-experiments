# render.py JOB sys S        -> cmp/compareS.png (scan strip over a rendering of reading A for that system)
# render.py JOB page [KRN]   -> out/layout.png (every system: scan over the rendering of the same bars) + out/score_page{n}.png
import sys, io, json, verovio, cairosvg, subprocess, os
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, '/home/claude/omr'); from lib import *
from omrkern.encode import encode
job, mode = sys.argv[1], sys.argv[2]; d, L, g0 = load(job); sp = L['spacing']; G_ = Image.open(f'{d}/page.png').convert('RGB')
def rend(kern, m0, m1, lin, scale):
    tk = verovio.toolkit(); tk.setOptions({'breaks': 'none', 'scale': scale, 'adjustPageHeight': True, 'adjustPageWidth': True, 'pageWidth': 60000,
                                           'header': 'none', 'footer': 'none', 'spacingLinear': lin, 'spacingNonLinear': 0.55})
    tk.loadData(kern); tk.select({'measureRange': f'{m0}-{m1}'}); tk.redoLayout()
    R = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=tk.renderToSVG(1).encode(), background_color='white'))).convert('RGB')
    bb = Image.eval(R.convert('L'), lambda v: 255 - v).getbbox(); return R.crop((max(0, bb[0] - 8), max(0, bb[1] - 8), bb[2] + 8, bb[3] + 8))
def block(s, kern, m0, m1):
    ys = [y for st in s['staves'] for y in st['lines']]
    O = G_.crop((max(0, int(s['x0']) - 15), max(0, int(min(ys) - 5 * sp)), min(G_.width, int(s['x1']) + 15), min(G_.height, int(max(ys) + 5 * sp))))
    scale = 100 * sp / 18.0; lin = 0.25; target = O.width
    for _ in range(4):
        try: R = rend(kern, m0, m1, lin, scale)
        except Exception: lin = lin * 0.5; continue
        r = target / R.width
        if abs(r - 1) < 0.04: break
        lin = max(0.02, min(2.0, lin * r ** 1.3))
    R = R.resize((target, max(1, int(R.height * target / R.width))))
    B = Image.new('RGB', (O.width + 70, O.height + R.height + 24), 'white'); B.paste(O, (70, 0)); B.paste(R, (70, O.height + 6))
    dr = ImageDraw.Draw(B); dr.text((6, O.height // 2 - 10), f"S{s['n']}", fill=(170, 0, 170), font=ImageFont.load_default(size=22))
    dr.text((6, O.height + R.height // 2), 'kern', fill=(0, 90, 200), font=ImageFont.load_default(size=16))
    dr.line((0, B.height - 9, B.width, B.height - 9), fill=(200, 200, 200), width=2); return B
def rng(s): return s['bars'][0]['n'], s['bars'][-1]['n'] + s['bars'][-1].get('rest_bars', 1) - 1
if mode == 'sys':
    S = int(sys.argv[3]); import merge
    reading, E = merge.build(job, 'readA', [S]); json.dump(E, open(f'{d}/layout_sys{S}.json', 'w'))
    kern, _ = encode(f'{d}/layout_sys{S}.json', reading, convention='full')
    m0, m1 = rng(L['systems'][S - 1]); first = min(b['n'] for s in E['systems'] for b in s['bars'])
    os.makedirs(f'{d}/cmp', exist_ok=True); p = f'{d}/cmp/compare{S}.png'; block(L['systems'][S - 1], kern, m0 - first + 1, m1 - first + 1).save(p); print(p)
else:
    kern = open(sys.argv[3] if len(sys.argv) > 3 else f'{d}/page.krn').read(); blocks = []
    for s in L['systems']:
        m0, m1 = rng(s); blocks.append(block(s, kern, m0, m1))
    W = max(b.width for b in blocks); H = sum(b.height for b in blocks)
    pages = []; cur = []; h = 0
    for b in blocks:
        if cur and h + b.height > 4200: pages.append(cur); cur, h = [], 0
        cur.append(b); h += b.height
    pages.append(cur); outs = []
    for i, pg in enumerate(pages, 1):
        C = Image.new('RGB', (W, sum(b.height for b in pg)), 'white'); y = 0
        for b in pg: C.paste(b, (0, y)); y += b.height
        p = f'{d}/layout_{i}.png'; C.save(p); outs.append(p)
    tk = verovio.toolkit(); tk.setOptions({'pageWidth': 2100, 'pageHeight': 2970, 'scale': 40, 'footer': 'none'}); tk.loadData(kern)
    for i in range(1, tk.getPageCount() + 1):
        cairosvg.svg2png(bytestring=tk.renderToSVG(i).encode(), write_to=f'{d}/score_page{i}.png', background_color='white'); outs.append(f'{d}/score_page{i}.png')
    print('\n'.join(outs))
