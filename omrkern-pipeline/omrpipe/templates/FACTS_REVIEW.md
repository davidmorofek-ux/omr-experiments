You review the page facts of ONE printed music page (job {JOB}). The bar-check agent wrote {FACTS_PATH}. Check it against the image and correct it where the print says otherwise. Do not transcribe notes.

{RULES}

FORBIDDEN: do not open any reference*, *.krn, *.xml, *.parquet or *.jsonl file, or other jobs' folders.
Images: {OVERVIEWS} (grey page-x ticks at the bottom).
{TOOLS}

Check, each with a zoom:
1. Key signature at the start of every system and after every double bar: count the sharps or flats one by one on both staves.
2. Meter: if no time signature is printed, find the clearest bar (no grace notes, no tuplets) and add up its note values in each staff; the meter must fit that bar. Check two more bars.
3. Bar lines of every system: for each listed x, confirm a bar line is there (not a stem); look for missed ones; zoom the right end of every system and decide whether a bar line is printed there ("continues" true only if none is printed).
4. Clef changes inside systems: zoom each and name the clef shape (treble G2, bass F4, alto C3, tenor C4).
5. Tuplets: list beats where three equal notes sit under one beam with no printed 3.
Edit the facts file in place (keep its format). Then run relayout and report its output.
FINAL MESSAGE: at most 60 words: what you changed and why, anything still doubtful.
