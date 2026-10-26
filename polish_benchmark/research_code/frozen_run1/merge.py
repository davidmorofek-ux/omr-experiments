# merge.py JOB [DIR] [--systems 3] : join the system readings into one reading, encode to **kern (+ **dynam), report
#   bars split over two systems are joined voice by voice; k-bar rests expand; clefs per staff from the facts
import sys, re, json, copy
from fractions import Fraction as F
sys.path.insert(0, '/home/claude/omr'); from lib import *
from omrkern.reading import parse_reading
from omrkern.encode import encode, write_flags, to_polish
def rest_tokens(q):
    out = []; table = [(F(4), '1'), (F(3), '2.'), (F(2), '2'), (F(3, 2), '4.'), (F(1), '4'), (F(3, 4), '8.'), (F(1, 2), '8'), (F(1, 4), '16'), (F(1, 8), '32'), (F(1, 16), '64')]
    for v, t in table:
        while q >= v: out.append(t + 'ryy'); q -= v
    return out
def blocks(txt):
    """header lines (key/meter/clef with @) and {bar: [voice lines]} in order"""
    head, bars, cur = [], {}, None
    for line in txt.split('\n'):
        s = line.split('//')[0].rstrip()
        if not s.strip(): continue
        w = s.split()
        if w[0] == 'bar': cur = int(w[1]); bars.setdefault(cur, []); continue
        if w[0] in ('key', 'meter', 'clef'):
            if '@' in s or w[0] == 'clef': head.append((cur, s.strip()))
            continue
        if cur is not None: bars[cur].append(s.strip())
    return head, bars
def inline_clef(bars, sysl, staff, clef, bar, x, mq):
    """a mid-bar clef given only as a page x: put an inline *clefX token before the first event of that staff whose
    estimated x is at or after the clef. Event x is estimated engraver-style: every onset of the bar (all staves)
    gets a width growing with the shortest value starting there (d ** 0.6), mapped onto the bar's x span."""
    from omrkern.reading import parse_event
    seg = [b for b in sysl['bars'] if b['n'] == bar]
    if not seg or bar not in bars: return
    x0, x1 = seg[0]['x0'], seg[-1]['x1']
    if sysl['bars'][0]['n'] == bar: x0 = max(x0, sysl.get('header_end', x0))
    def evs(v):
        t = F(0); out = []
        for k, tok in enumerate(v.split(':', 1)[1].split()):
            if tok.startswith('<') or tok.startswith('*'): continue
            try: e = parse_event(tok.lstrip('(').replace('{', '').replace('}', ''))
            except Exception: continue
            out.append((k, t, e.dur)); t += e.dur
        return out
    starts = {}
    for v in bars[bar]:
        for k, t, d in evs(v):
            if d > 0: starts[t] = min(starts.get(t, d), d)
    on = sorted(starts); w = [float(starts[t]) ** 0.6 for t in on]; tot = sum(w) or 1.0
    pos, acc = {}, 0.0
    for t, wi in zip(on, w): pos[t] = x0 + (x1 - x0) * acc / tot; acc += wi
    for i, v in enumerate(bars[bar]):
        nm, rest = v.split(':', 1)
        if nm.strip()[0] != staff: continue
        toks = rest.split()
        for k, t, d in evs(v):
            if pos.get(t, x1) >= x - 10:
                toks.insert(k, '*clef' + clef); bars[bar][i] = nm + ': ' + ' '.join(toks); return
        return
def build(job, DIR='readA', systems=None):
    d, L, _ = load(job); fa = facts(job); sp = L['spacing']
    systems = systems or [s['n'] for s in L['systems']]
    nst = max(len(s['staves']) for s in L['systems'])
    meter = fa.get('meter', '4/4'); mq = F(4 * int(meter.split('/')[0]), int(meter.split('/')[1]))
    out = [f"key {fa.get('key', '0')}", f"meter {meter}" + ('' if fa.get('meter_printed', True) else ' hidden')]
    s1 = L['systems'][systems[0] - 1]; cur_clef = {}
    for i, c in enumerate(s1.get('clefs', [])): out.append(f'clef {LET[i]} {c}'); cur_clef[LET[i]] = c
    merged = {}; order = []; changes = []; cur_key = fa.get('key', '0')
    for S in systems:
        s = L['systems'][S - 1]; txt = open(f'{d}/{DIR}/s{S}.txt').read(); head, bars = blocks(txt)
        first = s['bars'][0]['n']
        sk = ((fa.get('systems') or [{}] * 99)[S - 1].get('key') if fa.get('systems') else None)
        if sk and sk != cur_key: changes.append(f'key {sk} @{first}'); cur_key = sk   # key change at a system start (e.g. after a double bar)
        for i, c in enumerate(s.get('clefs', [])):
            if cur_clef.get(LET[i]) != c and S != systems[0]: changes.append(f'clef {LET[i]} {c} @{first + (1 if s["bars"][0].get("cont_from_prev") else 0)}')
            cur_clef[LET[i]] = c
        orig = {b: list(v) for b, v in bars.items()}
        for _, h in sorted(head, key=lambda z: float(z[1].split(':')[-1]) if re.search(r'@\d+:', z[1]) else 0):
            if h.split()[0] == 'clef' and '@' not in h: continue
            mx = re.match(r'clef ([a-p]) (\S+) @(\d+):([\d.]+)', h)
            if mx and not any(v.strip().startswith(mx.group(1)) and '*clef' in v for v in orig.get(int(mx.group(3)), [])):
                inline_clef(bars, s, mx.group(1), mx.group(2), int(mx.group(3)), float(mx.group(4)), mq)
            changes.append(h)
            m = re.match(r'clef ([a-p]) (\S+)', h)
            if m: cur_clef[m.group(1)] = m.group(2)
        for b, vl in bars.items():
            if b in merged: merged[b].append(vl)
            else: merged[b] = [vl]; order.append(b)
    body = []
    for b in sorted(order):
        parts = merged[b]
        if len(parts) == 1:
            vl = list(parts[0])
            # a partial extra voice on a staff (a lone note with no printed rests) is completed with invisible rests
            try:
                R = parse_reading('bar 1\n' + '\n'.join('  ' + v for v in vl)); full = mq
                for b0, m0 in sorted(R.meter_changes): pass
                for i, v in enumerate(vl):
                    nm = v.split(':', 1)[0].strip()
                    st = nm[0]; sib = [x for x in vl if x.split(':', 1)[0].strip()[0] == st]
                    if len(sib) < 2: continue
                    Rv = parse_reading('bar 1\n  ' + v); evs = Rv.bars[1][st][0]; t = sum((e.dur for e in evs if not e.grace), F(0))
                    if 0 < t < full: vl[i] = v + ' ' + ' '.join(rest_tokens(full - t)) + '  // completed with invisible rests'
            except Exception: pass
            body.append(f'bar {b}'); body += ['  ' + v for v in vl]; continue
        # split bar: voice-by-voice concatenation; a voice missing in one part is filled with invisible rests
        pv = []
        for vl in parts:
            dv = {}
            for v in vl:
                nm, rest = v.split(':', 1); nm = nm.strip()
                dv[nm if len(nm) > 1 else nm + '1'] = rest.strip()
            R = parse_reading('bar 1\n' + '\n'.join('  ' + v for v in vl)); dur = F(0)
            for st, vs in R.bars.get(1, {}).items():
                for evs in vs: dur = max(dur, sum((e.dur for e in evs if not e.grace), F(0)))
            pv.append((dv, dur))
        names = sorted({n for dv, _ in pv for n in dv})
        body.append(f'bar {b}  // joined from {len(parts)} systems')
        for nm in names:
            toks = []
            for dv, dur in pv: toks.append(dv.get(nm) or ' '.join(rest_tokens(dur)))
            body.append(f'  {nm}: ' + ' '.join(toks))
    # slur hygiene per staff: a new slur opening while one is open drops the earlier open; unmatched ends are dropped
    toks = [ln.split() for ln in body]; drop = []; open_at = {}
    for i, tl in enumerate(toks):
        m = re.match(r'([a-p])\d?:', tl[0]) if tl else None
        if not m: continue
        st = m.group(1)
        for k in range(1, len(tl)):
            t = tl[k]
            if t.startswith('<') or t.startswith('//'): continue
            if t.lstrip('{').startswith('('):
                if st in open_at: drop.append((open_at[st], '('))
                open_at[st] = (i, k)
            if ')' in t:
                if st in open_at: open_at.pop(st)
                else: drop.append(((i, k), ')'))
    drop += [(v, '(') for v in open_at.values()]
    for (i, k), ch in drop: toks[i][k] = toks[i][k].replace(ch, '', 1)
    body = [('  ' if re.match(r'[a-p]\d?:', tl[0]) else '') + ' '.join(tl) if tl else '' for tl in toks]
    reading = '\n'.join(out + changes + body) + '\n'
    # encoder layout: one entry per bar number (split bars joined, k-bar rests expanded)
    E = copy.deepcopy(L); E['systems'] = [s for s in E['systems'] if s['n'] in systems]; seen = {}
    for s in E['systems']:
        nb = []
        for b in s['bars']:
            if b['n'] in seen:
                seen[b['n']]['x1'] = b['x1']; seen[b['n']]['barline'] = b['barline']; continue
            for k in range(b.get('rest_bars', 1)):
                bb = dict(b, n=b['n'] + k); nb.append(bb); seen[bb['n']] = bb
        s['bars'] = nb
    E['systems'] = [s for s in E['systems'] if s['bars']]
    for s in E['systems']:
        while len(s['staves']) < nst: s['staves'].append(copy.deepcopy(s['staves'][-1]))
    return reading, E
if __name__ == '__main__':
    job = sys.argv[1]; DIR = sys.argv[2] if len(sys.argv) > 2 else 'readA'; d = J(job)
    reading, E = build(job, DIR)
    open(f'{d}/reading.txt', 'w').write(reading); json.dump(E, open(f'{d}/layout_enc.json', 'w'), indent=1)
    kern, Fl = encode(f'{d}/layout_enc.json', reading, convention='full')
    # trills: T = whole tone, t = half tone to the diatonic upper neighbour (key signature), so no stray accidental is drawn
    SEM = dict(c=0, d=2, e=4, f=5, g=7, a=9, b=11); keyacc = {}; outk = []
    for ln in kern.split('\n'):
        if ln.startswith('*k['):
            keyacc = {m[0]: (1 if m[1] == '#' else -1) for m in re.findall(r'([a-g])([#-])', ln.split('\t')[0])}
        elif ln and ln[0] not in '*!=' and re.search(r'[Tt]', ln):
            def fix(m):
                tok = m.group(0)
                pm = re.search(r'([a-gA-G]+)(#+|-+|n)?', tok)
                if not pm: return tok
                L = pm.group(1)[0].lower(); acc = pm.group(2) or ''
                a0 = len(acc) if acc.startswith('#') else (-len(acc) if acc.startswith('-') else (0 if acc == 'n' else keyacc.get(L, 0)))
                nx = 'cdefgab'[('cdefgab'.index(L) + 1) % 7]; iv = (SEM[nx] + 12 * (L == 'b') + keyacc.get(nx, 0)) - (SEM[L] + a0)
                return re.sub(r'[Tt]', 'T' if iv == 2 else 't', tok, count=1)
            ln = '\t'.join(re.sub(r'\S*[Tt]\S*', fix, c) if i % 1 == 0 and not c.startswith(('!', '*')) else c for i, c in enumerate(ln.split('\t')))
        outk.append(ln)
    kern = '\n'.join(outk)
    open(f'{d}/page.krn', 'w').write(kern); open(f'{d}/page.polish.krn', 'w').write(to_polish(kern)); txt = write_flags(Fl, f'{d}/page.flags.txt')
    errs = [f for f in Fl.items if f['level'] == 'ERROR']
    R = parse_reading(reading); fa = facts(job); m = R.meter or (4, 4); full = F(4 * m[0], m[1]); short = []
    for b in sorted(R.bars):
        for st, vs in R.bars[b].items():
            for vi, evs in enumerate(vs, 1):
                t = sum((e.dur for e in evs if not e.grace), F(0))
                if t != full: short.append(f'{b}{st}{vi}:{float(t):g}')
    print(f'merged {len(R.bars)} bars -> {d}/page.krn; encoder errors {len(errs)}' + (': ' + '; '.join(e["msg"] for e in errs[:3]) if errs else '') +
          f'; voices not summing to the bar: {len(short)}' + (' (' + ', '.join(short[:12]) + ')' if short else ''))
