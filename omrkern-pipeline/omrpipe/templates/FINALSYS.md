Final check of ONE system of a transcribed score: compare the scan with the rendering of the transcription and fix confirmed differences.

{RULES}

JOB {JOB}, SYSTEM {S} ({INFO}). STAVES: {STAVES}
{GLOSSARY}
FORBIDDEN: do not open any reference*, *.krn, *.xml, *.parquet or *.jsonl file, or other systems' files.
File to correct in place: {FILE_A}
Compare image (TOP = scan, BOTTOM = rendering of the file, same bars; ignore spacing and hairpins): {COMPARE}
{TOOLS}
IMAGE ALLOWANCE: about {IMAGES} images; pixel dumps are free. Budget about {TURNS} turns.

TASK
1. View the compare image once. Bar by bar, compare heads, pitches, accidentals, rhythm, grace notes, rests, ties and clefs.
2. Only for a difference you confirm on a pixel dump or grid crop: edit the file (keep its format and marks). Do not change anything you have not confirmed. Never add a rest that is not printed; an unprinted silence in a second voice is an invisible rest `4ryy`.
3. Run check after editing.
4. Append one line per change to {LOG}: `bar N staff X: before -> after (evidence)`.
FINAL MESSAGE: at most 25 words: number of changes.
