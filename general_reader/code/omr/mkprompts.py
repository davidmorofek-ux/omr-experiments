# mkprompts.py JOB seg|read|verify|marks [NOTE_S=text ...] : write the agent prompts for a stage, print their paths
import sys, os, json, subprocess, glob, shutil
sys.path.insert(0, '/home/claude/omr'); from lib import *
job, stage = sys.argv[1], sys.argv[2]; d = J(job); T = lambda n: open(f'{ROOT}/templates/{n}.md').read()
notes = {int(a.split('=', 1)[0][5:]): a.split('=', 1)[1] for a in sys.argv[3:] if a.startswith('NOTE_')}
os.makedirs(f'{d}/prompts', exist_ok=True); out = []
if stage == 'seg':
    ov = ' '.join(sorted(glob.glob(f'{d}/seg/overview_*.png')))
    p = f'{d}/prompts/seg.md'; open(p, 'w').write(T('SEG').replace('{JOB}', job).replace('{OVERVIEWS}', ov)); out.append(p)
else:
    subprocess.run(['python3', f'{ROOT}/relayout.py', job], check=True, capture_output=True)
    _, L, _ = load(job); fa = facts(job)
    FACTS = f"key {fa.get('key')}; meter {fa.get('meter')} ({'printed' if fa.get('meter_printed', True) else 'inferred, not printed'}); tuplets: {fa.get('tuplets', '')}; notes: {fa.get('notes', '')}"
    def edge(S):
        def voices(path, first):
            if not os.path.exists(path): return None
            txt = [l.split('//')[0].rstrip() for l in open(path).read().split('\n')]
            bars = [i for i, l in enumerate(txt) if l.strip().startswith('bar ')]
            if not bars: return None
            i0 = bars[0] if first else bars[-1]; i1 = (bars[1] if len(bars) > 1 else len(txt)) if first else len(txt)
            out = []
            for l in txt[i0 + 1:i1]:
                if ':' not in l or not l.strip(): continue
                nm, rest = l.strip().split(':', 1); toks = rest.split()
                out.append(f"{nm}: " + ' '.join(toks[:6] if first else toks[-6:]))
            return f"{txt[i0].strip()}: " + '; '.join(out)
        p = voices(f'{d}/readA/s{S - 1}.txt', False); n = voices(f'{d}/readA/s{S + 1}.txt', True)
        return '\n'.join([f'- previous system ends with {p}' if p else '- this is the first system of the page',
                           f'- next system starts with {n}' if n else '- this is the last system of the page'])
    for s in L['systems']:
        S = s['n']; staves = '; '.join(f"{LET[i]} = {(s.get('names') or [''] * 9)[i] or 'staff ' + str(i + 1)} ({c} clef at the system start)" for i, c in enumerate(s.get('clefs', [])))
        r = subprocess.run(['python3', f'{ROOT}/tiles.py', job, str(S)], capture_output=True, text=True).stdout.strip().split('\n')
        Z = r[1].split('_z')[1].split('_')[0] if len(r) > 1 else '2'; zoom = str(round(min(5.0, float(Z) * 1.6), 1))
        common = lambda t: (t.replace('{JOB}', job).replace('{S}', str(S)).replace('{INFO}', r[0]).replace('{STAVES}', staves).replace('{FACTS}', FACTS)
                            .replace('{SHEETS}', ' '.join(r[1:])).replace('{ZOOM}', zoom).replace('{FILE_A}', f'{d}/readA/s{S}.txt')
                            .replace('{FILE_B}', f'{d}/readB/s{S}.txt').replace('{COMPARE}', f'{d}/cmp/compare{S}.png').replace('{NOTE}', notes.get(S, '')))
        if stage == 'read':
            for X in 'AB':
                os.makedirs(f'{d}/read{X}', exist_ok=True); p = f'{d}/prompts/read_s{S}{X}.md'
                open(p, 'w').write(common(T('READ')).replace('{OUT}', f'{d}/read{X}/s{S}.txt')); out.append(p)
        elif stage == 'verify':
            p = f'{d}/prompts/verify_s{S}.md'; open(p, 'w').write(common(T('VERIFY')).replace('{DIS}', open(f'{d}/cmp/dis{S}.txt').read())); out.append(p)
        elif stage == 'clef':
            p = f'{d}/prompts/clef_s{S}.md'; open(p, 'w').write(common(T('CLEF'))); out.append(p)
        elif stage == 'marks':
            os.makedirs(f'{d}/frozen', exist_ok=True); shutil.copy(f'{d}/readA/s{S}.txt', f'{d}/frozen/s{S}.txt')
            p = f'{d}/prompts/marks_s{S}.md'; open(p, 'w').write(common(T('MARKS')).replace('{EDGE}', edge(S))); out.append(p)
print('\n'.join(out))
