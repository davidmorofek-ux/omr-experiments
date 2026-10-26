# stage.py JOB ID STATUS "summary" [key=value ...] : record a pipeline stage in jobs/JOB/stages.json (status: running|done|failed|skipped)
import sys, json, os, datetime
sys.path.insert(0, '/home/claude/omr'); from lib import *
job, sid, status, summ = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
NAMES = {'0': 'Page prep', '1': 'Bar check', '2': 'Reading', '3': 'Diff and verify', '4': 'Marks', '5': 'Merge and encode', '6': 'Render layout'}
p = f'{J(job)}/stages.json'; S = json.load(open(p)) if os.path.exists(p) else []
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
st = next((s for s in S if s['id'] == sid), None)
if not st: st = dict(id=sid, name=NAMES.get(sid, sid), start=now); S.append(st)
st.update(status=status, summary=summ, findings={**st.get('findings', {}), **dict(a.split('=', 1) for a in sys.argv[5:])})
if status in ('done', 'failed', 'skipped'): st['end'] = now
json.dump(sorted(S, key=lambda s: s['id']), open(p, 'w'), indent=1); print(f'STAGE {sid} {st["name"]}: {status}. {summ}')
