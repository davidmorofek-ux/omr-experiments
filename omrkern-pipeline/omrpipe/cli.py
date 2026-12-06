"""omr: one command for the pipeline.

    omr doctor
    omr run SOURCE [--page N] [--job NAME] [--level fable_low (default)|basic|good|excellent|max|solo|solo_fable|solo_sonnet|solo_auto] [--budget-per-bar USD] [--profile full|polish]
            [--from STAGE] [--runner sdk|cli] [--note S=text ...] [--page-readers N]
            [--reader-model MODEL] [--effort low|medium|high] [--dry-run] [--no-git]
    omr prep SOURCE [--page N] [--job NAME]            stage 0 only (then inspect seg/overview_N.png)
    omr score JOB REF.krn                               note-level and text scores against a reference
    omr upload JOB                                      upload the job's results to the git repository again
                                                        (settings: git_results in omr_config.yaml)
    omr report JOB                                      print the manifest
    omr pixdump JOB S BAR ... | omr grid ... | omr tiles ... | omr zoom ...   the measurement tools
    omr fallback-setup                                  verovio JS toolkit for machines without the python renderer
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "doctor":
        from omrpipe.doctor import check
        return 0 if check() else 1
    if cmd == "fallback-setup":
        from omrpipe.fallback import setup
        print(setup()); return 0
    if cmd in ("pixdump", "grid", "tiles", "zoom"):
        import importlib
        return importlib.import_module(f"omrpipe.tools.{cmd}").main(rest) or 0
    if cmd == "score":
        from omrkern.score import score_notes, text_rates, score_marks
        from omrpipe.lib import J
        job, ref = rest[0], rest[1]; pred = open(J(job) / "page.krn").read(); reft = open(ref).read()
        summ, det = score_notes(pred, reft); rates = text_rates(pred, reft); marks, _ = score_marks(pred, reft)
        out = dict(summary=summ, rates=rates, marks=marks, details=det)
        json.dump(out, open(J(job) / "score.json", "w"), indent=1, default=str)
        from omrpipe.archive import add_score
        arc = add_score(J(job))
        if arc:
            print(f"score added to the run archive {arc}")
            from omrpipe import gitsync
            _, msg = gitsync.upload(arc, message=f"Score for run {arc.name}: exact {100 * summ.get('exact', 0):.1f}%, pitch {100 * summ.get('pitch_correct', 0):.1f}%")
            if msg:
                print(f"GIT: {msg}")
        print(json.dumps(summ, indent=1)); print(json.dumps(rates["normalised"])); print({k: v["f1"] for k, v in marks.items()})
        for d in det[:60]:
            print(d)
        return 0
    if cmd == "upload":
        from omrpipe import gitsync
        from omrpipe.lib import J
        if not rest:
            print("omr upload JOB"); return 1
        cfg = dict(gitsync.config(), enabled=True)      # asked for by name: runs even when the automatic upload is off
        ok, msg = gitsync.upload_job(J(rest[0]), cfg)
        print(f"GIT: {msg}"); return 0 if ok else 1
    if cmd == "report":
        from omrpipe.lib import J
        print(open(J(rest[0]) / "manifest.json").read()); return 0
    ap = argparse.ArgumentParser(prog=f"omr {cmd}")
    ap.add_argument("source"); ap.add_argument("--page", type=int, default=1); ap.add_argument("--job")
    ap.add_argument("--level", default="fable_low"); ap.add_argument("--budget-per-bar", type=float); ap.add_argument("--profile", default="full")
    ap.add_argument("--from", dest="start", type=int, default=0); ap.add_argument("--runner"); ap.add_argument("--parallel", type=int, default=20)
    ap.add_argument("--note", action="append", default=[]); ap.add_argument("--page-readers", type=int)
    ap.add_argument("--reader-model", help="override the reader model of the level, e.g. claude-fable-5-2, claude-opus-5-5, sonnet")
    ap.add_argument("--effort", choices=["low", "medium", "high"], help="override the reader effort of the level")
    ap.add_argument("--runs-dir", help="folder for the run archive (default: runs_dir in omr_config.yaml, or OMR_RUNS_DIR)")
    ap.add_argument("--dry-run", action="store_true", help="write the prompts of the next agent stage and stop before any agent runs (no usage)")
    ap.add_argument("--no-git", action="store_true", help="do not upload this run's results to the git repository")
    a = ap.parse_args(rest)
    job = a.job or (Path(a.source).stem + f"_p{a.page}")
    if cmd == "prep":
        from omrpipe.stages import prep
        prep.run(job, a.source, a.page); return 0
    if cmd == "run":
        from omrpipe.controller import Page, level_for_budget
        level = level_for_budget(a.budget_per_bar) if a.budget_per_bar else a.level
        notes = {int(n.split("=", 1)[0]): n.split("=", 1)[1] for n in a.note}
        if a.dry_run:
            os.environ["OMR_DRY_RUN"] = "1"
        if a.no_git:
            os.environ["OMR_GIT"] = "0"
        pg = Page(job, level, a.profile, a.runner, a.parallel, notes, a.page_readers, a.reader_model, a.effort)
        rd = pg.cfg["readers"][0] if pg.cfg.get("readers") else {}
        print(f"omr run: job {job}, level {level} (reader {rd.get('model')} {rd.get('effort')}), profile {a.profile}, runner {pg.runner.mode}, jobs dir {pg.d.parent}")
        pg.run(a.source, a.page, a.start, a.runs_dir); return 0
    print(__doc__); return 1


if __name__ == "__main__":
    sys.exit(main())
