Read ONE system of a printed score into a reading file by MEASURING (reader B: the pixel route). Pitches come from pixel dumps and measured positions. Note VALUES (hollow or filled head, flags, dots, beam count) are decided on the zoomed tiles first and confirmed on the dump: in a worn print a dump alone shows hollow heads as filled and loses thin flags, so a dump-only reading comes out with wrong values.

{RULES}

ASSIGNMENT: JOB {JOB}, SYSTEM {S}. {INFO}
STAVES (top to bottom): {STAVES}
PAGE FACTS (checked for the whole page; use them): {FACTS}
Measured by code: staff space {SP} px, one beam about {BEAM} px (two beams about twice that), a notehead about {SP} px tall.
{GLOSSARY}
Output file: {OUT}
FORBIDDEN: do not open any reference*, *.krn, *.xml, *.parquet or *.jsonl file, or other reading files.
{TOOLS}
Sheets (view them all ONCE at the start; they are your source for note values, rests and the number of events per bar): {SHEETS}
For dense or faint bars re-cut them with tiles at zoom 8 before reading values.
IMAGE ALLOWANCE: about {IMAGES} images in total; this route reads pixel dumps (text), which do not count. Budget about {TURNS} turns.

METHOD, bar by bar
1. pixdump the whole bar for one staff (staff=a, then staff=b) with step=2 to locate every head and stem (page x from the ruler); then dump step=1 windows (around=x, half=12) only where a decision needs single pixels (ledger notes, beams, dots, accidentals, hollow heads). Dumps stay in your context: keep them narrow. Every row is tagged with its pitch where it is a staff line or a ledger position; tags without ~ are MEASURED ledger strokes, tags with ~ are extrapolated and may be half a step off.
2. For each head, left to right: find its rows and columns. A filled head is a block about {SP} px tall; a hollow head is a ring. ON a line: the line row runs through the middle of the block. IN a space: the block sits between two line rows. For heads outside the staff count the measured ledger strokes one by one; a stroke through the block centre means on that ledger, a block hanging just beyond the last stroke means the space beyond it. Write the pitch letter and octave from the tag.
3. Value: from the tile first (hollow or filled, flag, dot, beams), then confirm on the dump: a stem is a 1 to 2 px column; a beam is a band {BEAM} px thick (two beams about twice, stub = 16th hook); a dot right of the head sits in the head's space. Count beams by thickness. A chord that makes the bar come out short by a beat is a hollow (half) chord unless the tile shows it filled.
4. Accidentals: a sign immediately left of a head at its height (sharp: two verticals with two slanted bars; flat: one vertical with a belly; natural: two verticals offset with open corners). Also before grace notes.
5. Rests: hooks (one hook eighth, two hooks sixteenth), the quarter rest zigzag, in the middle of the staff.
6. Write the bar to the output file as soon as it is read (write the file after the first bar and extend it bar by bar, so nothing is lost if you run out of turns), run check at the end, re-dump only what the check or your own doubt points at (around=x of the head, half=12).
   Hollow heads: in a worn print a half-note head can look filled in a dump; a head with a lighter centre row or a ring of '+' is hollow (half or whole). A bar that sums short by exactly one beat on a chord usually has a hollow head read as filled.
   Grace notes are notes: every small head (about two thirds of normal size, often with a small accidental in front) is written as q8:=PITCH (or qq16 for a small beamed group) before the main note; never leave a grace group "not read".
7. Write `// bN ev:` with the pixel evidence of every ledger note, beam figure, grace, accidental and chord, and a `// doubt` line with the alternative for anything you could not settle.

{FORMAT}

RULES: never delete or invent notes or rests; a voice that does not sum means measure again (dots, beams, tuplets, grace notes, a second voice), never pad; if it still does not sum, write what is printed and comment conf=L unresolved-sum. Read every bar from its pixels, not from the previous bar or the harmony. 8va: every note under the dotted line is written an octave higher than printed.

FINAL MESSAGE: at most 30 words: bars, bars still conf=L, number of doubts.
