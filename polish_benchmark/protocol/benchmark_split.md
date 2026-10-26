# Polish-scores split: benchmark holdout vs development (decided 2026-10-21, corrected 2026-10-21)

Dataset: btrkeks/polish-scores, 112 rows (indexes 0-111), local file /mnt/user-data/uploads/Downloads/train-00000-of-00001.parquet.

RULE: the 50 BENCHMARK pages are reserved for a later benchmark test. Never use them for development, tuning, examples or "choose a page" requests. When David says "choose one", pick from the DEVELOPMENT pool only, preferring an unused page.

CORRECTION (2026-10-21): the first split only counted pages from the polish-scores loop doc. The handbook lessons (LL-005 to LL-017) show older iterations that used more pages, 10 of which had been put in the benchmark (1, 11, 16, 19, 27, 40, 57, 74, 93, 98). They were moved to development and replaced by 10 clean pages (random, seed 20261022). Every benchmark page below has never been read, scored or viewed by any earlier run.

## Benchmark holdout (50 clean pages)
0, 3, 4, 6, 8, 9, 10, 13, 14, 18, 20, 22, 23, 26, 28, 32, 33, 34, 37, 46, 47, 48, 49, 50, 51, 54, 55, 56, 58, 59, 61, 63, 68, 69, 73, 76, 79, 80, 81, 82, 89, 91, 94, 96, 100, 101, 102, 103, 104, 111

## Development pool (62 pages)
Already used (62): 1, 2, 5, 7, 11, 12, 15, 16, 17, 19, 21, 24, 25, 27, 29, 30, 31, 35, 36, 38, 39, 40, 41, 42, 43, 44, 45, 52, 53, 57, 60, 62, 64, 65, 66, 67, 70, 71, 72, 74, 75, 77, 78, 83, 84, 85, 86, 87, 88, 90, 92, 93, 95, 97, 98, 99, 105, 106, 107, 108, 109, 110
Unused, available for "choose one" (0): none left; reuse older development pages (first used in earlier pipeline versions)
(Sources of the used list: polish-scores loop doc, handbook lessons LL-005 to LL-017, runs on 77, 90, 107, 25, 83, 52, 110, 35, 92, 30, 99, 75, 15.)

Update the "used" list after each development run.

## Development run log
Scores come from `python3 omr/score_run.py JOB` (run after the job ends) and are shown in the OMR Run Monitor ("Results against the reference", "All scored runs").

| Date | Page | Pipeline | Pitch | Pitch+dur | Raw CER/SER/LER | Slur F1 | Tie F1 | Beam F1 | Agents | Cost (agents) | Main errors |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-10-21 | 107 | unified + live monitor (marks v1) | 95.5% | 95.3% | 14.9/18.0/47.1% | 0.893 | 0.75 | 0.895 | 28 | $9.80 | bass ledger notes above staff +1 step (b4-6), b29 bass figure misplaced, doubled cross-staff notes; staff finder missed one staff |
| 2026-10-21 | 107 | same notes; new polish export + marks v2 (+ unbeamed-voice fix) | 95.5% | 95.3% | 7.1/9.3/27.5% | 0.921 | 0.727 | 0.923 | +7 | +$1.3 | ties: 1 missed (b30-31), 2 false on double-arc chords; mordent written as W instead of m |
| 2026-10-21 | 25 | unified (marks v2, new export) + clef pass | 92.3% | 90.8% | 15.8/20.0/47.4% (norm 12.6/15.9/37.1) | 0.618 | 0.681 | 0.993 | 24 | $8.88 | 30 of 45 note errors in bars 1-2 (8va chords, triplets, clef changes); chord ties across the S1/S2 break missed; tenuto (26) and arpeggios (4) not marked |
| 2026-10-21 | 83 | unified, inline clefs in readers, marks v2.1 (arpeggio, tenuto, full EDGE) | 95.7% | 93.9% | 14.4/15.3/34.7% (norm 10.8/10.4/24.4) | 0.791 | 0.552 | 0.964 | 24 | $7.60 | all 7 mid-bar clefs right first time; a verifier removed second-voice bass chord notes as "duplicates" (bars 15, 17, 19); bar 20 bass rhythm; ties: 10 of 18 written are false |
| 2026-10-21 | 52 | + verifier no-delete rule, strict tie rule, unbeamed voices | 99.4% | 99.4% | 6.5/4.4/14.6% (norm 1.6/1.5/6.3) | 0.846 | 0.865 | 0.989 | 17 | $4.45 | voice + piano (3 staves); right-end bar lines placed 65 px too far left on the deskewed page (orchestrator fix, last bars re-read by verifiers); 1 pitch, 1 accidental, 3 extra |
| 2026-10-21 | 110 | same (6 flats, 3/4, mid-bar clefs) | 86.4% | 80.6% | 18.1/21.3/52.4% | 0.949 | 0.936 | 0.918 | 25 | $8.59 | orchestrator overrode the readers' correct 6-flat key with 5 flats mid-run (post-hoc fix: pitch 91.0%, pitch+dur 85.1%, raw 17.2/19.8/47.6%, not clean); bass triplets under a printed 3 written as eighths; inner-voice durations bars 11-14 |
| 2026-10-21 | 35 | same (2 sharps, 3/8, grace notes) | 100% | 100% | 2.3/2.8/16.1% | 0.94 | n/a | 0.862 | 15 | $2.89 | bar agent and 5 of 8 readers counted 4 sharps (the two bars of each sharp glyph); orchestrator zoom fixed it to 2; grace F1 0.82 |
| 2026-10-21 | 92 | same (2 sharps, 3/8 not printed) | 99.5% | 99.5% | 5.4/7.0/31.1% | 0.984 | 0.0 | 0.80 | 21 | $3.91 | bar agent guessed 4/4, fixed to 3/8; 2 wrong + 2 extra notes; one false tie (bar 30) |
| 2026-10-21 | 30 | same (no key, 3/8, pickups, repeat, dense chords) | 97.4% | 96.6% | 13.5/17.7/41.7% | 0.84 | 0.93 | 0.94 | 25 | $12.32 | 10 accidental errors; pickup bars short as printed |
| 2026-10-21 | 99 | same (5#, 4/4 hidden, mid-bar clefs, 8va) | 75.2% (on-page 93.4%) | 74.9% | 27.7/31.3/45.7% | 0.75 | 0.95 | 1.0 | 21 | $7.99 | reference has 20 bars, image shows 16 (99 ref notes off-page); 8va groups in bars 2,4,6,8 partly an octave low (dotted line covers whole 16th group, and bars 6/8 had cut-off 8va marks) |
| 2026-10-21 | 75 | same + Opus verifiers (free recitative, 7/5/3 tuplets) | 74.1% | 69.2% | 22.1/23.2/57.5% | 0.75 | 0.85 | 0.93 | 17 | $6.32 | staff finder took dense beams for a staff (prep.py now drops overlapping staves); tuplet run values in bars 4, 6, 8 misplace onsets (missing+extra pairs); only 7 wrong pitches |
| 2026-10-21 | 15 | same (5#, 2/4 hidden, old print) | 97.4% | 97.4% | 3.5/5.0/19.5% | 0.77 | 0.83 | 0.99 | 21 | $4.88 | staff finder missed S4 treble (prep.py ADDSTAFF=top:bottom); bar agent counted 4 sharps, zoom showed 5; 4 accidentals, 5 missing |
| 2026-10-22 | 60 | + crop/ghost/8va/slur fixes (6 flats, 3/4 hidden, mid-system clefs, triplets) | 94.9% | 91.8% | 12.9/16.8/38.7% | 0.78 | 0.78 | 0.93 | 25 | $8.87 | bar agent said 5 flats, zoom 6; staff grouping merged 3 systems (GROUP=2); 7 pitch, 11 missing, 11 duration |
| 2026-10-22 | 70 | same (5#, 4/4 hidden, bass two voices with low held notes) | 97.8% | 96.7% | 10.8/13.9/38.2% | 0.93 | 0.89 | 0.98 | 21 | $4.57 | bar agent said 4 sharps, zoom 5; verifiers added the missing low bass voice |
| 2026-10-22 | 41 (reused, older dev page) | same (5# then 2# after a double bar) | 100% | 99.7% | 3.3/4.8/11.4% | 0.86 | 0.97 | 1.0 | 17 | $4.41 | merge.py ignored a key change at a system start (first score 67.5% with 99 accidental errors); fixed in merge.py, readings unchanged |

## Changes made on 2026-10-21 (marks v2)
- Beams are read from the image: marks agent writes L/J per printed group; encoder uses them as groups (_explicit_runs) and derives K/k partials. Once L/J appear anywhere in a reading, a voice without them is left unbeamed (flags), e.g. a vocal line.
- Tie vs slur rules: a tie needs same pitch, the very next note of the voice and a short arc; otherwise a slur. The marks prompt gets the last and first 6 tokens of the neighbouring systems ({EDGE}).
- Per-head ties in chords: `4:=F3[+=A3`.
- Marks prompt asks for arpeggio `:` and tenuto `~`.
- Verifiers: a head shared by two voices is written in both, never deleted as a duplicate.
- Mid-bar clef changes as inline tokens (`*clefG2` before the first note after the sign), handbook v2.9.0, LL-020. A courtesy clef at a system end takes effect from the next bar.
- to_polish export: drops **dynam spines, layout comments and staccato/accent/sforzando (the dataset never encodes them).
- Dataset quirk found: about 700 unbalanced L marks (e.g. `8ccL 16g#L 16f#J`). This costs beam recall; it can be emulated in the polish export.
- Dataset conventions confirmed: 8va passages at sounding pitch (no *8va); cross-staff gaps filled with rests; lyrics not encoded.

## Open items
- 2026-10-22 fixes from David's review: (1) system crops were fixed at 5.5 spaces above/below, cutting high/low ledger notes and 8va signs; lib.sys_box now grows the crop while ink continues, up to the midpoint of the gap to the neighbouring system, and the tile pitch grid now runs from 8 steps lower to 8 steps higher. (2) Ghost notes: a ledger line between two chord heads outside the staff was read as a middle head; READ and VERIFY now say to count ovals, not lines (VERIFY may delete a middle note with no oval). (3) 8va: every note under the whole dotted line is raised; look for the 8 near the tile top. (4) MARKS: arcs only where a printed curve is seen with both ends located; no inferred long phrase slurs; hairpins/8va/pedal/tuplet brackets are not slurs.
- prep.py: DROPSTAFF=i,j and ADDSTAFF=top:bottom env options; overlapping staves dropped automatically.
- 8va: tell readers the dotted line's x span; every note under it is raised, and look for 8va marks cut off at the top of a system strip.
- Some references cover more bars than the image (page 99): report on-page scores too.
- Key signatures: count sharp/flat glyphs, not their bars; zoom at 4-5x and check against the harmony (bass triads). On 110 the orchestrator miscounted; on 35 the agents did.
- Verifier rule added after page 110: a printed 3 always means a tuplet.
- Bar check: on deskewed pages the right-end bar line x can be off; check that the last bar's tile reaches the staff end.
