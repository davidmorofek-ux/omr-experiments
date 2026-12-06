FILE FORMAT
key 3#          // as in PAGE FACTS (start of the page)
meter 4/4       // as in PAGE FACTS (add `hidden` if the page prints no time signature)
clef b G2 @12   // ONLY for a clef change exactly at the start of bar 12. A clef change INSIDE a bar is an inline token (below).
bar 9
  a: 8:=E5 8:=A4 4:=G5 q16:=E5 8.:=D5T 16:=C5 4:=D5
  b1: 2:=A4+=C6 4:=G4[ 4:=G4]
  b2: 4:=E4 4r 2:=D4
  // b9 conf=H
  // b9 ev: a: C6 head on the 2nd ledger above, ledger stroke through its centre (measured y 920); beam of the last group 6 px = two beams
  // doubt b9 b2 3: chosen D4 alt E4 why head touches the C4 ledger from above, half a step ambiguity
Staff letters a, b, c ... from the top staff of the system down. One voice per staff (`a:`) unless the staff has two independent rhythms at once; then `a1:` (stems up) and `a2:` (stems down), each voice summing to the bar (invisible rests `4ryy` where a second voice is silent; a head with stems up AND down belongs to both voices).
Event: duration `:` pitch(es). `4:=C5` quarter C5; `4.:=E4+=G4` dotted-quarter chord; `16r` rest; grace `q16:=D5` (slashed) or `qq16:=D5` (small unslashed notes); ties after the pitch `[` `]` `_` (per head in a chord: `=F4[+=A4`). Tuplets by kern number: triplet 8ths 12, triplet 16ths 24, sextuplet 16ths 24, quintuplet 16ths 20, triplet 32nds 48; a printed 6 over six notes: `{24:=C5 24:=D5 24:=E5 24:=F5 24:=G5 24:=A5}`.
Pitch: letter + PRINTED accidental only + octave (C4 = middle C): write `#`, `-` (flat) or `n` only when the sign is printed right before that note; the encoder applies the key and earlier signs in the bar. Treble: bottom line E4, top line F5. Bass: bottom line G2, top line A3.
Clef change inside a bar: `*clefG2` or `*clefF4` right BEFORE the first note or rest printed after the clef sign, in that staff's first voice line; read every later head of that staff in the new clef until the next sign.
A bar split over two systems: write its part under `bar N` in each system (the tile says which). A multi-bar rest of k bars: k bars of `a: 1r`.
Marks now: only `T` trill and `;` fermata after the pitch. Slurs, dynamics and other marks come in a later pass.
Comments after each bar block: `// bN conf=H|M|L reason`, then `// bN ev: ...` (the measurements behind every ledger note, beam figure, grace, accidental and chord of the bar), then one `// doubt bN <voice> <event number>: chosen X alt Y why ...` line per unsettled reading (event numbers count notes, chords and rests of that voice line, not clef or dynamic tokens).
