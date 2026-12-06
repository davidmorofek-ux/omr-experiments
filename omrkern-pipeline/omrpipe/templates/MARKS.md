Add the expression marks AND the beam grouping to ONE system of a printed score. The notes are already read and checked; your job is the marks.

{RULES}

JOB {JOB}, SYSTEM {S} ({INFO}). STAVES: {STAVES}
FORBIDDEN: do not open any reference*, *.krn, *.xml, *.parquet or *.jsonl file, or other systems' files.
File to edit in place: {FILE_A}
View in ONE turn: the compare image {COMPARE} (TOP = scan, BOTTOM = rendering of the file) and the sheets {SHEETS}
{TOOLS}
IMAGE ALLOWANCE: about {IMAGES} images. After editing run check, pitchcheck and render_sys, view the new compare image and compare arcs and beams with the scan bar by bar; fix and re-render until they match. Budget about {TURNS} turns.

NEIGHBOURING SYSTEMS (for arcs that cross the system break):
{EDGE}

WHAT TO ADD (only what is printed; a mark between two staves belongs to the staff it is closer to):
1. BEAMS (required for every staff and voice): `L` after the pitch of the FIRST note of every printed beam group and `J` after the LAST one, e.g. `16:=C5L 16:=D5 16:=E5 16:=F5J`. Follow the print exactly: a beam can join 2 notes or a whole bar, cross a beat, join a chord; a rest under a beam stays inside the group. A note with its own flag gets no letter. Grace notes need no letters. Never let one group continue into the next bar. Do not write K or k.
2. TIES vs SLURS. A TIE needs all three: the arc's two ends touch two heads of the SAME pitch, the second head is the very next note of that voice, and the arc is short and hugs the heads. Anything else is a SLUR. Write an arc ONLY where you see a printed curve with both ends visible. Never add a slur for phrasing you infer; hairpins, 8va dotted lines, pedal brackets, tuplet brackets and beams are not slurs. Tie: `[` after the first pitch, `]` after the second (`_` for both); in a chord tie every head that has its own arc: `4:=F3[+=A3+=C4` then `8:=F3]`. Slur: `(` right BEFORE the first event and `)` right after the last: `(16:=C5 16:=D5 16:=E5)`. At the system break: an arc running off the right edge opens here and closes in the next system; an arc arriving from the left edge closes here (use NEIGHBOURING SYSTEMS: same pitch as the first note there means a tie). Count arcs per bar in scan and rendering: they must match one to one.
3. Dynamics and words: a separate word right BEFORE the event it stands under, in that staff's voice line: `<p>` `<pp>` `<f>` `<ff>` `<mf>` `<rf>` `<sf>` `<fp>` `<cresc.>` `<dim.>`; other words quoted, hyphen for a space: `<"dol.">` `<"a-tempo">`.
4. Articulation and ornaments after the pitch: `'` staccato, `^` accent, `~` tenuto, `;` fermata, `z` sforzando sign, `:` arpeggio (once at the end of the chord token). Ornaments: trill `T`/`t`, mordent `M`/`m`, inverted mordent `W`/`w` (whole or half step = distance to the next note above in the key and accidentals in force).
5. Tuplets: every printed 3 must have its three notes as tuplets (16ths -> 24, 8ths -> 12, 32nds -> 48); every printed 6 over six notes must be tuplets.

DO NOT change pitches, accidentals, note values (except tuplet numbers as in 5) or rests; pitchcheck must report "unchanged". Keep the `// bN` comment lines.

FINAL MESSAGE: at most 30 words: counts of beam groups, slurs, ties, dynamics/words added, anything unsure.
