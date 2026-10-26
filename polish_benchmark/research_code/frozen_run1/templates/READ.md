Read ONE system of a printed score from image tiles into a reading file. Work from the IMAGES ONLY.

ASSIGNMENT: JOB {JOB}, SYSTEM {S}. {INFO}
STAVES (top to bottom): {STAVES}
PAGE FACTS (checked for the whole page; use them): {FACTS}
Output file: {OUT}
FORBIDDEN: do not open /mnt, /home/claude/pq_ref, any reference*, *.krn, *.xml, *.jsonl file, or other reading files.

COMMANDS
- Sheets (view ALL in ONE turn with Read): {SHEETS}
  One tile per bar segment, cut at the checked bar lines; every staff of the system is in the tile (staff letters at the left). Dotted lines are a pitch grid labelled for each staff's clef at the start of the system; if a clef changes, ignore the labels there and count lines.
- Zoom: `python3 /home/claude/omr/tiles.py {JOB} {S} 2,3 {ZOOM}` re-cuts the listed segments (numbered 1.. within this system) larger.
- Check: `python3 /home/claude/omr/check.py {JOB} {S} FILE` checks the bar numbers and that every voice sums to the meter.

STEPS (about 6 turns): 1 read all sheets; 2 write the file; 3 run check; 4 zoom ONCE (one command) on every bar that fails the check, every note on or beyond the 2nd ledger line, and every bar you doubt (dense beams, accidentals, voices, chords, tuplets); count ledger lines one by one and re-derive pitches from the nearest staff line; fix; 5 check again, finish.

FILE FORMAT
key 3#          // as in PAGE FACTS (start of the page)
meter 4/4       // as in PAGE FACTS
clef b G2 @12   // ONLY for a clef change exactly at the start of bar 12 (before its first note). A clef change INSIDE a bar is NOT written here: see CLEF CHANGES.
key 2- @9       // ONLY if the key changes: new key from bar 9 (same for `meter 2/4 @12`)
bar 9
  a: 8:=E5 8:=A4 4:=G5 q16:=E5 8.:=D5T 16:=C5 4:=D5
  b1: 2:=A4+=C6 4:=G4[ 4:=G4]
  b2: 4:=E4 4r 2:=D4
Staff letters a, b, c ... from the top staff of the system down (a single-staff part uses only `a`). One voice per staff (`a:`) unless the staff has two independent rhythms at once; then `a1:` (stems up) and `a2:` (stems down), each voice summing to the bar (rests where it is silent; a head with stems up AND down belongs to both voices).
Event: duration `:` pitch(es). `4:=C5` quarter C5; `4.:=E4+=G4` dotted-quarter chord; `16r` rest; grace `q16:=D5` (slashed) or `qq16:=D5` (small notes); ties after the pitch `[` `]` `_`. Tuplets by kern number: n notes of value V in the time of m = V*n/m (triplet 8ths 12, triplet 16ths 24, sextuplet 16ths in a quarter 24, quintuplet 16ths 20, triplet 32nds 48). A printed 6 over six notes: wrap them in braces `{24:=C5 24:=D5 24:=E5 24:=F5 24:=G5 24:=A5}`. Use tuplets where a 3/6 is printed or the group needs it to fill its beat.
Pitch: letter + PRINTED accidental only + octave (C4 = middle C): write `#`, `-` (flat) or `n` only when the sign is printed right before that note; the converter applies the key and earlier signs in the bar. Treble: bottom line E4, top line F5. Bass: bottom line G2, top line A3. Alto (C3): bottom line F3, middle line C4. Count ledger lines carefully.
A bar split over two systems: in the first system write its first part under `bar N`, in the next system its second part under the same `bar N` (the tile says which). A multi-bar rest of k bars: k bars of `a: 1r` (one per bar number, the tiles number them).
Marks now: only `T` trill and `;` fermata after the pitch. Slurs, dynamics and other marks come in a later pass.
Comments: `// bN conf=H|M|L reason` after each bar block.

RULES: never delete or invent notes or rests; a voice that does not sum means look again (dots, beams, flags, tuplets, rests, a second voice), never pad; if it still does not sum, write what is printed and comment conf=L unresolved-sum. Read every bar from its glyphs, not from musical style or neighbouring bars. Print-specific signs: a sharp may look like an asterisk, a natural like two small boxes; an eighth rest is a hooked 7, a quarter rest a mirrored 7 or zigzag.

FINAL MESSAGE: at most 30 words: bars, bars still conf=L, anything undecided.

CHORDS OUTSIDE THE STAFF (ghost notes)
- A head is a filled black oval (or a hollow oval for half/whole notes) sitting ON or BETWEEN lines. A ledger line is a short thin horizontal line: it is NEVER a note by itself.
- Two chord heads above or below the staff with ledger lines between them: count the OVALS, not the lines. E.g. two heads with three ledger lines between them is a 2-note chord, not 3.
- Before writing any chord of 3+ notes that lies (partly) outside the staff, zoom it and count the ovals one by one; write a middle note only if an oval is visible there. A stem passing through ledger lines adds no heads.

8va / 8vb LINES
- An "8" (or "8va") with a dotted line: EVERY note under the whole dotted line, in that staff, is written one octave HIGHER than printed (sounding pitch, no *8va token), up to the end hook of the line. Check where the dotted line starts and ends (x) and raise all notes between, not only the top ones. "8vb"/"8" below the staff: one octave lower.
- The "8" sign can sit high above the staff, near the top edge of the tile: look at the top margin of every tile for it.

CLEF CHANGES INSIDE A BAR (common in piano music: a small clef sign between notes)
- Write the clef as a token in that staff's voice line, right BEFORE the first note or rest printed after the clef sign: `b: 16:=D#3L 16:=A2 8:=C4 *clefG2 4.:=A4+=D5+=F#5 *clefF4 12:=A3L 12:=B3 12:=C4J`. Tokens: *clefG2 (treble), *clefF4 (bass), *clefC3 (alto), *clefC4 (tenor).
- From that token on, read every head of that staff in the NEW clef (the tile's pitch grid labels still show the system's start clef: count lines yourself) until the next clef sign; the clef stays in force into the following bars and systems until another clef sign.
- A staff can change clef twice or more in one bar: write one token per sign, in order.
- In a staff with two voices, put the token in the first voice line only.
- Check: after a change to treble in the bass staff, the pitches you write must be higher (treble reading); if your pitches are the same as a bass reading would give, you forgot to switch.
