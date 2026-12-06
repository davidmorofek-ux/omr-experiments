# OMR experiments: instructed Claude agents read scanned scores into **kern

This repository holds an optical music recognition (OMR) pipeline. Claude agents read printed scores into Humdrum **kern, guided by a written music-notation handbook rather than a fine-tuned model. Code measures the note heads; the agents read rhythm, voices and markings from image tiles; the handbook governs every interpretation decision.

It contains:

| Folder | What is in it |
|---|---|
| `omrkern-pipeline/` | The current pipeline (one command per page, default level `fable_low`: one Fable 5.2 reader per system). Install and use: `omrkern-pipeline/README.md` |
| `runs/` | Results of runs of `omrkern-pipeline`, uploaded by the script after each run: one folder per run with `summary.md`, the kern, logs, prompts, readings and system images |
| `general_reader/` | The general-purpose reader: handbook, runbook, code and the instructions for setting it up as a Claude project (see below) |
| `polish_benchmark/` | Benchmark run 1 on 10 held-out pages of the Polish Scores dataset: protocol, frozen code, per-page outputs and scores, audit log, Word reports |
| `development_runs/` | Development pages of the same dataset, used while building the pipeline (not held out) |
| `articles/` | The thesis article, the Hebrew literature review, the references summary, the citation audit, and `REFERENCES.md` with links to the published papers |

## Headline result

Benchmark run 1, 10 held-out pages, frozen handbook and code, no fine-tuning:

- Symbol error rate (SER): **11.0% raw** (1,546 errors in 14,040 reference symbols), 8.2% normalised. Bootstrap 95% interval 6.7% to 16.7%.
- Without page 8 (a free cadenza that broke bar detection): 9.3% raw, 6.6% normalised.
- Pitch accuracy: mean 86.7%, median 93.6% (94.9% mean without page 8).
- OMR-NED (musicdiff): median 11.8, pooled 25.7.
- For context, the published fine-tuned SMT++ reports about 25.8% SER on this corpus (zero-shot 65.4%). The comparison is not yet paired on the same pages; see the article for the caveats.
- Cost: 216 agents, $96.52 agent cost, about 1 hour wall time. About $0.70 per bar including orchestration.

Details and the per-page table are in `polish_benchmark/README.md`.

## Setting up the reader as a Claude project

You need a Claude plan with Projects and with code execution in the session (Claude in Cowork or Claude Code on the web), because the pipeline runs Python and launches agents.

1. **Create the project.** In claude.ai, open Projects and choose New project. Name it, for example, "Score reader".
2. **Description.** Paste:
   > Read images or PDFs of music scores and return the Humdrum **kern transcription.
3. **Instructions.** Paste the INSTRUCTIONS block from `general_reader/PROJECT_INSTRUCTIONS.md`. It tells Claude to:
   - always run the pipeline in `RUNBOOK.md`;
   - follow the handbook for every interpretation;
   - never type pitches by hand;
   - never pad bars with rests or drop notes;
   - report status, time, tokens and cost.
4. **Project knowledge.** Upload these three files from `general_reader/`:
   - `music_reading_handbook_general_v3.yaml`
   - `RUNBOOK.md`
   - `omr_code_install.py`
5. **First use in a session.** Ask Claude to read a page, for example: "Read page 2 of the attached PDF into kern." On the first page Claude:
   - saves `omr_code_install.py` from the project and runs it, which writes the code into `/home/claude`;
   - installs the dependencies listed in `RUNBOOK.md`;
   - runs the stages: prep, bar check, readers, verify, marks, merge, render.
6. **Output.** You get `page.krn`, a flags file with anything left unresolved, and layout images that show the scan above the rendered transcription, system by system, for checking.

Notes:

- The code expects to live in `/home/claude` (fixed paths).
- The reader agents use a custom agent type, `score-reader`. If a session does not list it, Claude uses a general-purpose agent with the same prompt.
- The reader works on Western common-practice staff notation: single-staff parts, piano and full scores, printed or clean manuscripts.

## Running outside Claude projects

`general_reader/code/` holds the same code as plain files. `general_reader/RUNBOOK.md` lists every command. The agent stages need a Claude agent runtime, for example Claude Code with subagents.

## Data and licences

- The source transcriptions of the Polish Scores are published at [pl-wnifc/humdrum-polish-scores](https://github.com/pl-wnifc/humdrum-polish-scores) under CC BY 4.0. The page images and kern used here were taken from [btrkeks/polish-scores](https://huggingface.co/datasets/btrkeks/polish-scores) on Hugging Face.
- `reference.krn` files in the results folders are those dataset transcriptions, included so the scores can be reproduced. Some contain errors; see `polish_benchmark/reports/Polish_Reference_Errors.docx`.
- Published papers are not included as files; `articles/REFERENCES.md` links to them.
