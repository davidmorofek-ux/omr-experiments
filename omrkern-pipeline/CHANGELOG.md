# Changelog

## 2026-12-06
- The pipeline now lives in the repository davidmorofek-ux/omr-experiments, folder omrkern-pipeline.
- Results upload to git: after every run the archive folder is copied into `runs/<run name>/` of the repository,
  committed and pushed (omrpipe/gitsync.py). Settings under `git_results` in omr_config.yaml; `--no-git` or OMR_GIT=0
  skips it for one run; `omr upload JOB` repeats it; `omr score` adds the score to the uploaded folder; `omr doctor`
  shows where the results go. A failed upload never fails a run. Interrupted runs and dry runs are not uploaded.

## 2026-11-15
- Run archive: every run (finished, stopped by the usage limit, or interrupted) gets its own folder under the runs
  directory (omr_config.yaml: runs_dir, default G:\My Drive\Academic\OMR Thesis\Runs; or --runs-dir / OMR_RUNS_DIR):
  summary.md, run.log, kern, costs, prompts, readings, manual interventions, and one scan-over-rendering image per
  system in systems/. `omr score` adds the score to the run's archive. If the folder is not on the computer the
  archive goes to ./runs.
- Live status: while agents work, a line every 30 s (OMR_STATUS_SECS) with elapsed time, pipeline step, agents
  working and done, and cost so far; every agent prints a line when it finishes.
- Default level is now `fable_low`: one Fable 5.2 reader per system at effort low, notes and marks written in one pass,
  no verifier, no marks or final stage (7 to 8 agents per page). Measured on polish-scores pages 1/4/6: 95.6% exact,
  $20.56 for the three pages, 4 to 7 minutes per page. Real-world check: Boccherini quintet, Violin I page 1, $7.34.
- Targeted zoom step in every solo level (`reader_extra` in levels.yaml): zoom 8x on grace notes and heads touching
  a ledger line. On page 4 it fixed the grace notes (92.3% to 96.3%) for about 6% more cost.
- Cross-staff beam rule in handbook/stage_briefs.yaml (all levels): heads hanging on another staff's beam belong to
  that beam's group; three notes under one beam in one beat are a triplet even across the staves.
- Agents load the pipeline tools up front and only Read/Write/Edit as built-in tools (ENABLE_TOOL_SEARCH=false):
  no ToolSearch round trip per agent, about 18% less cost and time.
- Prep: staves next to dense beams are no longer missed; scanner borders and faint staff-line ends no longer
  distort the staff extents.
- Render: bar ranges account for multi-bar rests (the renderer merges runs of empty bars into one measure).
- New options: `--reader-model`, `--effort`, `--dry-run`; level `solo_auto` (code-only router per system:
  clean, sparse systems to Sonnet high, blurred or busy systems to Fable low).
- Experiment presets moved to omrpipe/levels_experiments.yaml (run only by name; includes the old solo structure).
- Cost prediction recalibrated from 1169 agents (dollars per agent turn per model family).
