# Runs of omrkern-pipeline

`omrkern-pipeline/omr.py` uploads the results of every run here, one folder per run, named by date, time, job and level, for example `2026-12-06_1410_score_p4_fable_low/`.

Each folder holds:

- `summary.md`: source and page, level, reader model and effort, time, cost, tokens, cost by stage, doubtful readings, encoder warnings, and the scan-over-rendering image of every system. Open it first.
- `page.krn`: the transcription.
- `systems/system_NN.png`: one image per system, the scan above the rendering of the transcription.
- `prompts/`: the exact prompt every agent received. `readings/`: what the agents wrote.
- `run.log`, `costs.jsonl`, `manifest.json`, `stages.json`, `facts.json`, `doubts.json`, `page.flags.txt`, and `score.json` when the run was scored against a reference.

The upload is set under `git_results` in `omrkern-pipeline/omr_config.yaml`; see "Results in git" in `omrkern-pipeline/README.md`.
