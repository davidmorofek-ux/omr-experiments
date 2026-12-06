"""recheck: targeted re-reads of doubtful events, by majority of k independent agents.

    recheck JOB prompts [K=3] [--bars 3,14]   -> prompts/recheck_bN_rK.md, recheck/spots.json
    recheck JOB resolve [MIN_AGREE=2]         -> applies majority answers to readA, recheck/resolve_log.md

Events checked: every doubt (as a two-choice question: chosen vs alternative), and in the open bars
(risk.json) every ledger note, grace note, accidental and chord of 3+. Answers are JSON files
recheck/bN_rK.json. A majority never deletes an event; a majority of "no head" is only logged.
"""
from __future__ import annotations

import collections
import glob
import json
import os
import re
import sys

from omrpipe.lib import J, facts, load, save_json
from omrpipe.stages import check
from omrpipe.templates import render_template
from omrkern.reading import TOKEN, parse_event

PR = re.compile(r"^([A-G])(#{1,2}|-{1,2}|n)?(-?\d)$")


def events_of(line):
    nm, rest = line.split(":", 1); toks = rest.split(); out = []
    for t in toks:
        if t.startswith("*clef") or t.startswith("<"):
            continue
        try:
            e = parse_event(t.replace("{", "").replace("}", ""))
        except Exception:
            continue
        out.append((e, t))
    return nm.strip(), out


def spots(job, bars=None, DIR="readA"):
    d, L, _ = load(job); risk = json.load(open(d / "risk.json")) if (d / "risk.json").exists() else {}
    want = set(bars) if bars else {int(b) for b, r in risk.items() if r.get("open")}
    out = {}
    for s in L["systems"]:
        S = s["n"]; p = d / DIR / f"s{S}.txt"
        if not p.exists():
            continue
        rep = check.analyse(job, S, str(p)); txt = open(p).read(); bar = None
        for line in txt.split("\n"):
            ln = line.split("//")[0].rstrip()
            if not ln.strip():
                continue
            w = ln.split()
            if w[0] == "bar":
                bar = int(w[1]); continue
            if bar is None or not re.fullmatch(r"[a-p]\d?:", w[0]):
                continue
            nm, evs = events_of(ln.strip())
            for n_, (e, t) in enumerate(evs, 1):
                if e.rest:
                    continue
                ps = [f"{m[0]}{m[1]}{m[2]}" for _, m, _ in e.heads if m]
                why = []
                for dd in rep["doubts"]:
                    if dd["bar"] == bar and dd["staff"] == nm and dd["event"] == n_:
                        why.append(f"doubt: chosen {dd['chosen']}, alternative {dd['alt']}" + (f" ({dd['why']})" if dd["why"] else ""))
                if bar in want:
                    tags = [h for h in rep["hard"].get(bar, []) if h.startswith(f"{nm}:{n_} ")]
                    why += [h.split(" ", 1)[1] for h in tags if not h.startswith("doubt")]
                if why:
                    out.setdefault(bar, dict(system=S, events=[]))["events"].append(dict(id=f"b{bar}:{nm}:{n_}", voice=nm, n=n_, token=t, heads=ps, why="; ".join(why)))
        for b in s["bars"]:
            if b["n"] in out:
                out[b["n"]]["x"] = [int(b["x0"]), int(b["x1"])]
    return out


def prompts(job, K=3, bars=None, rules=""):
    d, L, _ = load(job); sp_ = spots(job, bars); os.makedirs(d / "recheck", exist_ok=True); os.makedirs(d / "prompts", exist_ok=True)
    save_json(d / "recheck" / "spots.json", sp_); fa = facts(job) or {}; out = []
    for bar, spd in sorted(sp_.items()):
        S = spd["system"]; xa, xb = spd.get("x", [0, 0])
        lst = "\n".join(f"- {e['id']}: voice {e['voice']}, event {e['n']} of that voice line (current token `{e['token']}`); why: {e['why']}" for e in spd["events"])
        blk = open(d / "readA" / f"s{S}.txt").read(); m = re.search(rf"(?ms)^\s*bar\s+{bar}\b.*?(?=^\s*bar\s+\d+|\Z)", blk); blk = m.group(0).strip() if m else ""
        for k in range(1, K + 1):
            p = d / "prompts" / f"recheck_b{bar}_r{k}.md"
            p.write_text(render_template("RECHECK", JOB=job, S=S, BAR=bar, TOOLNAMES=["grid", "pixdump"], XA=max(0, xa - 30), XB=xb + 30, EVENTS=lst, BLOCK=blk,
                                         FACTS=f"key {fa.get('key')} (see the bar's system for key changes), meter {fa.get('meter')}",
                                         OUT=str(d / "recheck" / f"b{bar}_r{k}.json"), RULES=rules))
            out.append(str(p))
    return sp_, out


def retoken(tok, heads):
    br0 = "{" if tok.startswith("{") else ""; br1 = "}" if tok.endswith("}") else ""; t = tok.strip("{}")
    m = TOKEN.match(t); old = m.group("heads").split("+"); ties = [h[-1] if h and h[-1] in "[]_" else "" for h in old]
    if len(set(ties)) == 1:
        ties = [ties[0]] * len(heads)
    elif len(ties) != len(heads):
        ties = [""] * len(heads)
    hs = "+".join(f"={p}{tt}" for p, tt in zip(heads, ties))
    return br0 + (m.group("open") or "") + (m.group("grace") or "") + m.group("dur") + ":" + hs + (m.group("flags") or "") + br1


def resolve(job, NEED=2):
    d = J(job); sp_ = json.load(open(d / "recheck" / "spots.json")); fa = facts(job) or {}; log = []; changes = 0

    def keyset(S):
        k = ((fa.get("systems") or [{}] * 99)[S - 1].get("key") or fa.get("key") or "0")
        n = int(k[:-1]) if k[:-1].isdigit() else 0; t = k[-1] if n else ""
        return {c: t for c in ("BEADGCF" if t == "-" else "FCGDAEB")[:n]}

    def norm(hs, S):
        if not hs:
            return None
        ks = keyset(S); out = []
        for p in hs:
            m = PR.match(p)
            if not m:
                out.append((99, 0, p)); continue
            Lt, a, o = m.group(1), m.group(2) or "", int(m.group(3))
            if a and ks.get(Lt) == a:
                a = ""
            out.append((o, "CDEFGAB".index(Lt), f"{Lt}{a}{o}"))
        return tuple(x[2] for x in sorted(out))
    for bar, spd in sorted(sp_.items(), key=lambda z: int(z[0])):
        S = spd["system"]; answers = []
        for f in sorted(glob.glob(str(d / "recheck" / f"b{bar}_r*.json"))):
            try:
                answers.append({e["id"]: e.get("heads") for e in json.load(open(f))["events"]})
            except Exception as ex:
                log.append(f"- b{bar}: unreadable answer {os.path.basename(f)} ({ex})")
        path = d / "readA" / f"s{S}.txt"; lines = open(path).read().split("\n")
        for ev in spd["events"]:
            votes = collections.Counter(norm(a.get(ev["id"]), S) for a in answers if ev["id"] in a)
            raw = {}
            for a in answers:
                if a.get(ev["id"]):
                    raw.setdefault(norm(a[ev["id"]], S), a[ev["id"]])
            if not votes:
                log.append(f"- {ev['id']}: no answers"); continue
            best, n = votes.most_common(1)[0]; cur = norm(ev["heads"], S)
            if n < NEED:
                log.append(f"- {ev['id']}: no majority {dict(votes)}; kept {ev['token']}"); continue
            if best is None:
                log.append(f"- {ev['id']}: majority found no head; kept {ev['token']} (never delete)"); continue
            if best == cur:
                log.append(f"- {ev['id']}: confirmed {ev['token']} ({n}/{len(answers)})"); continue
            inbar = False; done = False
            for li, l in enumerate(lines):
                w = l.split("//")[0].split()
                if w and w[0] == "bar":
                    inbar = int(w[1]) == int(bar); continue
                if not inbar or not w or w[0] != ev["voice"] + ":":
                    continue
                code, _, com = l.partition("//"); ind = code[:len(code) - len(code.lstrip())]; toks = code.split()[1:]; k = 0
                for ti, t in enumerate(toks):
                    if t.startswith("*clef") or t.startswith("<"):
                        continue
                    k += 1
                    if k == ev["n"]:
                        new = retoken(t, raw.get(best, list(best))); toks[ti] = new
                        lines[li] = ind + w[0] + " " + " ".join(toks) + ((" //" + com) if com else "")
                        log.append(f"- {ev['id']}: {t} -> {new} (votes {n}/{len(answers)}: {dict(votes)})"); changes += 1; done = True
                        break
                break
            if not done:
                log.append(f"- {ev['id']}: could not locate the token; kept")
        open(path, "w").write("\n".join(lines))
    (d / "recheck" / "resolve_log.md").write_text("\n".join(log) + "\n")
    return changes, log


if __name__ == "__main__":
    job, cmd = sys.argv[1], sys.argv[2]
    if cmd == "prompts":
        K = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 3
        bars = [int(x) for x in sys.argv[sys.argv.index("--bars") + 1].split(",")] if "--bars" in sys.argv else None
        sp_, out = prompts(job, K, bars)
        print(f"{sum(len(v['events']) for v in sp_.values())} events in {len(sp_)} bars; {len(out)} prompts")
    else:
        ch, log = resolve(job, int(sys.argv[3]) if len(sys.argv) > 3 else 2)
        print(f"resolve: {ch} events changed by majority"); print("\n".join(l for l in log if "->" in l))
