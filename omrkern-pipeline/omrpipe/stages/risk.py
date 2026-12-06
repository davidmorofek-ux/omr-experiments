"""risk: one score per bar from everything the code knows, so the controller can buy verification
where it is most likely needed. Writes jobs/JOB/risk.json.

    risk JOB [DIR=readA]

Score = 3 per reader disagreement on the bar + 3 per voice that does not sum + 2 per physical check
failed + 2 for conf=L + 1 per doubt + 0.5 per other hard spot + 1 if a key or clef change falls in
the bar. 'open' marks bars whose score is above the threshold given by the level.
"""
from __future__ import annotations

import json
import os
import sys

from omrpipe.lib import J, facts, load, save_json
from omrpipe.stages import check, diff, physcheck


def compute(job, DIR="readA", threshold=2.0):
    d, L, _ = load(job); fa = facts(job) or {}
    dis = {}
    if (d / "readB").exists() and DIR == "readA":
        dis, _ = diff.run(job)
    risk = {}
    for s in L["systems"]:
        S = s["n"]; p = d / DIR / f"s{S}.txt"
        if not p.exists():
            continue
        rep = check.analyse(job, S, str(p)); phys = physcheck.analyse(job, S, str(p))
        bars = sorted({b["n"] for b in s["bars"]} | set(rep["bars"]))
        for b in bars:
            r = dict(system=S, score=0.0, reasons=[])
            if b in dis.get(S, []):
                r["score"] += 3; r["reasons"].append("readers disagree")
            for s_ in rep["sums"]:
                if s_["bar"] == b:
                    r["score"] += 3; r["reasons"].append(f"voice {s_['staff']}{s_['voice']} sums to {s_['quarters']:g}")
            for f in phys:
                if f["bar"] == b:
                    r["score"] += 2; r["reasons"].append(f["msg"].split(": ", 1)[1])
            if rep["conf"].get(b) == "L":
                r["score"] += 2; r["reasons"].append("conf=L")
            for h in rep["hard"].get(b, []):
                if h.startswith("doubt"):
                    r["score"] += 1; r["reasons"].append(h)
                elif h != "conf=L":
                    r["score"] += 0.5; r["reasons"].append(h)
            if b in rep["missing"]:
                r["score"] += 5; r["reasons"].append("bar missing from the reading")
            sysf = (fa.get("systems") or [{}] * 99)[S - 1] if fa.get("systems") else {}
            if s["bars"] and b == s["bars"][0]["n"] and S > 1 and sysf.get("key") and sysf.get("key") != (fa.get("systems")[S - 2].get("key")):
                r["score"] += 1; r["reasons"].append("key change")
            r["open"] = r["score"] >= threshold
            risk[b] = r
    save_json(d / "risk.json", risk)
    return risk


def summary(risk):
    op = [b for b, r in risk.items() if r["open"]]
    return f"risk: {len(risk)} bars, {len(op)} open (score >= threshold): {sorted(op)}"


if __name__ == "__main__":
    print(summary(compute(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "readA")))
