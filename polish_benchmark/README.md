# Polish Scores benchmark, run 1 (24 October 2026)

## Protocol

- **Split.** The 112 pages of btrkeks/polish-scores were split into 50 held-out benchmark pages and 62 development pages before testing (`protocol/benchmark_split.md`). No benchmark page was read, scored or viewed during development.
- **Sample.** Run 1 used 10 benchmark pages drawn at random (seed 20261024): 3, 6, 8, 22, 23, 46, 69, 80, 91, 102 (jobs `bm003` to `bm102`). 40 benchmark pages remain unread.
- **Freeze.** The handbook (v2.9.0), templates and code (27 files) were frozen and checksummed before the run (`protocol/FREEZE.sha256`, `protocol/FROZEN_AT`), and the checksums were verified again after it. The frozen files are in `research_code/frozen_run1/`.
- **Clean room.** Reference transcriptions were moved out of the job folders right after page prep and restored only for scoring. Agents were forbidden to open them, and the audit log (`audit/`) confirms that none did.
- **Interventions.** Every manual step is logged in `protocol/INTERVENTIONS.txt`:
  - staff grouping fixes on 3 pages;
  - meter taken from reader consensus on 4 pages (one system re-read).
- **Scoring.**
  - SER is the edit distance on kern symbols.
  - OMR-NED is computed with musicdiff.
  - Pitch and duration are matched note by note against the dataset kern.

## Results

| Page | Pitch | Pitch+dur | Raw SER | Norm SER | OMR-NED | Slur F1 | Tie F1 | Beam F1 |
|---|---|---|---|---|---|---|---|---|
| 3 | 99.3% | 99.3% | 3.3% | 1.6% | 2.2 | 0.78 | 0.89 | 1.00 |
| 6 | 98.2% | 98.2% | 5.0% | 2.8% | 6.7 | 0.89 | 0.93 | 1.00 |
| 8 | 13.2% | 11.4% | 32.7% | 28.4% | 89.3 | 0.50 | 0.80 | 0.75 |
| 22 | 89.0% | 86.9% | 22.4% | 17.6% | 12.6 | 0.78 | 0.73 | 0.99 |
| 23 | 99.5% | 99.5% | 2.3% | 0.2% | 12.0 | 0.96 | 0.67 | 0.96 |
| 46 | 91.0% | 89.1% | 14.6% | 12.5% | 13.9 | 0.89 | 0.75 | 0.96 |
| 69 | 91.7% | 90.7% | 12.6% | 6.9% | 62.4 | 0.85 | 0.78 | 0.98 |
| 80 | 97.7% | 97.4% | 8.6% | 6.6% | 11.1 | 0.68 | 0.91 | 1.00 |
| 91 | 91.8% | 90.6% | 8.3% | 6.3% | 7.7 | 0.98 | n/a | 1.00 |
| 102 | 95.4% | 94.0% | 6.8% | 5.8% | 11.7 | 0.95 | 0.77 | 0.99 |

- **Pooled SER:**
  - 11.0% raw (1,546 of 14,040), 8.2% normalised.
  - Bootstrap 95% interval 6.7% to 16.7%.
  - Without page 8: 9.3% raw, 6.6% normalised.
- **Pitch:** mean 86.7%, median 93.6%, 94.9% mean without page 8.
- **OMR-NED:** mean 23.0, median 11.8, pooled 25.7.
- **Failures:**
  - Page 8 is a free cadenza: system-end lines were read as bars that continue, which affected 6 of its 9 bars.
  - Page 69 has heavy cross-staff writing (193 notes on the other staff) and one missed bar line.
- **Cost:**
  - 216 agents: 10 bar check, 104 readers including 2 re-reads, 51 verifiers, 51 marks passes.
  - $96.52 agent cost and 2.75M output tokens, about 1 hour wall time.

## Folders

| Folder | Contents |
|---|---|
| `results/bmNNN/` | `page.krn` (full output), `page.polish.krn` (dataset convention, the scored file), `reference.krn` (dataset), `score.json`, `run.json` (agents, tokens, time), `facts.json`, `readA/` and `readB/` (the two readings per system), `reading.txt` (merged), `page.flags.txt`, `layout_N.jpg` (scan over render) |
| `results/run1_per_page.json` | Per-page data behind the Word report |
| `protocol/` | Benchmark split, freeze checksums and time, intervention log |
| `audit/` | Every agent tool call (2,980 rows), the audit script and its summary: only image tools (PIL, numpy) were used, no OMR or ML library, no reference file opened |
| `reports/` | `Polish_Benchmark_Test_Run1.docx` (line-by-line comparison of all 10 pages) and `Polish_Reference_Errors.docx` (errors in the dataset references, pages 60 and 99) |
| `research_code/` | `frozen_run1/`: the exact files used in the run (handbook v2.9.0, templates, scripts). `omr/` and `omrkern/`: the full research pipeline including scoring (`score_run.py`), which expects the dataset parquet file |

## Reference errors

The dataset references contain errors:

- On development page 60, 6 of the 7 pitch errors charged to the pipeline were errors in the reference. Correcting them raises pitch accuracy from 94.9% to 96.6%.
- On page 99 the reference transcribes 20 bars, while the page image shows only 16.

See `reports/Polish_Reference_Errors.docx`.
