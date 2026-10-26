"""score: compare a predicted **kern with a reference **kern.

Note level, per bar and staff: notes are matched by (onset, pitch, duration) first, then
(onset, pitch), then (onset, letter+octave) for accidental errors, then by onset only for pitch
errors; notes found in the other staff of the same bar (cross-staff writing) count as representation.
Text level: CER / SER / LER on a normalised text (beams, slurs, ties, articulations, header lines,
bar numbers and invisible-rest markers removed) and on the raw text.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from fractions import Fraction

NAMES = "CDEFGAB"


def _dur(tok):
    m = re.search(r"(\d+)(\.*)", tok)
    if not m:
        return None
    n, dots = int(m.group(1)), len(m.group(2))
    base = Fraction(4, n) if n else Fraction(8)
    tot, add = base, base
    for _ in range(dots):
        add /= 2
        tot += add
    return tot


def _pitch(tok):
    m = re.search(r"([a-gA-G])\1*", tok)
    if not m:
        return None
    s = m.group(0)
    letter = s[0].upper()
    octv = 3 + len(s) if s[0].islower() else 4 - len(s)
    rest = tok[m.end():]
    acc = ""
    am = re.match(r"(##|--|#|-|n)", rest)
    if am:
        acc = am.group(1)
    return letter, octv, ("" if acc == "n" else acc)


def parse_kern(text: str):
    """-> list of bars; bar = {staff_index: {"notes": [(onset, pitch_str, dur, voice)], "len": {voice: dur}}}.
    Staff index 0 = first (leftmost) original spine."""
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("!")]
    spines = None    # list of (staff, voice_id)
    pos = None       # per spine current onset
    bars = []
    cur = defaultdict(lambda: {"notes": [], "len": defaultdict(Fraction), "marks": []})
    kinds = None
    vid = [0]

    def new_voice():
        vid[0] += 1
        return vid[0]

    def flush():
        if cur:
            bars.append({k: {"notes": v["notes"], "len": dict(v["len"]), "marks": v["marks"]} for k, v in cur.items()})
            cur.clear()

    for l in lines:
        f = l.split("\t")
        if spines is None:
            if f[0].startswith("**"):
                # staff index counts **kern spines only; other spines (e.g. **dynam) are tracked but ignored
                kinds, ki = [], 0
                for x in f:
                    kinds.append(ki if x == "**kern" else None)
                    ki += x == "**kern"
                spines = [(kinds[i], new_voice()) for i in range(len(f))]
                pos = [Fraction(0)] * len(f)
                continue
            spines = [(i, new_voice()) for i in range(len(f))]
            pos = [Fraction(0)] * len(f)
        if len(f) != len(spines):
            raise ValueError(f"spine count mismatch at line: {l}")
        if f[0].startswith("**"):
            continue
        if l.startswith("*"):
            ns, np_ = [], []
            k = 0
            while k < len(f):
                t = f[k]
                if t == "*^":
                    ns += [spines[k], (spines[k][0], new_voice())]
                    np_ += [pos[k], pos[k]]
                    k += 1
                elif t == "*v":
                    j = k
                    while j < len(f) and f[j] == "*v":
                        j += 1
                    ns.append(spines[k])
                    np_.append(max(pos[k:j]))
                    k = j
                elif t == "*-":
                    k += 1
                else:
                    ns.append(spines[k])
                    np_.append(pos[k])
                    k += 1
            spines, pos = ns, np_
            continue
        if f[0].startswith("="):
            flush()
            pos = [Fraction(0)] * len(spines)
            continue
        for k, t in enumerate(f):
            if t == "." or spines[k][0] is None:
                continue
            d = None
            subs = t.split(" ")
            for si, sub in enumerate(subs):
                dd = _dur(sub)
                if "q" in sub:
                    dd = Fraction(0)
                if dd is None:
                    continue
                d = dd if d is None else d
                if "r" in sub:
                    continue
                p = _pitch(sub)
                if p:
                    letter, octv, acc = p
                    cur[spines[k][0]]["notes"].append((pos[k], f"{letter}{acc}{octv}", dd, spines[k][1]))
                    fl = _flags(sub, beams=(si == len(subs) - 1))
                    cur[spines[k][0]]["marks"].append((pos[k], f"{letter}{acc}{octv}", fl))
            if d is not None:
                pos[k] += d
                st, v = spines[k]
                cur[st]["len"][v] = pos[k]
    flush()
    return bars


MARK_CATS = {"slur": "()", "tie": "[]_", "beam": "LJ", "partial beam": "Kk", "articulation": "'`^~z",
             "ornament": "TtMmWwS", "fermata": ";", "arpeggio": ":", "grace": "q"}


def _flags(tok, beams=True):
    """Marking characters of one note token (pitch letters, accidentals and the duration removed)."""
    t = re.sub(r"^\d+\.*", "", tok)
    t = re.sub(r"([a-gA-G])\1*(##|--|#|-|n)?", "", t, count=1)
    if "qq" in t:
        t = t.replace("qq", "Q")   # unslashed grace group, kept apart from q
    out = "".join(c for c in t if c in "()[]_LJKk'`^~zTtMmWwS;:qQ" and (beams or c not in "LJKk"))
    return out


def score_marks(pred_text, ref_text):
    """Per category precision / recall of markings on notes matched by bar, staff, onset and pitch."""
    P, R = parse_kern(pred_text), parse_kern(ref_text)
    cats = dict(MARK_CATS)
    cats["grace"] = "qQ"
    res = {c: Counter() for c in cats}
    diffs = []
    for i in range(min(len(P), len(R))):
        for staff in set(P[i]) | set(R[i]):
            pm = defaultdict(list)
            for on, p, fl in P[i].get(staff, {}).get("marks", []):
                pm[(on, p)].append(fl)
            rm = defaultdict(list)
            for on, p, fl in R[i].get(staff, {}).get("marks", []):
                rm[(on, p)].append(fl)
            for key in set(pm) & set(rm):
                for a, b in zip(pm[key], rm[key]):
                    for c, chars in cats.items():
                        ca = Counter(x for x in a if x in chars)
                        cb = Counter(x for x in b if x in chars)
                        res[c]["tp"] += sum((ca & cb).values())
                        res[c]["fp"] += sum((ca - cb).values())
                        res[c]["fn"] += sum((cb - ca).values())
                        if ca != cb:
                            diffs.append((i + 1, staff, c, key[1], str(key[0]), "".join(sorted(cb.elements())) or "-",
                                          "".join(sorted(ca.elements())) or "-"))
    out = {}
    for c, r in res.items():
        tp, fp, fn = r["tp"], r["fp"], r["fn"]
        if tp + fp + fn == 0:
            continue
        pr = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        out[c] = dict(ref=tp + fn, pred=tp + fp, correct=tp, precision=round(pr, 3), recall=round(rc, 3),
                      f1=round(2 * pr * rc / (pr + rc), 3) if pr + rc else 0.0)
    return out, diffs


def _dia(p):
    letter = p[0]
    octv = int(re.search(r"(\d+)$", p).group(1))
    return octv * 7 + NAMES.index(letter)


def score_notes(pred_text: str, ref_text: str):
    P, R = parse_kern(pred_text), parse_kern(ref_text)
    st = Counter()
    details = []
    nbar = max(len(P), len(R))
    st["bars_ref"], st["bars_pred"] = len(R), len(P)
    for i in range(nbar):
        pb = P[i] if i < len(P) else {}
        rb = R[i] if i < len(R) else {}
        left = {}
        for staff in sorted(set(pb) | set(rb)):
            def uniq(notes):
                c = Counter()
                for on, p, d, v in notes:
                    c[(on, p, d)] += 1
                return c
            pn = uniq(pb.get(staff, {}).get("notes", []))
            rn = uniq(rb.get(staff, {}).get("notes", []))
            st["ref"] += sum(rn.values())
            st["pred"] += sum(pn.values())
            ex = pn & rn
            st["exact"] += sum(ex.values())
            pn -= ex
            rn -= ex
            # same onset+pitch, other duration
            def match(key):
                nonlocal pn, rn
                pairs = []
                for r in list(rn.elements()):
                    for p_ in list(pn.elements()):
                        if key(p_, r):
                            pairs.append((p_, r))
                            pn[p_] -= 1
                            rn[r] -= 1
                            pn += Counter()
                            rn += Counter()
                            break
                return pairs
            for p_, r in match(lambda p_, r: p_[0] == r[0] and p_[1] == r[1]):
                st["dur_err"] += 1
                details.append((i + 1, staff, "duration", r[1], str(r[2]), str(p_[2])))
            for p_, r in match(lambda p_, r: p_[0] == r[0] and _dia(p_[1]) == _dia(r[1])):
                st["acc_err"] += 1
                if p_[2] != r[2]:
                    st["dur_err"] += 1
                details.append((i + 1, staff, "accidental", r[1], p_[1]))
            for p_, r in match(lambda p_, r: p_[0] == r[0]):
                st["pitch_err"] += 1
                if p_[2] != r[2]:
                    st["dur_err"] += 1
                details.append((i + 1, staff, f"pitch {_dia(p_[1]) - _dia(r[1]):+d} steps", r[1], p_[1]))
            left[staff] = (pn, rn)
        # cross-staff: same note in the other staff of this bar
        staffs = list(left)
        for a in staffs:
            for b in staffs:
                if a == b:
                    continue
                pa, _ = left[a]
                _, rb_ = left[b]
                both = pa & rb_
                if both:
                    st["cross_staff"] += sum(both.values())
                    for k in both.elements():
                        details.append((i + 1, a, "cross-staff (representation)", k[1], f"in staff {a} not {b}"))
                    left[a] = (pa - both, left[a][1])
                    left[b] = (left[b][0], rb_ - both)
        for staff, (pn, rn) in left.items():
            for k in rn.elements():
                st["missing"] += 1
                details.append((i + 1, staff, "missing", k[1], str(k[2])))
            for k in pn.elements():
                st["extra"] += 1
                details.append((i + 1, staff, "extra", k[1], str(k[2])))
        # bar length
        lp = max([max(v["len"].values(), default=0) for v in pb.values()], default=0)
        lr = max([max(v["len"].values(), default=0) for v in rb.values()], default=0)
        if lp != lr:
            st["bar_len_err"] += 1
            details.append((i + 1, None, "bar length", str(lr), str(lp)))
    ref = max(1, st["ref"])
    summary = dict(
        notes_ref=st["ref"], notes_pred=st["pred"],
        pitch_correct=round((st["exact"] + st["cross_staff"] + _same_pitch_dur_err(details)) / ref, 4),
        exact=round((st["exact"] + st["cross_staff"]) / ref, 4),
        accidental_errors=st["acc_err"], pitch_errors=st["pitch_err"], duration_errors=st["dur_err"],
        missing=st["missing"], extra=st["extra"], cross_staff=st["cross_staff"],
        bars_ref=st["bars_ref"], bars_pred=st["bars_pred"], bar_length_errors=st["bar_len_err"])
    return summary, details


def _same_pitch_dur_err(details):
    return sum(1 for d in details if d[2] == "duration")


# ---------------- text metrics ----------------
def _lev(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, y in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y))
        prev = cur
    return prev[-1]


def _ed(a, b):
    try:
        import editdistance
        return editdistance.eval(a, b)
    except ImportError:
        return _lev(a, b)


def normalise(lines):
    out = []
    for l in lines:
        if l.startswith("!") or l.startswith("**") or l.startswith("*-"):
            continue
        if re.match(r"^(\*M|\*k|\*clef|\*met)", l):
            continue
        f = []
        for c in l.split("\t"):
            if c.startswith("="):
                c = re.sub(r"^=\d+", "=", c)
                c = "=" if ":" not in c and "!" not in c else c
            elif not c.startswith("*") and c != ".":
                c = " ".join(re.sub(r"[LJKk()\[\]_;~^&{}'\"]", "", t) for t in c.split(" "))
                c = c.replace("yy", "")
            f.append(c)
        l = "\t".join(f)
        if re.fullmatch(r"[\*\t]+", l):
            continue
        out.append(l)
    return out


def _toks(lines):
    t = []
    for l in lines:
        for i, c in enumerate(l.split("\t")):
            if i:
                t.append("<t>")
            for j, s in enumerate(c.split(" ")):
                if j:
                    t.append("<s>")
                t.append(s)
        t.append("<b>")
    return t


def text_rates(pred_text: str, ref_text: str):
    def strip(t):
        return [l for l in t.splitlines() if l.strip() and not l.startswith("**") and not set(l.split("\t")) <= {"*-"}]
    R0, P0 = strip(ref_text), strip(pred_text)

    def rates(R, P):
        rc, pc = "\n".join(R), "\n".join(P)
        return dict(CER=round(_ed(rc, pc) / max(1, len(rc)), 4), SER=round(_ed(_toks(R), _toks(P)) / max(1, len(_toks(R))), 4),
                    LER=round(_ed(R, P) / max(1, len(R)), 4))
    nr, np_ = normalise(R0), normalise(P0)
    return dict(raw=rates(R0, P0), normalised=rates(nr, np_),
                normalised_no_voice_ops=rates([l for l in nr if not l.startswith("*")],
                                              [l for l in np_ if not l.startswith("*")]))
