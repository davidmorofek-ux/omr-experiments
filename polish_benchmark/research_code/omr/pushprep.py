# pushprep.py JOB blob1 [blob2 ...] : stage 6 done, runlog, add layouts, copy run.json to outputs, print totals
import sys, subprocess, json
j = sys.argv[1]; d = f'/home/claude/omr/jobs/{j}'
s = json.load(open(f'{d}/score.json'))['notes']
subprocess.run(['python3', 'stage.py', j, '6', 'done', f"scored: pitch {s['pitch_correct']:.1%}"], cwd='/home/claude/omr', capture_output=True)
since = open(f'/tmp/START_{j}').read().strip() + '+00:00'
print(subprocess.run(['timeout', '100', 'python3', 'runlog.py', j, '--since', since], cwd='/home/claude/omr', capture_output=True, text=True).stdout.strip())
r = json.load(open(f'{d}/run.json')); r['layouts'] = ['/_blob/' + b for b in sys.argv[2:]]; json.dump(r, open(f'{d}/run.json', 'w'))
subprocess.run(f'cp {d}/run.json /mnt/user-data/outputs/{j}_run.json', shell=True); print(r['totals'])
