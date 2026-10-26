Verify and correct the reading of ONE system of a printed score.

JOB {JOB}, SYSTEM {S} ({INFO}). STAVES: {STAVES}
FORBIDDEN: do not open /mnt, /home/claude/pq_ref, any reference*, *.krn, *.xml, *.jsonl file, or reading files of other systems.
File to correct (edit in place): {FILE_A} (reading A). An independent second reading: {FILE_B} (reading B). Neither is presumed right.
View in ONE turn: the compare image {COMPARE} (TOP = scan, BOTTOM = rendering of reading A, same bars; ignore spacing) and the sheets {SHEETS}
Zoom: `python3 /home/claude/omr/tiles.py {JOB} {S} 2,3 {ZOOM}`. Check: `python3 /home/claude/omr/check.py {JOB} {S} {FILE_A}`. Re-render after editing: `python3 /home/claude/omr/render.py {JOB} sys {S}` (prints the new compare image path; view it once).
{NOTE}
DISAGREEMENTS between A and B (key accidentals ignored):
{DIS}

TASK
0. Clef changes inside a bar must be inline tokens (`*clefG2` right before the first note after the printed clef sign, see the reading format); check every small clef sign in the scan has its token and the notes after it are read in that clef.
1. Settle EVERY disagreement from the image at zoom: beams one by one (1 = 8th, 2 = 16th, 3 = 32nd), dots, line vs space for each head, ledger lines, accidental signs, rests, grace notes, voices, tuplets.
2. Compare the rendering with the scan bar by bar for anything else that differs. Ghost notes: for every chord with heads outside the staff, zoom and count the black ovals; a ledger line between two heads is not a head, delete a middle note that has no oval (this is the one case where you remove a written note). 8va: every note under the whole dotted line is one octave higher than printed; check the line's start and end and look for an "8" near the top edge of the tiles.
3. Edit reading A in place (same format). Never invent or delete printed notes; never pad. A head that belongs to two voices (one head with stems up and down, or a chord held in a lower voice under moving notes) is written in BOTH voices: it is not a duplicate, never remove it. Remove a note only if the scan shows no head there at all. Six tuplet notes under a printed 6 go in braces `{...}`; three under a printed 3 need none. A printed 3 (or 6) over a group ALWAYS means a tuplet: never write those notes as plain eighths or quarters. Count the group including any rest under the bracket: two notes plus a rest under a 3 spanning two beats are 6 6 6r; spanning one beat, 12 12 12r. If a bar still does not sum, keep what is printed and tag conf=L unresolved-sum.
4. Check, re-render, view once, finish.

FINAL MESSAGE: at most 30 words: bars changed and why, bars still conf=L.
