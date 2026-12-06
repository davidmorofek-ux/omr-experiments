Verify and correct the reading of ONE system of a printed score.

{RULES}

JOB {JOB}, SYSTEM {S} ({INFO}). STAVES: {STAVES}
PAGE FACTS: {FACTS}
{GLOSSARY}
FORBIDDEN: do not open any reference*, *.krn, *.xml, *.parquet or *.jsonl file, or reading files of other systems.
File to correct (edit in place): {FILE_A} (reading A). {B_LINE}
View in ONE turn: the compare image {COMPARE} (TOP = scan, BOTTOM = rendering of reading A, same bars; ignore spacing) and the sheets {SHEETS}
{TOOLS}
IMAGE ALLOWANCE: about {IMAGES} images; pixel dumps are free. Budget about {TURNS} turns.
{NOTE}
BARS TO SETTLE (risk score and reasons from the code; the other bars need only the compare-image pass):
{RISK}
{DIS}

TASK
0. Clef changes inside a bar must be inline tokens (`*clefG2` right before the first note after the printed clef sign); check every small clef sign in the scan has its token and the notes after it are read in that clef.
1. Settle EVERY listed bar from the pixels: pixdump the staff of the bar (or around the head), count beams by thickness, line vs space for each head, ledger strokes one by one, accidental signs, rests, grace notes, voices, tuplets. Where readings A and B differ, neither is presumed right.
2. Compare the rendering with the scan bar by bar for anything else that differs. Ghost notes: a ledger line between two heads is not a head; delete a middle note only when no oval is there (the one case where you remove a written note). 8va: every note under the dotted line is one octave higher than printed.
3. Edit reading A in place (same format). Never invent or delete printed notes; never pad. A head shared by two voices is written in both. A printed 3 (or 6) over a group ALWAYS means a tuplet. If a bar still does not sum, keep what is printed and tag conf=L unresolved-sum. Update the `// bN ev:` line with your measurements and remove a `// doubt` line only when you settled it from the pixels; add one for anything still open.
4. Run check and physcheck, re-render, view the compare image once, finish.

FINAL MESSAGE: at most 30 words: bars changed and why, bars still conf=L.
