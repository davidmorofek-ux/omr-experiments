# Audit: what read the images in Polish benchmark run 1

Run: 10 held-out pages (3, 6, 8, 22, 23, 46, 69, 80, 91, 102), 24 Oct 2026, 16:51 to 17:49 UTC. Pipeline frozen at 16:51:29 UTC.
Source of evidence: the full transcripts of every subagent, as stored by the agent runtime, plus the orchestrator transcript.

## 1. Every agent tool call
- Agents: 216 (bar check 10, readers 104, verifiers 51, marks 51).
- Tool calls: 2980: Read 2205, Bash 553, SubagentHandback 216, Write 6. No other tool was available to the agents (score-reader type: Read, Write, Bash).
- Read targets: 1,887 images (bar tiles, zooms, overlays), 216 prompt files, 102 reading files.
- Programs run in Bash: check.py 270, tiles.py 187, render.py 120, pitchcheck.py 74, cd 71, zoom.py 17, ls 12, python3 12, cat 7, sed 4, crop.py 3, e6.py 2.
  - check.py: duration sums per bar. tiles.py, zoom.py: crop and enlarge the scan. render.py: Verovio drawing of the agent's own reading over the scan. pitchcheck.py: guard that marks agents did not change pitches. crop.py and e6.py: small helper files written by two agents (a PIL crop; a text rewrite of a reading file).
- Python modules imported in inline agent code: PIL 77, glob 10, re 6, json 4, numpy 3, sys 1. No music or OMR library.
- Calls matching OMR tools, ML frameworks or network access (audiveris, oemer, SMT, PhotoScore, Legato, Transcoda, HOMR, TrOMR, music21, MuseScore, Tesseract, torch, transformers, Hugging Face, pip, curl, wget, http): none. The 6 automatic flags were false positives: the word "legato" in dynamics text written into reading files and handback messages.
- Reads of reference transcriptions, the dataset file or any .krn file: none.

## 2. Pipeline code
- 27 frozen files, SHA-256 verified unchanged after the run (FREEZE.sha256).
- Libraries imported by the pipeline: OpenCV (cv2), NumPy, SciPy (peak finding), PIL, CairoSVG, Verovio (engraving our output only), and the project's own omrkern package (imports only cv2, numpy and the standard library). No OMR engine or trained model.

## 3. Orchestrator
- 76 orchestrator shell commands from the start of the run to this audit. The only music libraries used were music21, converter21 and musicdiff, installed at 17:50 UTC after all pages were merged, to compute OMR-NED for scoring.
- oemer (an OMR engine) is installed in the environment since 19 Oct 2026 from earlier exploratory work. It was never called by any agent or by the orchestrator during the run.

## 4. Interventions
See INTERVENTIONS.txt: staff fixes on 3 pages, meter from reader consensus on 4 pages, one system re-read.

## Files
- agent_tool_calls.csv: one row per tool call (job, agent id, prompt, timestamp, tool, program, arguments; 2,980 rows).
- summary.json: counts and flags.
- FREEZE.sha256, FROZEN_AT, INTERVENTIONS.txt.
- audit.py: the script that produced this audit.
