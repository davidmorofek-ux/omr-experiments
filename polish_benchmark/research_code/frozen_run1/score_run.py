# score_run.py JOB : score page.polish.krn against reference.krn (only after the run) -> jobs/JOB/score.json
import sys, json, collections
sys.path.insert(0, '/home/claude/omr'); from lib import *
from omrkern.score import text_rates, score_notes, score_marks
job = sys.argv[1]; d = J(job)
p, ref = open(f'{d}/page.polish.krn').read(), open(f'{d}/reference.krn').read()
r, det = score_notes(p, ref); t = text_rates(p, ref); m, md = score_marks(p, ref)
err = [x for x in det if 'cross' not in x[2]]
kinds = collections.Counter(x[2].split()[0] for x in err)
per_bar = collections.defaultdict(lambda: collections.Counter())
for x in err: per_bar[x[0]][x[2].split()[0]] += 1
for x in md: per_bar[x[0]]['mark:' + x[2]] += 1
out = dict(reference='dataset kern (btrkeks/polish-scores)', notes=dict((k, r[k]) for k in ['notes_ref', 'notes_pred', 'pitch_correct', 'exact', 'pitch_errors', 'accidental_errors', 'duration_errors', 'missing', 'extra', 'cross_staff', 'bars_ref', 'bars_pred', 'bar_length_errors'] if k in r),
           text=dict(raw=t['raw'], normalised=t['normalised']), marks={k: v for k, v in m.items()},
           error_kinds=dict(kinds), per_bar={str(b): dict(c) for b, c in sorted(per_bar.items())},
           examples=[list(map(str, x)) for x in err[:60]])
json.dump(out, open(f'{d}/score.json', 'w'), indent=1)
n = out['notes']; print(f"score {job}: pitch {n['pitch_correct']:.1%}, exact {n['exact']:.1%}, raw CER/SER/LER {t['raw']['CER']:.1%}/{t['raw']['SER']:.1%}/{t['raw']['LER']:.1%}")
