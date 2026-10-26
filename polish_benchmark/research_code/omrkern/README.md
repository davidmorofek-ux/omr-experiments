# omrkern: measured OMR to Humdrum **kern

The page is measured by code; the reader (Claude, or a person) only decides what code cannot.

| Step | Who | What |
|---|---|---|
| `prepare` | code | deskew, staves, local staff lines per x, systems, bar lines and repeats, noteheads with ids, stems, ledger-line pitch, accidental signs, key signature glyphs |
| reading | reader | durations, voices, ties, grace notes, clef changes, key and meter, which detections are not notes |
| `encode` | code | pitch from the measured step and the clef in force, accidentals carried to the end of the bar per staff and octave, ties keep accidentals over the bar line, voice columns ordered by stem direction, bar-length check, every detection used or ignored, onset order checked against x position |
| `verify` | code + reader | each system rendered with Verovio under the original, compared bar by bar |
| `score` | code | note-level score plus CER / SER / LER against a reference |

## Install

```
pip install opencv-python-headless numpy scipy verovio cairosvg editdistance
# for the agent: pip install claude-agent-sdk
```

## Use

```
python -m omrkern prepare page.png out/          # then read out/heads.txt, out/system*.png, out/accidentals.png
python -m omrkern crop out/ 2 85 545             # clean zoomed crop of system 2, x 85..545
python -m omrkern tiles out/ 7a6 16b1            # zoom on chosen heads (signs, ledger notes)
# write out/reading.txt
python -m omrkern encode out/ out/reading.txt    # -> out/page.krn, out/page.polish.krn, flags
python -m omrkern verify out/                    # -> out/compare_system{n}.png
python -m omrkern score out/page.krn ref.krn     # optional, against a reference
```

Agent (Claude Agent SDK, runs the same steps with the tools above):

```
python omr_pipeline_agent.py page.png --out out --handbook music_reading_agent_kern_semantic_handbook_v2.yaml
```

## Reading format

```
key 2-                      // 2 flats; 1# = one sharp; 0 = none
meter 9/8
clef b G2 @3:300            // lower staff switches to treble clef in bar 3 at x=300
clef b F4 @4                // and back at the start of bar 4
ignore 3b2 5a13             // detections that are not notes (clef parts, beams, signs)
bar 2
  b: 4.:2b1 16:2b2 16:2b3   // one voice on the lower staff
  a1: 8:2a7 4:2a16+2a15[    // first voice of the upper staff, a chord tied over
  a2: 4.ryy 4.:2a5          // second voice, invisible rest
```

Event tokens: `8:ID` note, `4.:ID+ID` chord, `16r` rest, `8ryy` invisible rest, `q8:ID` grace note,
`[ ] _` ties, `ID=D2` a detected head whose step was measured wrong, `=C#4` a note the detector missed,
`ID!#` `ID!-` `ID!n` a printed sign the detector missed, `ID!0` a detected sign that is not there.
Head ids are bar number + staff letter (a = top staff) + index left to right.

## Results (btrkeks/polish-scores)

| Page | How read | Notes | Pitch | Exact (pitch and duration) | CER* | SER* |
|---|---|---|---|---|---|---|
| 11 | earlier manual process, blind | 283 | 89.1% | 88.0% | 20.2% | 20.8% |
| 11 | pipeline (reference already seen, so not blind) | 283 | 99.3% | 98.6% | 1.9% | 2.1% |
| 71 | pipeline, **blind** | 271 | 99.3% | 98.9% | 4.6% | 6.4% |
| 71 | same reading after the general ledger-line fix | 271 | 99.6% | 99.3% | 4.6% | 6.3% |

*normalised text (beams, slurs, ties, articulations, header lines removed).

What is left on the two pages: a grace note pitch typed by hand one step off, a small note the reference
writes as a real 16th, three probable reference errors (page 11: bars 8 and 13), one voice-assignment
choice, and notation conventions (grace `q` vs `qq`, trill `T` not encoded).

## Known limits

- Accidental classifier is rule based; signs fused with stems or beams are missed and flagged as
  "ink left of head: sign?" for the reader to confirm with `tiles`.
- Hollow heads (half and whole notes) are detected but less tested; manuscripts are out of scope.
- Beam markers are generated from the meter, not read from the print.
- Cross-staff notes are rendered in the staff of the spine they are written in.
