"""Prompt templates and the tool table shared by the CLI runner (Bash commands) and the SDK runner
(in-process MCP tools). A template is a Markdown file with {PLACEHOLDERS}; {TOOLS} expands to the
tool usage block for the current runner mode and {RULES} to the handbook stage brief."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
MODE = os.environ.get("OMR_RUNNER", "sdk")       # sdk | cli

# name: (python module, SDK signature, what it does)
TOOLS = {
    "pixdump": ("omrpipe.tools.pixdump", "pixdump(job, system, bar, staff=None, around=None, half=None, step=1)",
                "native pixels of a bar (or a column window: around=page x, half=px) as text with staff and measured ledger pitch tags. The measuring tool: line or space, ledger count, beam thickness, dots, hollow heads. A whole bar is large: use step=2 to locate heads, then step=1 windows (half=12) around them"),
    "grid": ("omrpipe.tools.grid", "grid(job, system, bar=None, xa=None, xb=None, zoom=5)",
             "zoomed crop with every staff step labelled; measured ledger strokes green, extrapolated dashed with ~"),
    "tiles": ("omrpipe.tools.tiles", "tiles(job, system, bars='2,3', zoom=6)", "re-cut the listed bar segments of a system larger (positions within the system, 1-based); zoom up to 10"),
    "zoom": ("omrpipe.tools.zoom", "zoom(job, system, xa, xb, zoom=3)", "plain crop of a system between page x values, x ticks every 20 px"),
    "check": ("omrpipe.stages.check", "check(job, system, file)", "bar numbers, voice sums, triplet hints, hard spots, doubts of a reading file"),
    "physcheck": ("omrpipe.stages.physcheck", "physcheck(job, system, file)", "written ledger lines and beam counts against the measured page"),
    "render_sys": ("omrpipe.stages.render", "render_sys(job, system)", "compare image of a system: scan on top, rendering of reading A below"),
    "pitchcheck": ("omrpipe.stages.pitchcheck", "pitchcheck(job, system)", "confirms the marks pass changed no note"),
    "relayout": ("omrpipe.stages.relayout", "relayout(job)", "applies facts.json to the layout and runs the page sanity check"),
}
CLI_ARGS = {
    "pixdump": "JOB SYSTEM BAR [--staff a|b] [--around X --half 14]", "grid": "JOB SYSTEM --bar N [ZOOM] | JOB SYSTEM XA XB [ZOOM]",
    "tiles": "JOB SYSTEM 2,3 [ZOOM]", "zoom": "JOB SYSTEM XA XB [ZOOM]", "check": "JOB SYSTEM FILE", "physcheck": "JOB SYSTEM FILE",
    "render_sys": "JOB sys SYSTEM", "pitchcheck": "JOB SYSTEM", "relayout": "JOB",
}


def tools_block(names, mode=None, job="JOB", S="S"):
    mode = mode or MODE
    out = ["TOOLS (one call each; view an image once with Read):"]
    for n in names:
        mod, sig, what = TOOLS[n]
        if mode == "sdk":
            out.append(f"- `{sig}`: {what}.")
        else:
            out.append(f"- `python3 -m {mod} {CLI_ARGS[n].replace('JOB', job).replace('SYSTEM', str(S))}`: {what}.")
    return "\n".join(out)


def stage_rules(stage):
    if os.environ.get("OMR_NO_RULES"):      # experiment: level has handbook: false
        return ""
    hb = os.environ.get("OMR_HANDBOOK") or str(HERE.parent / "handbook" / "stage_briefs.yaml")
    data = yaml.safe_load(open(hb))
    briefs = data.get("specification", data).get("stage_briefs", data.get("stage_briefs", {}))
    rules = briefs.get(stage, [])
    return f"HANDBOOK RULES (stage {stage}; follow them):\n" + "\n".join("- " + (r if isinstance(r, str) else " ".join(f"{k}: {v}" for k, v in r.items())) for r in rules) if rules else ""


def render_template(name, **kw):
    txt = (HERE / f"{name}.md").read_text()
    mode = kw.pop("MODE", None) or MODE
    stage = kw.pop("STAGE", None) or name.lower().split("_")[0]
    tools = kw.pop("TOOLNAMES", None)
    if "{TOOLS}" in txt:
        txt = txt.replace("{TOOLS}", tools_block(tools or [], mode, kw.get("job", kw.get("JOB", "JOB")), kw.get("S", "S")))
    if "{FORMAT}" in txt:
        txt = txt.replace("{FORMAT}", (HERE / "READ_FORMAT.md").read_text().strip())
    if "{RULES}" in txt:
        txt = txt.replace("{RULES}", kw.pop("RULES", None) or stage_rules(stage))
    for k, v in kw.items():
        txt = txt.replace("{" + k + "}", str(v))
    return txt
