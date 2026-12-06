"""Run archive: after every run (finished or stopped) the job's record is copied into its own folder under the runs
directory, e.g. G:\\My Drive\\Academic\\OMR Thesis\\Runs\\2026-11-15_1030_violin1_p1_fable_low\\

Where the runs directory comes from, first match wins:
  1. --runs-dir on the command line
  2. the OMR_RUNS_DIR environment variable
  3. runs_dir in omr_config.yaml next to omr.py
If that folder cannot be used (the drive is missing on this computer), the archive goes to ./runs next to omr.py
and the run says so.

Folder contents:
  summary.md           source, page, level, reader model and effort, time, cost, tokens, agents per stage,
                       doubtful bars, encoder warnings, manual interventions (GROUP, ADDSTAFF, ...)
  systems/system_NN.png   one image per system: scan on top, the transcription rendered under it
  images/              the full-page layout images and the rendered score page
  page.krn, doubts.json, page.flags.txt, facts.json, run.log, manifest.json, costs.jsonl, stages.json,
  prediction.json, route.json, score.json (when present)
  prompts/             the exact prompt every agent received
  readings/            the reading files the agents wrote
"""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
INTERVENTIONS = ("GROUP", "ADDSTAFF", "DROPSTAFF", "CANDTH")


def runs_dir(cli_value=None):
    cand = cli_value or os.environ.get("OMR_RUNS_DIR")
    if not cand:
        cfg = HERE / "omr_config.yaml"
        if cfg.exists():
            import yaml
            cand = (yaml.safe_load(open(cfg, encoding="utf-8")) or {}).get("runs_dir")
    note = ""
    if cand:
        import re
        raw = os.path.expandvars(os.path.expanduser(str(cand)))
        if re.match(r"^[A-Za-z]:[\\/]", raw) and os.name != "nt":
            p = Path(raw); ok = False     # a Windows drive path on a computer that is not Windows
        else:
            p = Path(raw); ok = (not p.anchor) or Path(p.anchor).exists()
        if ok:
            try:
                p.mkdir(parents=True, exist_ok=True)
                return p, note
            except OSError as e:
                note = f"runs folder {p} not usable ({e}); "
        else:
            note = f"runs folder {p} is not on this computer; "
    fb = HERE / "runs"; fb.mkdir(parents=True, exist_ok=True)
    return fb, note + f"archive written to {fb}"


def _tokens(recs):
    t = dict(input=0, cache_write=0, cache_read=0, output=0, thinking=0)
    for r in recs:
        u = r.get("usage") or {}
        t["input"] += u.get("input_tokens", 0); t["cache_write"] += u.get("cache_creation_input_tokens", 0)
        t["cache_read"] += u.get("cache_read_input_tokens", 0); t["output"] += u.get("output_tokens", 0)
        t["thinking"] += (u.get("output_tokens_details") or {}).get("thinking_tokens", 0)
    return t


def export(page, status="done", cli_runs_dir=None, source=None, page_no=None):
    """page: the controller's Page object after manifest(). Returns the archive folder."""
    d = page.d
    base, note = runs_dir(cli_runs_dir)
    name = f"{time.strftime('%Y-%m-%d_%H%M')}_{page.job}_{page.level}" + ("" if status == "done" else f"_{status}")
    out = base / name; k = 2
    while out.exists():
        out = base / f"{name}_{k}"; k += 1
    out.mkdir(parents=True)
    for f in ("interventions.json", "page.krn", "doubts.json", "page.flags.txt", "facts.json", "run.log", "manifest.json", "costs.jsonl",
              "stages.json", "prediction.json", "route.json", "score.json", "glossary.md", "final_changes.md"):
        if (d / f).exists():
            shutil.copy2(d / f, out / f)
    for sub, dst in (("prompts", "prompts"), ("readA", "readings")):
        if (d / sub).is_dir():
            shutil.copytree(d / sub, out / dst)
    (out / "systems").mkdir(); (out / "images").mkdir()
    for f in sorted((d / "out").glob("system_*.png")) if (d / "out").is_dir() else []:
        shutil.copy2(f, out / "systems" / f.name)
    for pat in ("layout_*.png", "score_page*.png"):
        for f in sorted((d / "out").glob(pat)) if (d / "out").is_dir() else []:
            shutil.copy2(f, out / "images" / f.name)
    # summary
    m = json.load(open(d / "manifest.json")) if (d / "manifest.json").exists() else {}
    recs = [json.loads(l) for l in open(d / "costs.jsonl")] if (d / "costs.jsonl").exists() else []
    tok = _tokens(recs)
    rd = (page.cfg.get("readers") or [{}])[0]
    doubts = json.load(open(d / "doubts.json")) if (d / "doubts.json").exists() else []
    flags = open(d / "page.flags.txt").read().strip() if (d / "page.flags.txt").exists() else ""
    interv = json.load(open(d / "interventions.json")) if (d / "interventions.json").exists() else {}
    interv.update({k: os.environ[k] for k in INTERVENTIONS if os.environ.get(k)})
    lines = [f"# Run {page.job}", "",
             f"- status: {status}",
             f"- source: {source or ''}, page {page_no or ''}",
             f"- level: {page.level} (reader {rd.get('model')}, effort {rd.get('effort')}, turn cap {rd.get('turns')}), profile {page.profile}",
             f"- finished: {time.strftime('%Y-%m-%d %H:%M')}; wall time {m.get('minutes', '?')} min" + (f" (this run resumed from stage {page.start}; agents and cost cover the whole job)" if getattr(page, 'start', 0) else ""),
             f"- agents: {m.get('agents', len(recs))}; cost ${m.get('actual_usd', 0):.2f} API-equivalent (subscription usage); predicted ${(m.get('prediction') or {}).get('predicted_usd', '?')}",
             f"- tokens: input {tok['input']:,}, cache write {tok['cache_write']:,}, cache read {tok['cache_read']:,}, output {tok['output']:,} (thinking {tok['thinking']:,})",
             f"- manual interventions: {', '.join(f'{k}={v}' for k, v in interv.items()) or 'none'}",
             "", "## Cost by stage", "", "| stage | agents | turns | cost |", "|---|---|---|---|"]
    for k, v in (m.get("by_stage") or {}).items():
        lines.append(f"| {k} | {v.get('agents')} | {v.get('turns')} | ${v.get('usd', 0):.2f} |")
    lines += ["", f"## Doubtful readings ({len(doubts)})", ""]
    lines += [f"- bar {x.get('bar')}: {x.get('raw', '')}" for x in doubts] or ["- none"]
    lines += ["", "## Encoder warnings", "", flags or "none", "", "## Systems", ""]
    lines += [f"![{f.stem}](systems/{f.name})" for f in sorted((out / "systems").glob("*.png"))]
    if (d / "score.json").exists():
        sc = json.load(open(d / "score.json")).get("summary", {})
        lines += ["", "## Score against reference", "", f"exact {100 * sc.get('exact', 0):.1f}%, pitch {100 * sc.get('pitch_correct', 0):.1f}%"]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    m["archive"] = str(out)
    json.dump(m, open(d / "manifest.json", "w"), indent=1)
    shutil.copy2(d / "manifest.json", out / "manifest.json")
    return out, note


def add_score(job_dir):
    """omr score: copy score.json into the job's latest archive folder and append the score to its summary."""
    d = Path(job_dir)
    try:
        arc = Path(json.load(open(d / "manifest.json"))["archive"])
    except Exception:
        return None
    if not arc.exists() or not (d / "score.json").exists():
        return None
    shutil.copy2(d / "score.json", arc / "score.json")
    sc = json.load(open(d / "score.json")).get("summary", {})
    with open(arc / "summary.md", "a", encoding="utf-8") as f:
        f.write(f"\n## Score against reference\n\nexact {100 * sc.get('exact', 0):.1f}%, pitch {100 * sc.get('pitch_correct', 0):.1f}%\n")
    return arc
