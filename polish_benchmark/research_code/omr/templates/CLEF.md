Fix the CLEF CHANGES of ONE system of a printed piano score. The reading exists; your job is only the clefs.

JOB {JOB}, SYSTEM {S} ({INFO}). STAVES: {STAVES}
FORBIDDEN: do not open /mnt, /home/claude/pq_ref, any reference*, *.krn, *.xml, *.jsonl file, or other systems' files.
File to edit in place: {FILE_A}
View in ONE turn: the compare image {COMPARE} (TOP = scan, BOTTOM = rendering of the file) and the sheets {SHEETS}
Zoom: `python3 /home/claude/omr/tiles.py {JOB} {S} 2,3 {ZOOM}` (zoom every bar where a small clef sign is printed).

TASK
1. Find every clef sign printed INSIDE the system (small treble/bass clefs between notes, in either staff).
2. For each, write the inline token in that staff's (first) voice line right BEFORE the first note or rest printed after the sign: *clefG2 (treble), *clefF4 (bass), *clefC3, *clefC4. Example: `b: 16:=D#3L 16:=A2 8:=C4 *clefG2 4.:=A4+=D5 *clefF4 12:=A3L 12:=B3 12:=C4J`.
3. Delete any header line `clef X Y @BAR:x` that describes a change inside a bar (keep `clef X Y @BAR` only for a change exactly at a bar start).
4. Check the pitches written for the notes after each change: they must be read in the NEW clef. If a note was read in the old clef, correct its pitch (this is the only pitch change allowed). Do not change durations, rests or other notes.
5. Run `python3 /home/claude/omr/check.py {JOB} {S} {FILE_A}; python3 /home/claude/omr/render.py {JOB} sys {S}`, view the compare image: the rendering must show the clef changes at the same places as the scan and the same note heights.

FINAL MESSAGE: at most 30 words: clef tokens added (bar, staff, clef), pitches corrected.
