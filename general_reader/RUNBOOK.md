# OMR general reader: runbook

Turns a page of printed (or clean handwritten) Western staff notation into Humdrum **kern. Works for single-staff parts, piano and full scores. Pitches are measured by code; Claude agents read durations, voices and markings from image tiles; the handbook (`music_reading_handbook_general_v3.yaml`) governs every interpretation decision.

## 1. Setup (once per session)

Read `omr_code_install.py` from the project, save it, and run `python3 omr_code_install.py`. It writes the code into `/home/claude` (the scripts use fixed paths):

```
/home/claude/omr/                         pipeline scripts and agent prompt templates
/home/claude/omrkern/                     measuring, reading-format parser and kern encoder
/home/claude/.claude/agents/score-reader.md   agent definition (tools Read, Write, Bash; model sonnet)
```

Dependencies: `pip install opencv-python-headless numpy scipy pillow verovio cairosvg editdistance --break-system-packages`, plus `poppler-utils` (pdftoppm) for PDF input.

Each page is a JOB; its files live in `/home/claude/omr/jobs/JOB/`.

## 2. Stages

Run from `/home/claude/omr`. Report status to the user after each stage.

| # | Stage | Command | Who |
|---|---|---|---|
| 0 | Page prep | `python3 prep.py JOB SOURCE [PAGE]` (SOURCE = .pdf with 1-based PAGE, or an image) | code |
| 1 | Bar check | `python3 mkprompts.py JOB seg`, then 1 score-reader agent on `prompts/seg.md` -> `facts.json` | agent |
| 2 | Reading | `python3 mkprompts.py JOB read`, then 2 score-reader agents per system (A and B) | agents |
| 3 | Diff and verify | `python3 diff.py JOB`; `python3 render.py JOB sys S`; `python3 mkprompts.py JOB verify`, then 1 verifier per system (model opus) | code + agents |
| 4 | Marks | `python3 mkprompts.py JOB marks` (freezes reading A), then 1 agent per system for slurs, ties, dynamics, words and articulations; `python3 pitchcheck.py JOB S` confirms no note changed | agents |
| 5 | Merge and encode | `python3 merge.py JOB` -> `page.krn` (with **dynam) and `page.flags.txt` | code |
| 6 | Render | `python3 render.py JOB page` -> `out/layout_N.png` (scan over render per system) and `out/score_page{n}.png` | code |

If the score-reader agent type is not listed in the session (agent files are loaded at session start), use a general-purpose agent with model sonnet and the same prompt.

Agent prompt, always the same: `Follow the instructions in /home/claude/omr/jobs/JOB/prompts/X.md exactly. Read that file first.` Run agents in parallel, at most 20 at a time.

Optional: `python3 mkprompts.py JOB clef` for a clef pass on piano music with many mid-bar clef changes. Extra per-system notes can be passed as `NOTE_S="text"` (see `templates/examples/MANUSCRIPT_NOTE_example.md` for a handwritten source).

Bookkeeping (optional): `python3 stage.py JOB ID STATUS "summary"` records stages; `python3 runlog.py JOB` collects agents, tokens and timing into `run.json`.

## 3. Orchestrator duties

- **Key signature:** after stage 1, zoom the key signature yourself (`python3 zoom.py JOB 1 XA XB 4`) and count every sharp or flat. Miscounts (3 read as 2, 5 as 4) are the most common bar-check error.
- **Meter:** check `facts.json` against the print. If readers consistently disagree with the bar check's meter, correct `facts.json` and the meter lines of the readings.
- **Page sanity:** `python3 pagecheck.py JOB` before reading (bar lines far from the staff end, empty last bars).
- **Bars that do not add up:** `python3 check.py JOB S FILE`. Never pad with rests or delete notes; re-read the bar (handbook section 11).
- **Final review:** open the `layout_N.png` images and compare the render with the scan, system by system, before delivering.
- Log every manual intervention (what, which system, why) and include it in the report.

## 4. Deliverables

- `page.krn`: the transcription (full profile: everything printed, including dynamics, articulations and pedal).
- `page.flags.txt`: encoder warnings and unresolved items for review.
- `out/layout_N.png` and `out/score_page{n}.png`: visual check.
- For several pages, join the `page.krn` files in page order.

## 5. Cost and time

Measured on 10 pages: about $0.40 per bar for agents, about $0.70 per bar including orchestration; about 1 hour wall time for 10 pages run in parallel. Print time, tokens and cost after each run.
