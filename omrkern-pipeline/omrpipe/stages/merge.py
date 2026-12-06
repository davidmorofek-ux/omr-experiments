"""merge: join the system readings into one reading, encode to **kern (+ **dynam), write flags and doubts.

    merge JOB [DIR=readA]

Bars split over two systems are joined voice by voice; k-bar rests expand; clefs per staff come from
the facts; key changes come from the checked facts (a reader's key line that disagrees is dropped).
"""
from __future__ import annotations

import copy
import json
import re
import sys
from fractions import Fraction as F

from omrpipe.lib import J, LET, facts, load, save_json
from omrkern.encode import encode, write_flags
from omrkern.reading import parse_reading


def rest_tokens(q):
    out = []; table = [(F(4), "1"), (F(3), "2."), (F(2), "2"), (F(3, 2), "4."), (F(1), "4"), (F(3, 4), "8."), (F(1, 2), "8"), (F(1, 4), "16"), (F(1, 8), "32"), (F(1, 16), "64")]
    for v, t in table:
        while q >= v:
            out.append(t + "ryy"); q -= v
    return out


def blocks(txt):
    head, bars, cur = [], {}, None
    for line in txt.split("\n"):
        s = line.split("//")[0].rstrip()
        if not s.strip():
            continue
        w = s.split()
        if w[0] == "bar":
            cur = int(w[1]); bars.setdefault(cur, []); continue
        if w[0] in ("key", "meter", "clef"):
            if "@" in s or w[0] == "clef":
                head.append((cur, s.strip()))
            continue
        if cur is not None:
            bars[cur].append(s.strip())
    return head, bars


def build(job, DIR="readA", systems=None):
    d, L, _ = load(job); fa = facts(job); systems = systems or [s["n"] for s in L["systems"]]
    nst = max(len(s["staves"]) for s in L["systems"])
    meter = fa.get("meter", "4/4"); mq = F(4 * int(meter.split("/")[0]), int(meter.split("/")[1]))
    out = [f"key {fa.get('key', '0')}", f"meter {meter}" + ("" if fa.get("meter_printed", True) else " hidden")]
    s1 = L["systems"][systems[0] - 1]; cur_clef = {}
    for i, c in enumerate(s1.get("clefs", [])):
        out.append(f"clef {LET[i]} {c}"); cur_clef[LET[i]] = c
    merged = {}; order = []; changes = []; cur_key = fa.get("key", "0")
    for S in systems:
        s = L["systems"][S - 1]; txt = open(d / DIR / f"s{S}.txt").read(); head, bars = blocks(txt)
        first = s["bars"][0]["n"]
        sk = ((fa.get("systems") or [{}] * 99)[S - 1].get("key") if fa.get("systems") else None)
        if sk and sk != cur_key:
            changes.append(f"key {sk} @{first}"); cur_key = sk
        for i, c in enumerate(s.get("clefs", [])):
            if cur_clef.get(LET[i]) != c and S != systems[0]:
                changes.append(f"clef {LET[i]} {c} @{first + (1 if s['bars'][0].get('cont_from_prev') else 0)}")
            cur_clef[LET[i]] = c
        for _, h in head:
            if h.split()[0] == "clef" and "@" not in h:
                continue
            if re.match(r"clef ([a-p]) (\S+) @(\d+):([\d.]+)", h):
                continue    # x-based mid-bar clefs are not supported; readers write inline *clef tokens
            changes.append(h)
            m = re.match(r"clef ([a-p]) (\S+)", h)
            if m:
                cur_clef[m.group(1)] = m.group(2)
        for b, vl in bars.items():
            if b in merged:
                merged[b].append(vl)
            else:
                merged[b] = [vl]; order.append(b)
    body = []
    for b in sorted(order):
        parts = merged[b]
        if len(parts) == 1:
            vl = list(parts[0])
            try:
                for i, v in enumerate(vl):
                    nm = v.split(":", 1)[0].strip(); st = nm[0]; sib = [x for x in vl if x.split(":", 1)[0].strip()[0] == st]
                    if len(sib) < 2:
                        continue
                    Rv = parse_reading("bar 1\n  " + v); evs = Rv.bars[1][st][0]; t = sum((e.dur for e in evs if not e.grace), F(0))
                    if 0 < t < mq:
                        vl[i] = v + " " + " ".join(rest_tokens(mq - t)) + "  // completed with invisible rests"
            except Exception:
                pass
            body.append(f"bar {b}"); body += ["  " + v for v in vl]; continue
        pv = []
        for vl in parts:
            dv = {}
            for v in vl:
                nm, rest = v.split(":", 1); nm = nm.strip(); dv[nm if len(nm) > 1 else nm + "1"] = rest.strip()
            R = parse_reading("bar 1\n" + "\n".join("  " + v for v in vl)); dur = F(0)
            for st, vs in R.bars.get(1, {}).items():
                for evs in vs:
                    dur = max(dur, sum((e.dur for e in evs if not e.grace), F(0)))
            pv.append((dv, dur))
        names = sorted({n for dv, _ in pv for n in dv})
        body.append(f"bar {b}  // joined from {len(parts)} systems")
        for nm in names:
            toks = []
            for dv, dur in pv:
                toks.append(dv.get(nm) or " ".join(rest_tokens(dur)))
            body.append(f"  {nm}: " + " ".join(toks))
    # slur hygiene per staff
    toks = [ln.split() for ln in body]; drop = []; open_at = {}
    for i, tl in enumerate(toks):
        m = re.match(r"([a-p])\d?:", tl[0]) if tl else None
        if not m:
            continue
        st = m.group(1)
        for k in range(1, len(tl)):
            t = tl[k]
            if t.startswith("<") or t.startswith("//"):
                continue
            if t.lstrip("{").startswith("("):
                if st in open_at:
                    drop.append((open_at[st], "("))
                open_at[st] = (i, k)
            if ")" in t:
                if st in open_at:
                    open_at.pop(st)
                else:
                    drop.append(((i, k), ")"))
    drop += [(v, "(") for v in open_at.values()]
    for (i, k), ch in drop:
        toks[i][k] = toks[i][k].replace(ch, "", 1)
    body = [("  " if re.match(r"[a-p]\d?:", tl[0]) else "") + " ".join(tl) if tl else "" for tl in toks]
    _fk = {}
    for _s in L["systems"]:
        _sk = ((fa.get("systems") or [{}] * 99)[_s["n"] - 1].get("key")) if fa.get("systems") else None
        for _b in _s["bars"]:
            _fk[_b["n"]] = _sk

    def _ok(h):
        mk = re.match(r"key (\S+) @(\d+)$", h)
        return not mk or _fk.get(int(mk.group(2))) in (None, mk.group(1))
    changes = [h for h in changes if _ok(h)]
    _k = fa.get("key", "0"); _kept = []
    for h in sorted(changes, key=lambda z: int(re.search(r"@(\d+)", z).group(1)) if re.search(r"@(\d+)", z) else 0):
        mk = re.match(r"key (\S+) @(\d+)$", h)
        if mk:
            if mk.group(1) == _k:
                continue
            _k = mk.group(1)
        _kept.append(h)
    reading = "\n".join(out + _kept + body) + "\n"
    E = copy.deepcopy(L); E["systems"] = [s for s in E["systems"] if s["n"] in systems]; seen = {}
    for s in E["systems"]:
        nb = []
        for b in s["bars"]:
            if b["n"] in seen:
                seen[b["n"]]["x1"] = b["x1"]; seen[b["n"]]["barline"] = b["barline"]; continue
            for k in range(b.get("rest_bars", 1)):
                bb = dict(b, n=b["n"] + k); nb.append(bb); seen[bb["n"]] = bb
        s["bars"] = nb
    E["systems"] = [s for s in E["systems"] if s["bars"]]
    for s in E["systems"]:
        while len(s["staves"]) < nst:
            s["staves"].append(copy.deepcopy(s["staves"][-1]))
    E["default_clefs"] = [cur_clef.get(LET[i], "G2") for i in range(nst)]
    E["default_clefs"] = [s1.get("clefs", ["G2"] * nst)[i] if i < len(s1.get("clefs", [])) else "G2" for i in range(nst)]
    return reading, E


def fix_trills(kern):
    SEM = dict(c=0, d=2, e=4, f=5, g=7, a=9, b=11); keyacc = {}; outk = []
    for ln in kern.split("\n"):
        if ln.startswith("*k["):
            keyacc = {m[0]: (1 if m[1] == "#" else -1) for m in re.findall(r"([a-g])([#-])", ln.split("\t")[0])}
        elif ln and ln[0] not in "*!=" and re.search(r"[Tt]", ln):
            def fix(m):
                tok = m.group(0); pm = re.search(r"([a-gA-G]+)(#+|-+|n)?", tok)
                if not pm:
                    return tok
                Lt = pm.group(1)[0].lower(); acc = pm.group(2) or ""
                a0 = len(acc) if acc.startswith("#") else (-len(acc) if acc.startswith("-") else (0 if acc == "n" else keyacc.get(Lt, 0)))
                nx = "cdefgab"[("cdefgab".index(Lt) + 1) % 7]; iv = (SEM[nx] + 12 * (Lt == "b") + keyacc.get(nx, 0)) - (SEM[Lt] + a0)
                return re.sub(r"[Tt]", "T" if iv == 2 else "t", tok, count=1)
            ln = "\t".join(re.sub(r"\S*[Tt]\S*", fix, c) if not c.startswith(("!", "*")) else c for c in ln.split("\t"))
        outk.append(ln)
    return "\n".join(outk)


def run(job, DIR="readA", profile="full"):
    d = J(job); reading, E = build(job, DIR)
    open(d / "reading.txt", "w").write(reading); save_json(d / "layout_enc.json", E)
    kern, Fl = encode(str(d / "layout_enc.json"), reading, convention=profile)
    kern = fix_trills(kern)
    open(d / "page.krn", "w").write(kern); write_flags(Fl, d / "page.flags.txt")
    errs = [f for f in Fl.items if f["level"] == "ERROR"]
    R = parse_reading(reading); fa = facts(job); m = R.meter or (4, 4); full = F(4 * m[0], m[1]); short = []
    for b in sorted(R.bars):
        for st, vs in R.bars[b].items():
            for vi, evs in enumerate(vs, 1):
                t = sum((e.dur for e in evs if not e.grace), F(0))
                if t != full:
                    short.append(f"{b}{st}{vi}:{float(t):g}")
    # doubts.json: every doubt line of the system readings (merge strips comments), with the bar's evidence
    doubts = []
    for s in json.load(open(d / "layout.json"))["systems"]:
        p = d / DIR / f"s{s['n']}.txt"
        if p.exists():
            Rs = parse_reading(open(p).read())
            doubts += [dict(dd, system=s["n"], evidence=Rs.evidence.get(dd["bar"], "")) for dd in Rs.doubts]
    save_json(d / "doubts.json", doubts)
    msg = (f"merged {len(R.bars)} bars -> {d / 'page.krn'}; encoder errors {len(errs)}" + (": " + "; ".join(e["msg"] for e in errs[:3]) if errs else "")
           + f"; voices not summing to the bar: {len(short)}" + (" (" + ", ".join(short[:12]) + ")" if short else "") + f"; doubts {len(doubts)}")
    return kern, Fl, msg


if __name__ == "__main__":
    print(run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "readA")[2])
