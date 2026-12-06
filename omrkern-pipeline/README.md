# omrkern-pipeline v4

Score scans to Humdrum **kern with Claude agents. Plain Python: one folder, one entry script, a quality dial (basic, good, excellent, max). No installer, no binary, nothing written outside the folder except the jobs directory you choose.

## What is in the folder

```
omr.py                     entry script (python3 omr.py ...)
requirements.txt           python packages
omrpipe/levels.yaml        THE DIAL: readers, verifiers, models, turn caps, images, votes per level
omrpipe/levels_experiments.yaml   experiment presets, run only by name
omrpipe/handbook/stage_briefs.yaml   reading rules handed to every agent, per stage (seg, read, verify, recheck, marks)
omrpipe/templates/*.md     the prompt of each agent type (READ_A, READ_B, READ_P, VERIFY, RECHECK, MARKS, ...)
omrpipe/tools/             measurement tools the agents call: pixdump, grid, tiles, zoom (+ pqread for the parquet reference)
omrpipe/stages/            code stages: prep, check, diff, physcheck, risk, recheck, merge, render, pitchcheck, relayout
omrpipe/controller.py      the stage sequence; omrpipe/runner.py runs agents through the Claude Agent SDK
omrkern/                   reading parser, kern encoder, scorer (pure python)
refs/                      ten polish-scores reference pages (pageNN_rowR.krn) for benchmarking
omr_config.yaml            where the run archive goes, and the upload of results to git
omrpipe/gitsync.py         copies each run's results into the git repository, commits and pushes
tests/                     encoder regressions and the upload test (python3 -m pytest -q tests)
```

The two YAML files are the only things an agent run depends on besides the code: `levels.yaml` decides who runs, `stage_briefs.yaml` decides what rules they are given. Edit them, no code change needed.

## Install (any machine)

```
git clone https://github.com/davidmorofek-ux/omr-experiments
cd omr-experiments/omrkern-pipeline
python3 -m pip install -r requirements.txt
irm https://claude.ai/install.ps1 | iex           # Claude Code CLI, Windows PowerShell (no Node needed)
# curl -fsSL https://claude.ai/install.sh | bash   # same on macOS / Linux
claude                                           # once: log in with your Claude account
python3 omr.py doctor
```

PDF pages are read with poppler (`pdfimages`) when it is on PATH, otherwise with PyMuPDF from the requirements; nothing else to install.

Credentials: the agents run on whatever the Claude Code CLI is logged in with. Your own Claude login means subscription usage (limits in 5-hour windows); `ANTHROPIC_API_KEY` in the environment means pay per use. The folder ships no credential and stores none. `doctor` prints which one it found.

Rendering uses the `verovio` package and PyMuPDF for SVG to PNG (cairosvg is used instead when it is installed with its native library). If `verovio` will not install: `python3 omr.py fallback-setup` (needs `node` and `rsvg-convert`). If `claude-agent-sdk` is missing the runner falls back to `claude -p`.

## Use

```
export OMR_JOBS=~/omr_jobs                              # default: ./omr_jobs next to omr.py
python3 omr.py run score.pdf --page 4                   # DEFAULT level fable_low: one Fable 5.2 reader per system, low effort, marks in the same pass
python3 omr.py run score.pdf --page 4 --level good      # the v3 pipeline: 2 sonnet readers + opus verifier per system
python3 omr.py run score.pdf --page 4 --level excellent --page-readers 2
python3 omr.py run score.pdf --page 4 --level basic     # one reader, a draft
python3 omr.py run score.pdf --page 4 --from 3          # resume at stage 3 after a stop (usage limit, crash)
python3 omr.py score score_p4 refs/page04_row22.krn     # when a reference exists
python3 omr.py report score_p4
```

Levels (`omrpipe/levels.yaml`):

| level | what runs | measured (polish-scores pages 1 / 4 / 6) |
|---|---|---|
| basic | one sonnet tile reader per system, marks | draft only |
| good | opus facts review, 2 sonnet readers per system, opus verifier per system, marks, sonnet final | 91.7 to 96.9% on page 4, about $19 a page |
| excellent | good + whole-page opus reader, pixel-route reader, glossary, physical checks, 3-vote rechecks | 96.6 to 98.5% on page 4, $26 to 35 a page |
| max | excellent + second page reader, opus glossary and final | |
| **fable_low (default)** | ONE Fable 5.2 reader per system at effort low, notes and marks in one pass; no verifier, no marks or final stage | 99.0 / 92.3 / 95.6 (95.6% pooled), $20.56 for the three pages, 16 min |
| solo | ONE Opus 5.5 reader per system writing notes and marks in one pass; no verifier, no marks or final stage (7 to 8 agents) | 99.3 / 95.7 / 88.4, $23.40 for the three pages |
| solo_fable | as solo with a Fable 5.2 reader | 99.3 / 97.5 / 92.8, about $43 |
| solo_sonnet | as solo with a Sonnet 5.5 reader | not yet measured in this structure |

Solo reader overrides: `--reader-model claude-fable-5-2 --effort low` (any model id the Claude CLI accepts; effort low, medium or high). Example: `python3 omr.py run score.pdf --page 4 --level solo --reader-model claude-fable-5-2 --effort medium`.

`--dry-run` writes the prompts of the next agent stage, prints which agents would start (model, effort, turn cap) and stops before any agent runs, so it uses no usage. Each run prints a predicted cost at stage 1; it is calibrated from 1169 agents but only within about a factor of two.

Experiment presets from November 2026 (no-rules, no-zoom, one-pass, cascade, the old solo structure as `solo_old`, `solo_fable_old`, `solo_sonnet_old`, and others) are in `omrpipe/levels_experiments.yaml` and run only when named with `--level`.

`--budget-per-bar X` picks the nearest level. All agents of a stage run in parallel (`--parallel`, max 20).

Deliverables in `$OMR_JOBS/<job>/`: `page.krn`, `page.flags.txt` (encoder warnings), `doubts.json` (every doubt with chosen and alternative reading), `out/layout_N.png` (scan over rendering per system, doubtful bars boxed red), `out/score_pageN.png`, `manifest.json` (level, predicted and actual cost, agents per stage, minutes), `costs.jsonl` (every agent: model, turns, tokens, cost). The run prints status after every stage and the totals at the end.

Stages: 0 prep (code), 1 bar check + facts review, 1b glossary, 2 readers, 3 diff + risk + verify + rechecks by vote, 4 marks, 5 merge and encode, 6 final check and render. `stages.json` records each; `--from N` resumes keeping existing readings.

Manual layout fixes for prep (environment variables): `GROUP=2` staves per system, `ADDSTAFF=top:bottom` y of a missed staff, `DROPSTAFF=i,j`, `CANDTH=0.8` bar line candidate threshold. `--note S="text"` passes a note to the agents of system S.

## Starting a new project with this folder

1. Clone the repository (see Install); `python -m pip install -r requirements.txt`; install Claude Code and log in once (`claude`, then `/login`).
2. `python omr.py doctor` must show every row ok.
3. `python omr.py run score.pdf --page 1` runs the default (`fable_low`). Add `--dry-run` first to see the agents it would start without using any usage.
4. Single-staff parts: if prep groups staves wrongly, set `GROUP=1` before the command; a missed staff can be added with `ADDSTAFF=top:bottom` (y of its top and bottom line, from `omr prep` output).
5. Each run also writes an archive folder under `runs_dir` from `omr_config.yaml` (default `G:\My Drive\Academic\OMR Thesis\Runs`): `summary.md`, `run.log`, the kern, costs, prompts, readings, and `systems/system_NN.png` (scan over rendering, one image per system). While agents work, a status line every 30 seconds shows elapsed time, the step, and agents working and done.
6. Results: `omr_jobs/<job>/page.krn` and `omr_jobs/<job>/out/layout_1.png` (scan over rendering, doubtful bars boxed red). Costs per agent are in `costs.jsonl`.

What changed recently is in CHANGELOG.md.

## Results in git

After every run the script uploads the run's results to the git repository. The run archive folder is copied into `runs/<run name>/` of the repository, committed and pushed. `summary.md` in that folder shows the level, cost and the scan-over-rendering image of every system, so a run can be read on GitHub.

```
python3 omr.py run score.pdf --page 4            # ends with a line "GIT: results uploaded to ..., folder runs/<run name>"
python3 omr.py run score.pdf --page 4 --no-git   # this run stays on the computer
python3 omr.py upload score_p4                   # upload a job's results again (after a failed push, or with the upload off)
python3 omr.py score score_p4 refs/page04_row22.krn   # the score is added to the uploaded folder too
```

What it needs:

- `git` installed on the computer and allowed to push to the repository. Check once by hand with `git push` in the clone.
- The pipeline folder inside a clone of the repository, which is the case after the `git clone` above. When you run a copy that is not inside a clone, set `git_results.repo_dir` in `omr_config.yaml` to the path of a clone.

Settings are under `git_results` in `omr_config.yaml`: `enabled`, `repo_dir`, `folder` (default `runs`), `images` (`systems`, `all` or `none`), `push`, `max_file_mb`. `python3 omr.py doctor` shows where the results will go. A failed upload never fails a run: the line starting with `GIT:` says what happened. Interrupted runs and dry runs are not uploaded.

The uploaded folder is the run archive as it is, so its log and prompts contain the paths of the computer that ran it.

## Tools (also used by the agents, in-process through the SDK)

```
python3 omr.py pixdump JOB S BAR [--staff b] [--around X --half 12]   native pixels as text, rows tagged with measured pitches
python3 omr.py grid JOB S --bar N [ZOOM]                               labelled crop, measured ledger strokes in green
python3 omr.py tiles JOB S 2,3 [ZOOM]                                  bar tiles with pitch grid (zoom up to 10)
python3 omr.py zoom JOB S XA XB [ZOOM]                                 plain crop
```

## Profiles

`--profile full` encodes everything printed (dynamics in a **dynam spine, articulations, pedal). `--profile polish` follows the polish-scores dataset conventions (no dynamics, no staccato or accents, visible rests in extra voices).

## Moving to another machine or project

Copy the folder. Nothing in it refers to an absolute path; jobs live where `OMR_JOBS` points. To adapt the reading rules for a different repertoire edit `omrpipe/handbook/stage_briefs.yaml`; to change the dial edit `omrpipe/levels.yaml`.
