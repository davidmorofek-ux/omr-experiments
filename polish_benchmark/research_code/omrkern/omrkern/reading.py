"""Parser for the reading file (what the reader decides; pitches come from the layout).

Format (one statement per line, '//' starts a comment):

    key 1#                 key signature: count + '#' or '-' (or 0); "key 2# @9" = key change from bar 9
    meter 2/4 @12          meter change from bar 12
    meter 6/8              time signature (for bar-length checks and beams); "meter 3/4 hidden" when the page
                           does not print it (no *M line is written)
    clef a G2              clef of staff a (top staff); b is the next staff down
    clef b G2 @12          clef change from bar 12 on (use @12:450 for a change at x=450 inside bar 12)
    ignore 4a2 4a3 // beam detections that are not notes
    barline 11 =:|!|:      override the bar line written after bar 11
    bar 2                  start of a bar
      b: 8:2b1 8:2b2 ...   one voice on staff b
      a1: 8:2a1 4:2a2[     first voice on staff a
      a2: 4.ryy 4.:2a5     second voice on staff a

Event tokens:
    8:2a1          eighth note on detected head 2a1
    4.:3a1+3a2     dotted quarter chord
    16r 8ryy       rest, invisible rest
    12:5a1         triplet eighth (kern duration numbers)
    q8:5a2         grace note with a slash (acciaccatura); qq16:5a2 = unslashed grace (group)
    8:2a1[  ]  _   tie start, tie end, tie middle (after the heads)
    8:=C#4         a note the detector missed, with its pitch (flagged for review)
    8:10b1=D2      a detected head whose step was measured wrong: keep its position, correct the pitch
    8:2a1!n        accidental printed but not detected (n, #, -, ##, --) or !0 = no sign

Markings (after the heads, in any order; a chord gets them on every note, beams on the last note):
    (8:2a1  8:2a3)  slur start / slur end (several parentheses allowed)
    8:2a1'          staccato        8:2a1`  staccatissimo   8:2a1^  accent      8:2a1~  tenuto
    8:2a1z          sforzando       8:2a1;  fermata         8:2a1:  arpeggio
    8:2a1T / t      trill (whole / half step)       8:2a1M / m  mordent        8:2a1W / w  inverted mordent
    8:2a1S          turn
    8:2a1L ... J    explicit beam start / end (if a voice of a bar has any, automatic beaming is off there)
    8:2a1K / k      explicit partial beam (forward / backward)

Statements for the full profile (dropped in the polish-scores profile, which does not encode them):
    dyn 5a1 p       dynamic (p pp f mf sf fp ...) at the onset of the event holding head 5a1, below its staff
    dyn 5a1 <       hairpin: < crescendo start, > decrescendo start, [ crescendo end, ] decrescendo end
    ped 5b1         pedal down at the event holding 5b1;  pedoff 6b3  pedal up
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction


@dataclass
class Event:
    dur: Fraction           # 0 for grace notes
    dur_text: str           # kern duration text, e.g. "8", "4.", "12"
    rest: bool = False
    invisible: bool = False
    grace: bool = False
    grace_mark: str = ""     # "q" slashed single grace, "qq" unslashed grace group (polish-scores)
    heads: list = field(default_factory=list)       # list of (head_id or None, manual_pitch or None, acc_override)
    tie: str = ""           # "[", "]", "_" or ""
    slur_open: int = 0
    slur_close: int = 0
    artic: str = ""         # articulation / ornament characters
    beam: str = ""          # explicit beam characters (L J K k)
    clef: str = ""          # inline clef change before this event: "*clefG2 8:=E4"
    head_ties: list = field(default_factory=list)  # per-head tie inside a chord: "=F4[+=A4" ties only F4
    group: str = ""         # "{" / "}": forced beam group start / end (e.g. a printed 6 over six notes)
    dyn: list = field(default_factory=list)    # inline dynamics before this event: p, f, rf, cresc. ...
    text: list = field(default_factory=list)   # inline words before this event: dol., ten. ...
    raw: str = ""


@dataclass
class Reading:
    key_count: int = 0
    key_type: str = ""
    meter: tuple | None = None
    meter_hidden: bool = False
    clefs: dict = field(default_factory=dict)        # staff letter -> list of (bar, x or None, clef)
    ignore: dict = field(default_factory=dict)       # head id -> reason
    barlines: dict = field(default_factory=dict)     # bar -> kern bar-line token
    bars: dict = field(default_factory=dict)         # bar -> {staff letter -> [ [Event...] per voice ]}
    voice_names: dict = field(default_factory=dict)  # bar -> {staff -> [names]}
    dynamics: list = field(default_factory=list)     # (head_id, text)
    pedals: list = field(default_factory=list)       # (head_id, "*ped" or "*Xped")
    errors: list = field(default_factory=list)
    key_changes: list = field(default_factory=list)     # (bar, count, type)
    meter_changes: list = field(default_factory=list)   # (bar, (n, d))


def kern_dur(text: str) -> Fraction:
    m = re.fullmatch(r"(\d+)(\.*)", text)
    if not m:
        raise ValueError(f"bad duration {text!r}")
    n, dots = int(m.group(1)), len(m.group(2))
    base = Fraction(4, n) if n else Fraction(8)   # quarter = 1; "0" = breve
    total, add = base, base
    for _ in range(dots):
        add /= 2
        total += add
    return total


_HEAD = r"(?:\d+[a-d]\d+)?(?:=[A-G](?:#{1,2}|-{1,2}|n)?-?\d)?(?:!(?:##|--|[n#\-0]))?[\[\]_]?"
TOKEN = re.compile(r"^(?P<open>\(*)(?P<grace>qq?)?(?P<dur>\d+\.*)(?:(?P<rest>r(?:yy)?)|:(?P<heads>" + _HEAD +
                   r"(?:\+" + _HEAD + r")*))(?P<flags>[\[\]_)'`^~z;:TtMmWwSLJKk]*)$")
ARTIC = "'`^~z;:TtMmWwS"


def parse_event(tok: str) -> Event:
    m = TOKEN.match(tok)
    if not m:
        raise ValueError(f"cannot parse token {tok!r}")
    d = m.group("dur")
    grace = bool(m.group("grace"))
    fl = m.group("flags") or ""
    ties = [c for c in fl if c in "[]_"]
    if len(ties) > 1:
        raise ValueError(f"more than one tie mark in {tok!r}")
    ev = Event(grace_mark=(m.group("grace") or ""), dur=Fraction(0) if grace else kern_dur(d), dur_text=d,
               grace=grace, tie=ties[0] if ties else "", raw=tok, slur_open=len(m.group("open")),
               slur_close=fl.count(")"), artic="".join(c for c in fl if c in ARTIC),
               beam="".join(c for c in fl if c in "LJKk"))
    if m.group("rest"):
        ev.rest = True
        ev.invisible = m.group("rest") == "ryy"
        return ev
    for part in m.group("heads").split("+"):
        acc = None
        ht = ""
        if part and part[-1] in "[]_":
            part, ht = part[:-1], part[-1]
        ev.head_ties.append(ht)
        if "!" in part:
            part, acc = part.split("!", 1)
            acc = {"0": ""}.get(acc, acc)
            if acc not in ("", "n", "#", "-", "##", "--"):
                raise ValueError(f"bad accidental override in {tok!r}")
        if "=" in part:
            hid, pitch = part.split("=", 1)
            pm = re.fullmatch(r"([A-G])(#{1,2}|-{1,2}|n)?(-?\d)", pitch)
            if not pm:
                raise ValueError(f"bad pitch in {tok!r}")
            ev.heads.append((hid or None, (pm.group(1), pm.group(2) or "", int(pm.group(3))), acc))
        else:
            ev.heads.append((part, None, acc))
    return ev


def parse_reading(text: str) -> Reading:
    R = Reading()
    cur = None
    for ln_no, line in enumerate(text.splitlines(), 1):
        s = line.split("//", 1)[0].strip()
        if not s:
            continue
        try:
            w = s.split()
            if w[0] == "key":
                v = w[1]
                if v in ("0", "none", "C"):
                    kc, kt = 0, ""
                else:
                    m = re.fullmatch(r"(\d)([#-])", v)
                    if not m:
                        raise ValueError("key must look like 1#, 3- or 0")
                    kc, kt = int(m.group(1)), m.group(2)
                if len(w) > 2 and w[2].startswith("@"):
                    R.key_changes.append((int(w[2][1:]), kc, kt))
                else:
                    R.key_count, R.key_type = kc, kt
            elif w[0] == "meter" and len(w) > 2 and w[2].startswith("@"):
                a, b = w[1].split("/")
                R.meter_changes.append((int(w[2][1:]), (int(a), int(b))))
            elif w[0] == "meter":
                a, b = w[1].split("/")
                R.meter = (int(a), int(b))
                R.meter_hidden = len(w) > 2 and w[2] == "hidden"   # not printed on this page: no *M line
            elif w[0] == "clef":
                staff, clef = w[1], w[2]
                at_bar, at_x = 0, None
                if len(w) > 3 and w[3].startswith("@"):
                    spec = w[3][1:]
                    if ":" in spec:
                        at_bar, at_x = int(spec.split(":")[0]), float(spec.split(":")[1])
                    else:
                        at_bar = int(spec)
                R.clefs.setdefault(staff, []).append((at_bar, at_x, clef))
            elif w[0] == "ignore":
                for hid in w[1:]:
                    R.ignore[hid] = "ignored"
            elif w[0] == "dyn":
                R.dynamics.append((w[1], " ".join(w[2:])))
            elif w[0] in ("ped", "pedoff"):
                R.pedals.append((w[1], "*ped" if w[0] == "ped" else "*Xped"))
            elif w[0] == "barline":
                R.barlines[int(w[1])] = w[2]
            elif w[0] == "bar":
                cur = int(w[1])
                R.bars.setdefault(cur, {})
                R.voice_names.setdefault(cur, {})
            else:
                m = re.fullmatch(r"([a-p])(\d?):", w[0])
                if not m or cur is None:
                    raise ValueError(f"unknown statement {w[0]!r}")
                staff = m.group(1)
                evs, pd, pt, pc = [], [], [], ""
                for t in w[1:]:
                    if t == "|":
                        continue
                    mc = re.fullmatch(r"\*clef(G2|F4|C1|C2|C3|C4|G2_8vb|Gv2)", t)
                    if mc:
                        pc = {"Gv2": "G2_8vb"}.get(mc.group(1), mc.group(1))
                        continue
                    if t.startswith("<") and t.endswith(">"):
                        v = t[1:-1]
                        (pt if v.startswith('"') else pd).append(v.strip('"').replace("-", " ") if v.startswith('"') else v)
                        continue
                    g = ("{" if "{" in t else "") + ("}" if "}" in t else "")
                    ev = parse_event(t.replace("{", "").replace("}", ""))
                    ev.group, ev.dyn, ev.text = g, pd, pt
                    if pc:
                        ev.clef = pc
                        # also a clef entry ordered after any x position of this bar, so later bars start in it
                        R.clefs.setdefault(staff, []).append((cur, 1e6 + len(R.clefs.get(staff, [])), pc))
                    pd, pt, pc = [], [], ""
                    evs.append(ev)
                if pc:   # a clef token after the last event (courtesy clef at a system end): in force from the next bar
                    R.clefs.setdefault(staff, []).append((cur + 1, None, pc))
                R.bars[cur].setdefault(staff, []).append(evs)
                R.voice_names[cur].setdefault(staff, []).append(w[0][:-1])
        except Exception as e:  # keep going, report all problems at once
            R.errors.append(f"line {ln_no}: {e}")
    return R
