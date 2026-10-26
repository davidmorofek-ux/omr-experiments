Add the expression marks AND the beam grouping to ONE system of a printed score. The notes are already read and checked; your job is the marks.

JOB {JOB}, SYSTEM {S} ({INFO}). STAVES: {STAVES}
FORBIDDEN: do not open /mnt, /home/claude/pq_ref, any reference*, *.krn, *.xml, *.jsonl file, or other systems' files.
File to edit in place: {FILE_A}
View in ONE turn: the compare image {COMPARE} (TOP = scan, BOTTOM = rendering of the file) and the sheets {SHEETS}
Zoom: `python3 /home/claude/omr/tiles.py {JOB} {S} 2,3 {ZOOM}` (zoom every bar with arcs or beams you are not sure of).
After editing run in ONE command: `python3 /home/claude/omr/check.py {JOB} {S} {FILE_A}; python3 /home/claude/omr/pitchcheck.py {JOB} {S}; python3 /home/claude/omr/render.py {JOB} sys {S}` then view the new compare image and compare arcs and beams with the scan bar by bar; fix and re-render until they match.

NEIGHBOURING SYSTEMS (for arcs that cross the system break):
{EDGE}

WHAT TO ADD (only what is printed; a mark between two staves belongs to the staff it is closer to; marks at the very top or bottom edge of the crop usually belong to the neighbouring system):
1. BEAMS (required for every staff and voice): write `L` after the pitch of the FIRST note of every printed beam group and `J` after the LAST one, e.g. `16:=C5L 16:=D5 16:=E5 16:=F5J`. Follow the print exactly: a beam can join 2 notes or a whole bar, it can cross a beat, it can join a chord, and a rest under a beam stays inside the group. A note with its own flag (no beam) gets no letter. Grace notes need no letters. Never let one group continue into the next bar. Do not write K or k (partial beams are computed).
2. TIES vs SLURS. A TIE needs all three: (a) the arc's two ends touch two heads of the SAME pitch (same letter, octave and accidental), (b) the second head is the very next note of that voice (nothing in between), (c) the arc is short and hugs the heads. Anything else is a SLUR (different pitches, notes in between, or a long phrase arc). When unsure, it is a slur. Write an arc ONLY where you see a printed curve: both of its ends must be visible and must sit over/under the notes you attach it to. A slur spanning several bars needs one unbroken printed curve over all of them (or a curve that runs off the system edge and continues on the next system). Never add a slur for phrasing you infer, and never take hairpins (< >), 8va dotted lines, pedal brackets, tuplet brackets or beams for slurs. If you cannot locate both ends, leave the arc out. A valid tie is written: `[` after the first pitch, `]` after the second (`_` for a note that is both). In a chord, tie EVERY head that has its own arc (often all of them), and only those: `4:=F3[+=A3+=C4` then `8:=F3]`. An arc over DIFFERENT pitches is a SLUR: `(` right BEFORE the first event and `)` right after the last, e.g. `(16:=C5 16:=D5 16:=E5)`. Slurs and ties often cross bar lines: open in one bar, close in the next.
   At the system break: an arc running off the right edge opens here (`(` or `[`) and closes in the next system; an arc arriving from the left edge closes here. Use NEIGHBOURING SYSTEMS above: if the arc leaves on the same pitch as the first note of that staff in the next system, it is a tie.
   Count the arcs in each bar of the scan and in the rendering: they must match one to one (start note and end note).
3. Dynamics and words: a separate word right BEFORE the event it stands under, in that staff's voice line: `<p>` `<pp>` `<f>` `<ff>` `<mf>` `<rf>` `<sf>` `<fp>` `<cresc.>` `<dim.>`; other words quoted, hyphen for a space: `<"dol.">` `<"ten.">` `<"sotto-voce">`.
4. Articulation and ornaments after the pitch: `'` staccato, `^` accent, `~` tenuto (a short horizontal dash above or below the head; look for it under every note of slurred triplets and chords), `;` fermata, `z` sforzando sign, `:` arpeggio (a vertical wavy line left of a chord: write `:` once at the end of the chord token, e.g. `4:=A3+=D4+=F#4:`; it is applied to every note of the chord). Ornaments: a "tr" sign is a trill `T` (whole step) / `t` (half step); a SHORT wavy sign with no "tr" (pralltriller) is a mordent `M` (whole step) / `m` (half step); the same sign crossed by a vertical line is `W` / `w`. Whole or half step = the distance to the next note above in the key and accidentals in force.
5. Tuplets: every printed 3 must have its three notes as tuplets (16ths -> 24, 8ths -> 12, 32nds -> 48); every printed 6 over six notes must be tuplets.

DO NOT change pitches, accidentals, note values (except tuplet numbers as in 5) or rests; pitchcheck must report "unchanged". Keep the `// bN conf=..` comments.

FINAL MESSAGE: at most 30 words: counts of beam groups, slurs, ties, dynamics/words added, anything unsure.
