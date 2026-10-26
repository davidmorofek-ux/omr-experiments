# runlog.py JOB [--since ISO] : collect a run report -> jobs/JOB/run.json (stages, systems, agents with per-bar stats, reader agreement per bar)
# stages come from jobs/JOB/stages.json (written by stage.py); agents from the session's subagent transcripts whose prompt names this job
import sys, os, re, json, glob, datetime, collections
from fractions import Fraction as F
sys.path.insert(0, '/home/claude/omr'); from lib import *
from omrkern.reading import parse_reading
job = sys.argv[1]; d = J(job)
SINCE = None
if '--since' in sys.argv: SINCE = datetime.datetime.fromisoformat(sys.argv[sys.argv.index('--since') + 1]).astimezone(datetime.timezone.utc)
BASE = '/root/.claude/projects/-home-claude/4702449c-826f-5c6b-8b50-774203e1082b'
RATES = {'sonnet': dict(i=3, o=15, cr=.3, cw=3.75), 'opus': dict(i=5, o=25, cr=.5, cw=6.25)}
L = json.load(open(f'{d}/layout.json')); fa = facts(job) or {}
meter = tuple(map(int, str(fa.get('meter', '4/4')).split('/')))

def ts(s): return datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))

def bar_stats(path, system):
    """per bar: events, notes (heads), rests, chords, grace, conf, sum check per voice"""
    if not os.path.exists(path): return [], None
    txt = open(path).read(); R = parse_reading(txt)
    conf = {int(m.group(1)): m.group(2) for m in re.finditer(r'//\s*b(\d+)\s+conf=([HML])', txt)}
    notes = {int(m.group(1)): m.group(2).strip()[:160] for m in re.finditer(r'//\s*b(\d+)\s+conf=[HML]\s*(.*)', txt)}
    segs = L['systems'][system - 1]['bars']; partial = {b['n'] for b in segs if b.get('cont_from_prev') or b.get('continues')}
    want = F(4 * meter[0], meter[1]); out = []
    for b in sorted(R.bars):
        ev = no = re_ = ch = gr = 0; voices = []; ok = True
        for st, vs in R.bars[b].items():
            for vi, evs in enumerate(vs, 1):
                t = sum((e.dur for e in evs if not e.grace), F(0))
                good = (t == want) if b not in partial else (t <= want)
                ok &= good; voices.append(dict(staff=st, voice=vi, quarters=float(t), ok=good))
                for e in evs:
                    ev += 1
                    if e.rest: re_ += 1; continue
                    if e.grace: gr += 1
                    no += len(e.heads); ch += len(e.heads) > 1
        out.append(dict(n=b, events=ev, notes=no, rests=re_, chords=ch, grace=gr, conf=conf.get(b, ''), note=notes.get(b, ''),
                        sum_ok=ok, partial=b in partial, voices=voices))
    return out, R

def agents():
    res = []
    for meta in glob.glob(f'{BASE}/subagents/agent-*.meta.json'):
        aid = os.path.basename(meta)[6:-10]; f = meta[:-10] + '.jsonl'
        if not os.path.exists(f): continue
        if SINCE and os.path.getmtime(f) < SINCE.timestamp(): continue
        M = json.load(open(meta)); first = None
        with open(f) as fh:
            for l in fh:
                try: x = json.loads(l)
                except Exception: continue
                if x.get('type') == 'user': first = x; break
        if not first or f'/jobs/{job}/' not in str((first.get('message') or {}).get('content')): continue
        lines = [json.loads(l) for l in open(f) if l.strip()]
        prompt = str((first.get('message') or {}).get('content'))
        m = re.search(r'/jobs/([\w-]+)/prompts/([\w.]+)', prompt)
        if not m or m.group(1) != job: continue
        t0 = ts(first['timestamp'])
        if SINCE and t0 < SINCE: continue
        pf = m.group(2); model = M.get('model') or 'sonnet'; model = 'opus' if 'opus' in model else 'sonnet'
        usage = {}; tools = collections.Counter(); zooms = views = 0; last = t0; final = ''
        for x in lines:
            msg = x.get('message') or {}
            if x.get('timestamp'): last = max(last, ts(x['timestamp']))
            if x.get('type') != 'assistant': continue
            if msg.get('usage'): usage[msg.get('id')] = msg['usage']
            for c in msg.get('content') or []:
                if not isinstance(c, dict): continue
                if c.get('type') == 'tool_use':
                    tools[c['name']] += 1; inp = c.get('input') or {}
                    if c['name'] == 'Bash' and re.search(r'tiles\.py|zoom\.py', inp.get('command', '')): zooms += 1
                    if c['name'] == 'Read' and str(inp.get('file_path', '')).endswith('.png'): views += 1
                if c.get('type') == 'text' and c.get('text', '').strip(): final = c['text'].strip()
        tok = dict(i=0, o=0, cr=0, cw=0)
        for u in usage.values():
            tok['i'] += u.get('input_tokens', 0); tok['o'] += u.get('output_tokens', 0)
            tok['cr'] += u.get('cache_read_input_tokens', 0); tok['cw'] += u.get('cache_creation_input_tokens', 0)
        cost = sum(tok[k] * RATES[model][k] for k in tok) / 1e6
        if pf == 'seg.md': stage, role, S, rd = 1, 'bar check', None, None
        else:
            mm = re.match(r'(read|verify|marks|clef)_s(\d+)([AB]?)\.md', pf)
            if not mm: continue
            kind, S, rd = mm.group(1), int(mm.group(2)), mm.group(3) or None
            if kind == 'read' and model == 'opus' and os.path.isdir(f'{d}/readO'): rd = 'O'
            stage = {'read': 2, 'verify': 3, 'marks': 4, 'clef': 3}[kind]; role = {'read': f'reader {rd}', 'verify': 'verifier', 'marks': 'marks', 'clef': 'clef pass'}[kind]
        out_file = {None: None, 'A': 'readA', 'B': 'readB', 'O': 'readO'}.get(rd if stage == 2 else ('A' if stage in (3, 4) else None))
        bars = []
        if S and out_file:
            path = f'{d}/{"frozen" if False else out_file}/s{S}.txt'; bars, _ = bar_stats(path, S)
        res.append(dict(id=aid, description=M.get('description', ''), stage=stage, role=role, system=S, reader=rd, model=model,
                        start=t0.isoformat(), end=last.isoformat(), seconds=round((last - t0).total_seconds()), turns=len(usage),
                        tool_uses=sum(tools.values()), zooms=zooms, image_views=views, tokens=tok, cost=round(cost, 3),
                        file=f'{out_file}/s{S}.txt' if S and out_file else ('facts.json' if stage == 1 else None),
                        report=final[:1200], bars=bars,
                        bars_written=len(bars), conf={k: sum(1 for b in bars if b['conf'] == k) for k in 'HML'},
                        sum_problems=sum(1 for b in bars if not b['sum_ok'])))
    return sorted(res, key=lambda a: a['start'])

def agreement():
    """per bar and reader pair: share of notes (pitch+duration per staff) both readers wrote"""
    dirs = [x for x in ('readA', 'readB', 'readO') if os.path.isdir(f'{d}/{x}')]; out = {}
    def bag(R, b):
        c = collections.Counter()
        for st, vs in R.bars.get(b, {}).items():
            for evs in vs:
                for e in evs:
                    if e.rest: c[(st, 'r', e.dur_text)] += 1; continue
                    for hid, man, acc in e.heads:
                        if man: c[(st, f'{man[0]}{man[1] or ""}{man[2]}', e.dur_text)] += 1
        return c
    for s in L['systems']:
        S = s['n']; Rs = {}
        for x in dirs:
            p = f'{d}/{x}/s{S}.txt'
            if os.path.exists(p): Rs[x[-1]] = parse_reading(open(p).read())
        keys = sorted(Rs); bars = sorted(set().union(*[set(R.bars) for R in Rs.values()])) if Rs else []
        for b in bars:
            row = {}
            for i in range(len(keys)):
                for j in range(i + 1, len(keys)):
                    a, c = bag(Rs[keys[i]], b), bag(Rs[keys[j]], b); n = max(sum(a.values()), sum(c.values()))
                    row[keys[i] + keys[j]] = round(sum((a & c).values()) / n, 3) if n else 1.0
            out[b] = dict(system=S, pairs=row)
    return out

stages = json.load(open(f'{d}/stages.json')) if os.path.exists(f'{d}/stages.json') else []
systems = [dict(n=s['n'], staves=len(s['staves']), bars=[s['bars'][0]['n'], s['bars'][-1]['n']],
                clefs=[st.get('clef') for st in (fa.get('systems') or [{}] * 99)[s['n'] - 1].get('staves', [])] if fa.get('systems') else [],
                barlines=len((fa.get('systems') or [{}] * 99)[s['n'] - 1].get('barlines', [])) if fa.get('systems') else None) for s in L['systems']]
A = agents(); agree = agreement()
tot = dict(agents=len(A), seconds=sum(a['seconds'] for a in A), cost=round(sum(a['cost'] for a in A), 2),
           output_tokens=sum(a['tokens']['o'] for a in A), zooms=sum(a['zooms'] for a in A))
final = 'readO' if os.path.isdir(f'{d}/readO') else 'readA'
fb = []
for s in L['systems']:
    b_, _ = bar_stats(f'{d}/{final}/s{s["n"]}.txt', s['n']); fb += [dict(b, system=s['n']) for b in b_]
run = dict(job=job, title=fa.get('title') or job, generated=datetime.datetime.now(datetime.timezone.utc).isoformat(),
           facts=dict(key=fa.get('key'), meter=fa.get('meter'), notes=fa.get('notes', ''), tuplets=fa.get('tuplets', '')),
           image=dict(width=L.get('image_size', [None])[0] if L.get('image_size') else None, spacing=round(L['spacing'], 1)),
           stages=stages, systems=systems, agents=A, agreement=agree, final=dict(source=final, bars=fb), totals=tot,
           score=json.load(open(f'{d}/score.json')) if os.path.exists(f'{d}/score.json') else None)
json.dump(run, open(f'{d}/run.json', 'w'), indent=1)
print(f'run.json: {len(stages)} stages, {len(A)} agents, {len(agree)} bars compared, {len(fb)} final bars, agents ${tot["cost"]}')
