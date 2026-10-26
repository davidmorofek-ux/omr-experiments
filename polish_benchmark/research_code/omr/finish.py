# finish.py JOB : merge, render page, score, jpg layouts, copy outputs, print summary
import sys, subprocess, json, glob, os
from PIL import Image
j = sys.argv[1]; d = f'/home/claude/omr/jobs/{j}'; run = lambda *a: subprocess.run(['python3', *a], capture_output=True, text=True, cwd='/home/claude/omr')
run('stage.py', j, '4', 'done', 'marks agents')
print(run('merge.py', j).stdout.strip().split('\n')[-1])
run('render.py', j, 'page'); run('stage.py', j, '5', 'done', 'merged and rendered')
print(run('score_run.py', j).stdout.strip().split('\n')[-1])
s = json.load(open(f'{d}/score.json'))
print({k: round(v['f1'], 2) for k, v in s['marks'].items()}, s['error_kinds'])
n = j[2:]; out = '/mnt/user-data/outputs'
os.system(f'cp {d}/page.krn {out}/polish_p{n}.krn; cp {d}/page.polish.krn {out}/polish_p{n}.polish.krn')
for p in sorted(glob.glob(f'{d}/layout_[0-9].png')):
    i = p[-5]; im = Image.open(p).convert('RGB'); im.resize((1500, int(im.height * 1500 / im.width))).save(f'{d}/{j}_layout_{i}.jpg', quality=82)
    os.system(f'cp {p} {out}/polish_p{n}_layout_{i}.png'); print(f'{d}/{j}_layout_{i}.jpg')
