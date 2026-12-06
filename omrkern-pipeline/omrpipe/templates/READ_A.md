Read ONE system of a printed score from image tiles into a reading file (reader A: the image route). Work from the IMAGES ONLY.

{RULES}

ASSIGNMENT: JOB {JOB}, SYSTEM {S}. {INFO}
STAVES (top to bottom): {STAVES}
PAGE FACTS (checked for the whole page; use them): {FACTS}
{GLOSSARY}
Output file: {OUT}
FORBIDDEN: do not open any reference*, *.krn, *.xml, *.parquet or *.jsonl file, or other reading files.
{TOOLS}
Sheets (view ALL in ONE turn with Read): {SHEETS}
One tile per bar segment, cut at the checked bar lines; every staff of the system is in the tile (staff letters at the left). Dotted lines are a pitch grid labelled for each staff's clef at the system start; green dotted ledger positions were measured on the print, red ones are extrapolated. If a clef changes, ignore the labels there and count lines.
IMAGE ALLOWANCE: about {IMAGES} images in total (the sheets count). Spend zooms on the hard spots: ledger notes, grace notes, accidentals, dense beams, chords, tuplets; use zoom {ZOOM} or more for small symbols.

STEPS: 1 read all sheets; 2 write the file (write it early and update it, so nothing is lost if you run out of turns); 3 run check; 4 zoom (one command, several bars) on every bar that fails the check, every note on or beyond the 2nd ledger line, and every bar you doubt; count ledger lines one by one against the measured (green) positions; fix; 5 check again, finish. Budget about {TURNS} turns.

{FORMAT}

RULES: never delete or invent notes or rests; a voice that does not sum means look again (dots, beams, flags, tuplets, rests, a second voice), never pad; if it still does not sum, write what is printed and comment conf=L unresolved-sum. Read every bar from its glyphs, not from musical style or neighbouring bars. Count ovals, not ledger lines: a ledger line between two chord heads is not a head. 8va: every note under the dotted line is written an octave higher than printed.

FINAL MESSAGE: at most 30 words: bars, bars still conf=L, number of doubts.
