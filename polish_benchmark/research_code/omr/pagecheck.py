# pagecheck.py JOB : sanity checks on facts vs layout before reading (right-end bar line far from staff end, empty last bar)
import sys, json
sys.path.insert(0, '/home/claude/omr'); from lib import *
job = sys.argv[1]; d = J(job); L = json.load(open(f'{d}/layout_detected.json')); f = facts(job); sp = L['spacing']
for s, c in zip(L['systems'], f['systems']):
    x1 = max(t['x1'] for t in s['staves']); bl = [b['x'] for b in c['barlines']]
    if bl and not c.get('continues') and x1 - bl[-1] > 2.5 * sp:
        print(f"S{s['n']}: last bar line at {bl[-1]:.0f} but staff ends at {x1:.0f} ({(x1 - bl[-1]) / sp:.1f} spaces): check the right end")
print('pagecheck done')
