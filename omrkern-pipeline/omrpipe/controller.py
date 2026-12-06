"""controller: runs one page at a level, spending agents where the risk is, and writes the manifest.

Stages: 0 prep, 1 bar check (+ facts review), 1b glossary, 2 readers, 3 checks + risk + verify + rechecks,
4 marks, 5 merge, 6 final check, merge, render. Every stage checkpoints in jobs/JOB/stages.json so a run
can resume with --from.
"""
from __future__ import annotations

import collections
import json
import os
import re
import shutil
import time
from pathlib import Path

import yaml

from omrpipe.lib import J, LET, facts, load, save_json, say
from omrpipe.runner import Runner
from omrpipe.stages import check, diff, merge, physcheck, pitchcheck, recheck, relayout, render, risk
from omrpipe.stages import prep as prep_stage
from omrpipe.templates import render_template
from omrpipe.tools import tiles

PKG = Path(__file__).resolve().parent
LEVELS = yaml.safe_load(open(PKG / "levels.yaml"))
MAIN_LEVELS = list(LEVELS["levels"])          # the dial shown to users; budget matching uses only these
if (PKG / "levels_experiments.yaml").exists():   # experiment presets, run only when named
    for _k, _v in (yaml.safe_load(open(PKG / "levels_experiments.yaml")) or {}).get("levels", {}).items():
        LEVELS["levels"].setdefault(_k, _v)


def _patch(txt, old, new, what):
    """Replace a known template sentence; fail loudly if the template changed, so a switch can never silently do nothing."""
    if old not in txt:
        raise RuntimeError(f"prompt switch '{what}': the expected template text was not found; update controller.py to match the template")
    return txt.replace(old, new)


def level_for_budget(budget):
    best = min(((k, LEVELS["levels"][k]) for k in MAIN_LEVELS), key=lambda kv: abs(kv[1]["budget_per_bar"] - budget))
    return best[0]


def _cm_key(model, cm):
    if model in cm:
        return model
    for k in cm:
        if k in model:
            return k
    return "opus"


class Page:
    def __init__(self, job, level="good", profile="full", runner_mode=None, parallel=20, notes=None, page_readers=None, reader_model=None, effort=None):
        self.job = job; self.d = J(job); self.level = level; self.profile = profile
        if level not in LEVELS["levels"]:
            raise SystemExit(f"unknown level {level}; levels: {', '.join(MAIN_LEVELS)} (experiments in levels_experiments.yaml)")
        import copy
        self.cfg = copy.deepcopy(LEVELS["levels"][level])
        for r in self.cfg.get("readers", []):     # --reader-model / --effort override every reader of the level
            if reader_model:
                r["model"] = reader_model
            if effort:
                r["effort"] = effort
        self.page_readers = page_readers or self.cfg.get("page_readers", 1)
        self.runner = Runner(job, runner_mode, parallel)
        if self.cfg.get("handbook") is False:
            os.environ["OMR_NO_RULES"] = "1"; say("handbook rules OFF for this run (level has handbook: false)")
        else:
            os.environ.pop("OMR_NO_RULES", None)
        self.notes = notes or {}
        self.d.mkdir(parents=True, exist_ok=True); (self.d / "prompts").mkdir(exist_ok=True)
        self.t0 = time.time(); self.stages_path = self.d / "stages.json"
        self.stages = json.load(open(self.stages_path)) if self.stages_path.exists() else []

    # ---------------------------------------------------------------- bookkeeping
    def stage(self, sid, status, summary):
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        st = next((s for s in self.stages if s["id"] == sid), None)
        if not st:
            st = dict(id=sid, start=now); self.stages.append(st)
        st.update(status=status, summary=summary, end=now)
        save_json(self.stages_path, self.stages); say(f"STAGE {sid}: {status}. {summary}")

    def predict(self):
        _, L, _ = load(self.job); nbars = sum(len(s["bars"]) for s in L["systems"]); nsys = len(L["systems"]); cm = LEVELS["cost_model"]
        agents = []
        c = self.cfg
        if c.get("facts_review"):
            agents.append(("facts review", c["facts_review"]))
        if c.get("glossary"):
            agents.append(("glossary", c["glossary"]))
        for r in c["readers"]:
            agents += [(f"reader {r['route']}", r)] * (1 if r["route"] == "P" else nsys)
        if c.get("verify"):
            agents += [("verify", c["verify"])] * (nsys if c["verify"]["scope"] == "all" else max(1, nsys // 2))
        agents += [("recheck", dict(model="sonnet", turns=6, images=1))] * (c.get("recheck_votes", 0) * max(1, nbars // 4))
        if c.get("marks"):
            agents += [("marks", c["marks"])] * nsys
        if c.get("final"):
            agents += [("final", c["final"])] * nsys
        use = cm.get("cap_use", 1.0); cmm = {k: v for k, v in cm.items() if isinstance(v, dict)}
        cost = sum(cmm[_cm_key(a["model"], cmm)]["per_turn"] * a["turns"] * use + cmm[_cm_key(a["model"], cmm)]["per_image"] * a.get("images", 0) for _, a in agents) + 0.3
        return dict(bars=nbars, systems=nsys, agents=len(agents) + 1, predicted_usd=round(cost, 2), budget_usd=round(nbars * c["budget_per_bar"], 2))

    def manifest(self, extra=None):
        recs = [json.loads(l) for l in open(self.d / "costs.jsonl")] if (self.d / "costs.jsonl").exists() else []
        by = collections.defaultdict(lambda: dict(agents=0, usd=0.0, turns=0, images=0))
        for r in recs:
            k = re.sub(r"_s\d+.*|_b\d+.*|\.md$", "", r["tag"]); by[k]["agents"] += 1; by[k]["usd"] += r["cost"] or 0
            by[k]["turns"] += r["turns"] or 0; by[k]["images"] += r.get("images") or 0
        m = dict(job=self.job, level=self.level, profile=self.profile, runner=self.runner.mode, minutes=round((time.time() - self.t0) / 60, 1),
                 agents=len(recs), actual_usd=round(sum(r["cost"] or 0 for r in recs), 2), by_stage={k: dict(v, usd=round(v["usd"], 2)) for k, v in by.items()},
                 stages=self.stages, generated=time.strftime("%Y-%m-%dT%H:%M:%S"))
        if (self.d / "prediction.json").exists():
            m["prediction"] = json.load(open(self.d / "prediction.json"))
        if extra:
            m.update(extra)
        save_json(self.d / "manifest.json", m); return m

    # ---------------------------------------------------------------- prompt helpers
    def common(self, S, a):
        d, L, _ = load(self.job); fa = facts(self.job) or {}; s = L["systems"][S - 1]
        info, sheets = tiles.make(self.job, S, "all")
        staves = "; ".join(f"{LET[i]} = {(s.get('names') or [''] * 9)[i] or 'staff ' + str(i + 1)} ({c} clef at the system start)" for i, c in enumerate(s.get("clefs", [])))
        FACTS = f"key {fa.get('key')}; meter {fa.get('meter')} ({'printed' if fa.get('meter_printed', True) else 'inferred, not printed'}); tuplets: {fa.get('tuplets', '')}; notes: {fa.get('notes', '')}"
        gl = (d / "glossary.md")
        return dict(JOB=self.job, S=S, INFO=info, STAVES=staves, FACTS=FACTS, SHEETS=" ".join(sheets), SP=f"{L['spacing']:.1f}", BEAM=L.get("beam_px") or "?",
                    TURNS=a.get("turns", 12), IMAGES=a.get("images", 6), ZOOM=8, NOTE=self.notes.get(S, ""),
                    GLOSSARY=("PAGE GLOSSARY (how symbols print on this page): see " + str(gl)) if gl.exists() else "",
                    FILE_A=str(d / "readA" / f"s{S}.txt"), COMPARE=str(d / "cmp" / f"compare{S}.png"))

    def agent_job(self, prompt, a, tag, budget=None):
        return dict(prompt=str(prompt), model=a["model"], effort=a.get("effort", "high"), turns=a.get("turns", 12), images=a.get("images", 6), budget_usd=budget, tag=tag)

    # ---------------------------------------------------------------- stages
    def s0_prep(self, src, page):
        L = prep_stage.run(self.job, src, page); self.stage("0", "done", f"{len(L['systems'])} systems, spacing {L['spacing']:.1f} px, {len(L['ledgers'])} ledger strokes")
        from omrpipe.archive import INTERVENTIONS     # remember manual layout settings for the run archive
        save_json(self.d / "interventions.json", {k: os.environ[k] for k in INTERVENTIONS if os.environ.get(k)})

    def s1_facts(self):
        d = self.d; ov = " ".join(str(p) for p in sorted((d / "seg").glob("overview_*.png")))
        p = d / "prompts" / "seg.md"
        p.write_text(render_template("SEG", JOB=self.job, OVERVIEWS=ov, FACTS_PATH=str(d / "facts.json"), TOOLNAMES=["zoom"]))
        self.runner.run_all([self.agent_job(p, dict(model="sonnet", effort="high", turns=30, images=10), "seg")], "1 bar check", say)
        if not (d / "facts.json").exists():
            raise SystemExit("bar check wrote no facts.json")
        if self.cfg.get("facts_review"):
            p2 = d / "prompts" / "facts_review.md"
            p2.write_text(render_template("FACTS_REVIEW", JOB=self.job, OVERVIEWS=ov, FACTS_PATH=str(d / "facts.json"), TOOLNAMES=["zoom", "relayout"], STAGE="seg"))
            self.runner.run_all([self.agent_job(p2, self.cfg["facts_review"], "facts_review")], "1 facts review", say)
        n, segs, fixed = relayout.run(self.job); pc = relayout.pagecheck(self.job); f = facts(self.job)
        for l in pc:
            say("pagecheck:", l)
        if any("fix the layout" in l for l in pc):
            self.stage("1", "failed", "layout and facts disagree on the number of systems; fix with GROUP/ADDSTAFF/DROPSTAFF and rerun --from 0")
            raise SystemExit(2)
        self.stage("1", "done", f"key {f.get('key')}, meter {f.get('meter')}, {n} bars, segments {segs}" + ("; " + "; ".join(fixed) if fixed else ""))
        save_json(self.d / "prediction.json", self.predict()); say("prediction:", json.dumps(self.predict()))

    def s1b_glossary(self):
        if not self.cfg.get("glossary"):
            return
        d, L, _ = load(self.job); fa = facts(self.job) or {}; ov = " ".join(str(p) for p in sorted((d / "seg").glob("overview_*.png")))
        off = [k["offset"] for k in L.get("ledgers", [])]
        p = d / "prompts" / "glossary.md"
        p.write_text(render_template("GLOSSARY", JOB=self.job, OVERVIEWS=ov, FACTS=f"key {fa.get('key')}, meter {fa.get('meter')}", SP=f"{L['spacing']:.1f}",
                                     BEAM=L.get("beam_px") or "?", NLEDGER=len(off), LEDGER_OFFSET=f"{(sum(off) / len(off)) if off else 0:+.1f}",
                                     OUT=str(d / "glossary.md"), TOOLNAMES=["grid", "pixdump", "zoom"]))
        self.runner.run_all([self.agent_job(p, self.cfg["glossary"], "glossary")], "1b glossary", say)
        self.stage("1b", "done" if (d / "glossary.md").exists() else "failed", "glossary.md" if (d / "glossary.md").exists() else "no glossary written")

    def page_prompt(self, X, r, todo=None, tag=""):
        """one agent for the whole page or a block of systems (route P): writes read{X}/s{S}.txt for each system of the block"""
        d, L, _ = load(self.job); fa = facts(self.job) or {}; (d / f"read{X}").mkdir(exist_ok=True)
        lines, sheets, outs = [], [], []
        todo = todo or [s for s in L["systems"] if not (d / f"read{X}" / f"s{s['n']}.txt").exists()] or L["systems"]
        for s in todo:
            S = s["n"]; info, sh = tiles.make(self.job, S, "all")
            staves = "; ".join(f"{LET[i]} = {(s.get('names') or [''] * 9)[i] or 'staff ' + str(i + 1)} ({c} clef at the system start)" for i, c in enumerate(s.get("clefs", [])))
            lines.append(f"- system {S}: {info}; staves: {staves}"); sheets.append(f"S{S}: " + " ".join(sh)); outs.append(str(d / f"read{X}" / f"s{S}.txt"))
        FACTS = f"key {fa.get('key')} (per system: {[x.get('key') for x in fa.get('systems', [])]}); meter {fa.get('meter')} ({'printed' if fa.get('meter_printed', True) else 'inferred, not printed'}); tuplets: {fa.get('tuplets', '')}; notes: {fa.get('notes', '')}"
        gl = d / "glossary.md"; first = L["systems"][0]["bars"][0]["n"]; last = L["systems"][-1]["bars"][-1]["n"]
        p = d / "prompts" / f"read_page{X}{tag}.md"
        p.write_text(render_template("READ_P", JOB=self.job, NSYS=len(todo), FIRST=todo[0]["bars"][0]["n"], LAST=todo[-1]["bars"][-1]["n"], SYSTEMS="\n".join(lines), FACTS=FACTS,
                                     SP=f"{L['spacing']:.1f}", BEAM=L.get("beam_px") or "?", OUTS=" ".join(outs), SHEETS="\n".join(sheets),
                                     IMAGES=r.get("images", 20), TURNS=r.get("turns", 60), PERSYS=max(6, r.get("turns", 60) // max(1, len(L["systems"]))),
                                     GLOSSARY=("PAGE GLOSSARY (how symbols print on this page): see " + str(gl)) if gl.exists() else "",
                                     TOOLNAMES=["pixdump", "grid", "tiles", "check"], STAGE="read"))
        return p

    def s2_read(self):
        d, L, _ = load(self.job); jobs = []
        sysmodel = {}
        if self.cfg.get("router"):      # system-level routing before reading: easy model for clean systems, hard model otherwise
            from omrpipe.stages import route
            sysmodel, rep = route.by_system(self.job, self.cfg["router"])
            for x in rep:
                say(f"route S{x['system']} (bars {x['bars'][0]}-{x['bars'][-1]}): {x['model']}  [blur {x['blur']}, small signs {x['small']}: {x['why']}]")
        for i, r in enumerate(self.cfg["readers"]):
            X = "ABC"[i]; (d / f"read{X}").mkdir(exist_ok=True)
            if r["route"] == "P":
                missing_s = [s for s in L["systems"] if not (d / f"read{X}" / f"s{s['n']}.txt").exists()]
                if not missing_s:
                    continue
                # latency knob: N page readers over contiguous blocks of systems, each with the whole-page facts and glossary
                N = max(1, min(self.page_readers, len(missing_s))); size = -(-len(missing_s) // N)
                blocks = [missing_s[i:i + size] for i in range(0, len(missing_s), size)]
                rb = dict(r, turns=max(30, int(r.get("turns", 120) * len(blocks[0]) / len(L["systems"])) + 10), images=max(8, r.get("images", 30) // N + 4))
                for bi, blk in enumerate(blocks):
                    tag = f"_b{bi + 1}" if len(blocks) > 1 else ""
                    jobs.append(self.agent_job(self.page_prompt(X, rb, blk, tag), rb, f"read_page{X}{tag}"))
                continue
            for s in L["systems"]:
                S = s["n"]
                if (d / f"read{X}" / f"s{S}.txt").exists():
                    continue      # resume: keep readings already written
                if S in sysmodel:
                    r = dict(r, model=sysmodel[S], effort=self.cfg["router"].get("effort", {}).get(sysmodel[S], r.get("effort")))
                c = self.common(S, r)
                p = d / "prompts" / f"read_s{S}{X}.md"
                nozoom = self.cfg.get("zoom") is False
                txt = render_template(f"READ_{r['route']}", OUT=str(d / f"read{X}" / f"s{S}.txt"),
                                      TOOLNAMES=["pixdump", "check"] if nozoom else ["pixdump", "grid", "tiles", "zoom", "check"], STAGE="read", **c)
                if self.cfg.get("one_pass"):    # experiment: one writing pass, one check, no iteration
                    txt = _patch(txt, "STEPS: 1 read all sheets; 2 write the file (write it early and update it, so nothing is lost if you run out of turns); 3 run check; 4 zoom (one command, several bars) on every bar that fails the check, every note on or beyond the 2nd ledger line, and every bar you doubt; count ledger lines one by one against the measured (green) positions; fix; 5 check again, finish.",
                                      "STEPS (ONE PASS): 1 view all sheets in one turn; 2 zoom ONCE (one command, all the bars with ledger notes, grace notes, accidentals or dense beams) and pixdump at most two hard spots; 3 write the whole file in ONE Write call; 4 run check once; fix only what it reports, with one Edit; finish. Do not re-read images you have seen.", "one_pass")
                if self.cfg.get("marks_in_reader"):   # solo levels: beams, ties, slurs and dynamics written in the same pass
                    txt = _patch(txt, "Marks now: only `T` trill and `;` fermata after the pitch. Slurs, dynamics and other marks come in a later pass.",
                                      "Marks in THIS pass (there is no later marks pass): beams `L` after the first note of each printed beam group and `J` after the last; ties `[` `]` per tied head; slurs `(` before the first event and `)` after the last, only where a printed curve is seen; dynamics as `<p>` `<f>` `<cresc.>` before the event; `'` staccato, `^` accent, `T` trill, `;` fermata after the pitch; a printed 3 over a group means tuplet values (12, 24).", "marks_in_reader")
                if self.cfg.get("reader_extra"):   # extra instruction appended to the reader's STEPS (level setting)
                    txt = _patch(txt, "\n\nFILE FORMAT", "\nEXTRA STEP (do it before writing the file): " + self.cfg["reader_extra"].strip() + "\n\nFILE FORMAT", "reader_extra")
                if nozoom:      # experiment: no enlarging tools; the reader works from the sheets and pixel dumps only
                    txt = txt.replace("IMAGE ALLOWANCE: about {IMAGES} images in total (the sheets count). Spend zooms on the hard spots: ledger notes, grace notes, accidentals, dense beams, chords, tuplets; use zoom {ZOOM} or more for small symbols.".replace("{IMAGES}", str(c["IMAGES"])).replace("{ZOOM}", str(c["ZOOM"])),
                                      "NO ZOOM in this run: the sheets are the only images; for anything small or doubtful use pixel dumps (text).")
                    txt = txt.replace("4 zoom (one command, several bars) on every bar that fails the check, every note on or beyond the 2nd ledger line, and every bar you doubt; count ledger lines one by one against the measured (green) positions; fix;",
                                      "4 pixdump every bar that fails the check, every note on or beyond the 2nd ledger line, and every bar you doubt; count ledger lines one by one against the measured (green) positions; fix;")
                p.write_text(txt)
                jobs.append(self.agent_job(p, r, f"read_s{S}{X}"))
        self.runner.run_all(jobs, "2 readers", say)

        def outfile(j):
            m = re.search(r"read_s(\d+)([A-C])\.md$", j["prompt"])
            if m:
                return d / f"read{m.group(2)}" / f"s{m.group(1)}.txt"
            X = re.search(r"read_page([A-C])", j["prompt"]).group(1)
            missing_s = [s["n"] for s in L["systems"] if not (d / f"read{X}" / f"s{s['n']}.txt").exists()]
            return (d / f"read{X}" / f"s{missing_s[0]}.txt") if missing_s else (d / f"read{X}" / f"s{L['systems'][0]['n']}.txt")
        missing = [j for j in jobs if not outfile(j).exists()]
        if missing:      # a reader hit its cap before writing: one retry with more room
            say(f"readers without a file: {[j['tag'] for j in missing]}; retrying once with more turns")
            for j in missing:
                j["turns"] = int(j["turns"] * 1.5) + 4; j["tag"] += "_retry"
                m = re.search(r"read_page([A-C])", j["prompt"])
                if m:      # a page or block reader: rewrite its prompt for the systems still missing
                    j["prompt"] = str(self.page_prompt(m.group(1), dict(self.cfg["readers"]["ABC".index(m.group(1))], turns=j["turns"]), None, "_retry"))
            self.runner.run_all(missing, "2 readers (retry)", say)
        missing = [j["tag"] for j in jobs if not outfile(j).exists()]
        # reader A must exist for every system (verify and marks edit readA); fall back to another reader's file
        for s in L["systems"]:
            S = s["n"]
            if not (d / "readA" / f"s{S}.txt").exists():
                for X in "BC":
                    if (d / f"read{X}" / f"s{S}.txt").exists():
                        shutil.copy(d / f"read{X}" / f"s{S}.txt", d / "readA" / f"s{S}.txt"); say(f"S{S}: reading {X} used as A"); break
        self.stage("2", "done", f"{len(jobs)} readers" + (f"; still no file from {missing}" if missing else ""))

    def s3_verify(self):
        d, L, _ = load(self.job); c = self.cfg
        dirs = [x for x in ("readB", "readC") if (d / x).exists()]
        if (d / "readB").exists():
            say(diff.run(self.job)[1])
        rk = risk.compute(self.job, "readA", c["risk_threshold"]); say(risk.summary(rk))
        # physical and sum checks per system
        for s in L["systems"]:
            S = s["n"]; p = d / "readA" / f"s{S}.txt"
            if p.exists():
                rep = check.analyse(self.job, S, str(p)); fl = physcheck.analyse(self.job, S, str(p)) if c.get("physcheck") else []
                say(f"S{S}: {len(rep['sums'])} sum problems, {len(fl)} physical flags, {len(rep['doubts'])} doubts, hard spots in {len(rep['hard'])} bars")
        if c.get("verify"):
            jobs = []
            for s in L["systems"]:
                S = s["n"]; bars = [b["n"] for b in s["bars"]]; openb = [b for b in bars if rk.get(b, rk.get(str(b), {})).get("open")]
                if c["verify"]["scope"] == "flagged" and not openb:
                    continue
                try:
                    render.run(self.job, "sys", S)
                except Exception as e:
                    say(f"render S{S} failed: {e}")
                cm = self.common(S, c["verify"])
                listed = openb if c["verify"]["scope"] == "flagged" else [b for b in bars if b in rk and rk[b]["score"] > 0]
                rl = "\n".join(f"- bar {b}: score {rk[b]['score']:.1f}: " + "; ".join(rk[b]["reasons"]) for b in listed) or "- none flagged"
                dis = ""
                if (d / "cmp" / f"dis{S}.txt").exists():
                    dis = "DISAGREEMENTS between A and B (key accidentals ignored):\n" + open(d / "cmp" / f"dis{S}.txt").read()
                bline = f"An independent second reading: {d / 'readB' / f's{S}.txt'} (reading B). Neither is presumed right." if (d / "readB" / f"s{S}.txt").exists() else ""
                if not bline and c["verify"].get("self_read"):
                    bline = ("There is NO second reading: you are it. For every bar listed below, first read the bar yourself from the tiles "
                             "(zoom 6 or more) and pixel dumps WITHOUT looking at reading A's tokens for that bar, write your own reading of "
                             "both staves in the `// bN ev:` line, then compare with A token by token and settle each difference from the pixels. "
                             "Reading A's choice carries no weight where it has conf=L or a doubt line.")
                p = d / "prompts" / f"verify_s{S}.md"
                p.write_text(render_template("VERIFY", RISK=rl, DIS=dis, B_LINE=bline, TOOLNAMES=["pixdump", "grid", "tiles", "zoom", "check", "physcheck", "render_sys"], **cm))
                jobs.append(self.agent_job(p, c["verify"], f"verify_s{S}"))
            if jobs:
                self.runner.run_all(jobs, "3 verify", say)
        # rechecks by vote on open doubts and hard spots
        K = c.get("recheck_votes", 0)
        if K:
            rk = risk.compute(self.job, "readA", c["risk_threshold"])
            sp_, prompts = recheck.prompts(self.job, K)
            if prompts:
                self.runner.run_all([self.agent_job(p, dict(model="sonnet", effort="high", turns=10, images=1), os.path.basename(p)[:-3]) for p in prompts], "3 rechecks", say)
                ch, log = recheck.resolve(self.job, max(2, (K + 1) // 2)); say(f"resolve: {ch} events changed by majority")
        for s in L["systems"]:
            S = s["n"]; p = d / "readA" / f"s{S}.txt"
            if p.exists():
                rep = check.analyse(self.job, S, str(p)); say(f"S{S} check: " + check.report(rep).split("\n")[-1])
        self.stage("3", "done", risk.summary(risk.compute(self.job, "readA", c["risk_threshold"])))

    def s4_marks(self):
        if not self.cfg.get("marks"):
            self.stage("4", "done", "no marks stage at this level (marks written by the reader)"); return
        d, L, _ = load(self.job); jobs = []; (d / "frozen").mkdir(exist_ok=True)
        for s in L["systems"]:
            S = s["n"]
            try:
                render.run(self.job, "sys", S)
            except Exception as e:
                say(f"render S{S} failed: {e}")
            shutil.copy(d / "readA" / f"s{S}.txt", d / "frozen" / f"s{S}.txt")
            cm = self.common(S, self.cfg["marks"]); p = d / "prompts" / f"marks_s{S}.md"
            p.write_text(render_template("MARKS", EDGE=self.edge(S), TOOLNAMES=["tiles", "check", "pitchcheck", "render_sys"], **cm))
            jobs.append(self.agent_job(p, self.cfg["marks"], f"marks_s{S}"))
        self.runner.run_all(jobs, "4 marks", say)
        bad = []
        for s in L["systems"]:
            ok, msg = pitchcheck.run(self.job, s["n"])
            if not ok:
                bad.append(s["n"]); say(f"S{s['n']} pitchcheck: notes changed by the marks pass, restoring the frozen notes\n{msg}")
                shutil.copy(d / "frozen" / f"s{s['n']}.txt", d / "readA" / f"s{s['n']}.txt")
        self.stage("4", "done", f"{len(jobs)} marks agents" + (f"; systems restored after pitch changes: {bad}" if bad else ""))

    def edge(self, S):
        d = self.d

        def voices(path, first):
            if not path.exists():
                return None
            txt = [l.split("//")[0].rstrip() for l in open(path).read().split("\n")]
            bars = [i for i, l in enumerate(txt) if l.strip().startswith("bar ")]
            if not bars:
                return None
            i0 = bars[0] if first else bars[-1]; i1 = (bars[1] if len(bars) > 1 else len(txt)) if first else len(txt)
            out = []
            for l in txt[i0 + 1:i1]:
                if ":" not in l or not l.strip():
                    continue
                nm, rest = l.strip().split(":", 1); toks = rest.split(); out.append(f"{nm}: " + " ".join(toks[:6] if first else toks[-6:]))
            return f"{txt[i0].strip()}: " + "; ".join(out)
        p = voices(d / "readA" / f"s{S - 1}.txt", False); n = voices(d / "readA" / f"s{S + 1}.txt", True)
        return "\n".join([f"- previous system ends with {p}" if p else "- this is the first system of the page", f"- next system starts with {n}" if n else "- this is the last system of the page"])

    def s5_merge(self):
        kern, Fl, msg = merge.run(self.job, "readA", self.profile); say(msg); self.stage("5", "done", msg)

    def s6_final(self):
        d, L, _ = load(self.job)
        if self.cfg.get("final"):
            jobs = []
            for s in L["systems"]:
                S = s["n"]
                try:
                    render.run(self.job, "sys", S)
                except Exception as e:
                    say(f"render S{S} failed: {e}")
                cm = self.common(S, self.cfg["final"]); p = d / "prompts" / f"final_s{S}.md"
                p.write_text(render_template("FINALSYS", LOG=str(d / "final_changes.md"), TOOLNAMES=["pixdump", "grid", "check"], STAGE="verify", **cm))
                jobs.append(self.agent_job(p, self.cfg["final"], f"final_s{S}"))
            self.runner.run_all(jobs, "6 final check", say)
            kern, Fl, msg = merge.run(self.job, "readA", self.profile); say(msg)
        try:
            outs = render.run(self.job, "page"); say("\n".join(outs))
        except Exception as e:
            outs = []; say(f"layout images failed ({e}); page.krn is complete, rerun with --from 6 after fixing the renderer (omr doctor)")
        self.stage("6", "done", f"{len(outs)} images")

    def run(self, src, page, start=0, runs_dir=None):
        from omrpipe.runner import UsageLimit
        from omrpipe import archive, lib, runner as _rn
        lib.set_log(self.d / "run.log"); _rn.RUN_T0 = self.t0; self.start = start
        say(f"--- run started {time.strftime('%Y-%m-%d %H:%M:%S')}: {src} page {page}, level {self.level}, from stage {start}")
        status = "done"
        try:
            self._run(src, page, start)
        except UsageLimit as e:
            status = "stopped"
            done = [x["id"] for x in self.stages if x.get("status") == "done"]
            nxt = {"0": 1, "1": 2, "1b": 2, "2": 3, "3": 4, "4": 5, "5": 6}.get(done[-1] if done else "0", 2)
            say(f"STOPPED {self.job}: {e}\nThe agents' usage window is exhausted. Finished stages: {done}. "
                f"Resume after the reset with:  omr run <source> --page {page} --job {self.job} --level {self.level} --profile {self.profile} --from {nxt}")
            self.manifest(dict(status="stopped"))
        except KeyboardInterrupt:
            status = "interrupted"; say(f"INTERRUPTED {self.job}"); self.manifest(dict(status="interrupted"))
        try:
            out, note = archive.export(self, status, runs_dir, src, page)
            say(f"ARCHIVE: {out}" + (f"  ({note})" if note else ""))
            if status != "interrupted":      # results upload to the git repository (omr_config.yaml: git_results)
                from omrpipe import gitsync
                _, msg = gitsync.upload(out)
                if msg:
                    say(f"GIT: {msg}")
        except Exception as e:
            say(f"archive failed: {e}")
        if status == "interrupted":
            raise KeyboardInterrupt

    def _run(self, src, page, start=0):
        if start <= 0:
            self.s0_prep(src, page)
        if start <= 1:
            self.s1_facts()
            self.s1b_glossary()
        if start <= 2:
            self.s2_read()
        if start <= 3:
            self.s3_verify()
        if start <= 4:
            self.s4_marks()
        if start <= 5:
            self.s5_merge()
        if start <= 6:
            self.s6_final()
        m = self.manifest()
        say(f"DONE {self.job} level {self.level}: {m['minutes']} min, {m['agents']} agents, ${m['actual_usd']:.2f} (predicted ${m.get('prediction', {}).get('predicted_usd', '?')}, budget ${m.get('prediction', {}).get('budget_usd', '?')}); "
            + ", ".join(f"{k} {v['agents']} ${v['usd']:.2f}" for k, v in sorted(m["by_stage"].items())))
        return m
