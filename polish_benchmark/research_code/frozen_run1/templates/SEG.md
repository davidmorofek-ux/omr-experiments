Check the layout, bar lines and page facts of ONE printed music page. Do not transcribe notes.

JOB {JOB}. FORBIDDEN: do not open /mnt, /home/claude/pq_ref, /home/claude/omr/jobs/*/reference*, any *.krn *.xml *.musicxml *.jsonl file, or other jobs' files.

Inputs (view them all in ONE turn with Read): {OVERVIEWS}
Each strip is one system (S1, S2, ...; the label says how many staves the script grouped into it). Green numbered ticks mark vertical strokes a script found (bar line candidates, many are stems). Grey numbers at the bottom are page x coordinates; strips may be scaled, so read x from the grey ticks.
Zoom: `python3 /home/claude/omr/zoom.py {JOB} SYSTEM XA XB 2` prints a crop path with page x ticks every 20 px. Use it wherever you are unsure; several zooms per turn are fine.

TASKS
1. Systems and staves: is each strip exactly one system (staves played together, joined by a line or brace at the left edge)? A single-instrument part has one staff per system; piano has two (brace); a score has several. If the grouping is wrong, say so in "grouping_note" (e.g. "S3 is really two systems of 1 staff").
2. For every staff of every system: the clef (G2 treble, F4 bass, C3 alto, C4 tenor, G2-8 tenor-voice) and the instrument name if printed (else "").
3. Bar lines: a thin vertical line through all staves of the system (or through each staff when the score breaks bar lines between instrument groups). Decide every candidate; find missed ones with the zoom (a bar much wider than its neighbours usually hides one). NOT bar lines: stems, the left edge or brace, a double bar or repeat sign right after the clef/key/time signature with no notes before it. A bar line has notes or rests on both sides within the system, except at the right end. Count the line at the right end if printed. A double bar or repeat sign counts as one bar line (note its kind). If a system ends with NO bar line at the right end, its last bar continues on the next system: "continues": true (zoom on the right end before deciding). A small note with a tail after the last bar line at the right end is a guide note (custos), not a bar.
4. Page facts (given to every note reader as fixed facts, so be exact):
   - Key signature: zoom on the start of system 1 (and of any system where it may change) and COUNT the sharps or flats one by one, naming their lines/spaces (flats B E A D G C F, sharps F C G D A E B).
   - Meter: the printed time signature (C = 4/4, cut C = 2/2) and any change; if none printed, infer it and say "inferred".
   - Tuplets: groups with a printed 3 or 6, or unmarked groups of three in the time of two; say which systems and staves.
   - Clef changes inside a system (which system, staff and bar), repeats, multi-bar rests (a number over a thick bar), tempo words.

Write /home/claude/omr/jobs/{JOB}/facts.json:
{"key":"3#","meter":"4/4","meter_printed":true,"tuplets":"...","notes":"...","grouping_note":"",
 "systems":[{"system":1,"x0":null,"staves":[{"clef":"G2","name":""}],"key":"3#","barlines":[{"x":1149,"kind":"single"}],"continues":false,"multirest":[],"doubt":""}, ...]}
key format: count + "-" for flats or "#" for sharps, "0" for none. kinds: single, double, end, repeat_end, repeat_start, repeat_both. List bar lines left to right; never list the left edge. "multirest": for a multi-bar rest (a number k over a thick rest) give [{"segment":i,"count":k}], i = position of that bar within the system (1-based). "x0": the page x where the staff (clef) starts if the strip clearly cuts it off, else null.
Final message: at most 60 words (staves per system, clefs, key, meter, bar lines per system, tuplets, anything odd).
