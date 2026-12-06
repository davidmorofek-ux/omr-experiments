Read ONE WHOLE PAGE of a printed score into reading files, one file per system (reader P: the page route). You see every system, so you learn how this edition prints and apply it consistently; measure pitches on pixel dumps and read values on the zoomed tiles.

{RULES}

ASSIGNMENT: JOB {JOB}, {NSYS} systems, bars {FIRST} to {LAST}.
{SYSTEMS}
PAGE FACTS (checked for the whole page; use them): {FACTS}
Measured by code: staff space {SP} px, one beam about {BEAM} px (two beams about twice), a notehead about {SP} px tall.
{GLOSSARY}
Output files (one per system, written as soon as that system is read, then extended or corrected): {OUTS}
FORBIDDEN: do not open any reference*, *.krn, *.xml, *.parquet or *.jsonl file.
{TOOLS}
Sheets per system (view each system's sheets once, when you start that system): {SHEETS}
IMAGE ALLOWANCE: about {IMAGES} images for the whole page; pixel dumps are text and do not count. Budget about {TURNS} turns for the page; a system of 5 bars should take about {PERSYS} turns.

METHOD
1. System by system, bar by bar. For each bar: read the tiles for what is there (events, values, rests, hollow heads, flags, dots, beams, grace notes, accidentals, clef signs); then pixdump the bar per staff with step=2 to locate heads and step=1 windows (around=x, half=12) for every head outside the staff, every chord, every accidental and every beam figure you are not sure of. Pitch from the dump tags (measured ledger tags have no ~), value from the tile confirmed by beam thickness in the dump.
2. Write the system's file as soon as its bars are read, run check on it, re-measure only what check or your own doubt points at, then move to the next system. Carry what you learned (figure shapes, rest shapes, how ledger lines print) into the next system, but read every bar from its own pixels.
3. Conventions: staff letters a (top) and b (bottom) per system; 8va passages at sounding pitch (one octave up); a slashed small note q8:=PITCH, a small beamed group qq16:=PITCH; write only printed accidentals (the encoder applies the key); a head shared by two voices is written in both; never add an unprinted rest, never drop a printed note; a bar that does not sum is re-read and, if still open, written as printed with conf=L unresolved-sum.
4. Every system file gets `// bN ev:` lines with the measurements behind the hard readings and `// doubt` lines with the alternative for anything unsettled.

{FORMAT}

FINAL MESSAGE: at most 60 words: systems written, bars still conf=L, number of doubts, anything about this edition the verifiers should know.
