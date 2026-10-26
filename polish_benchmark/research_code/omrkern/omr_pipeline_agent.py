#!/usr/bin/env python3
"""
OMR-to-**kern agent (pipeline edition) built on the Claude Agent SDK.

The measuring is done by code (omrkern); the model only reads what code cannot decide:
durations, voices, ties, grace notes, and which detections are not notes. Pitches and
accidental spelling are never typed by the model.

Usage:
    python omr_pipeline_agent.py PAGE.png --out ./out --handbook music_reading_agent_kern_semantic_handbook_v2.yaml
    python omr_pipeline_agent.py score.pdf --page 3 --out ./out --handbook ...

Requirements: pip install claude-agent-sdk verovio cairosvg opencv-python-headless numpy scipy pyyaml
(plus poppler-utils for PDFs). The omrkern package must be importable (run from this folder).
"""
import argparse
import asyncio
import json
import subprocess
from pathlib import Path

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock, ToolUseBlock,
                              create_sdk_mcp_server, query, tool)

from omrkern import cli as K
from omrkern.encode import encode, to_polish, write_flags
from omrkern.prepare import prepare
from omrkern.verify import verify

OUT = Path("./out")


def _text(obj):
    return {"content": [{"type": "text", "text": obj if isinstance(obj, str) else json.dumps(obj, indent=1)}]}


@tool("omr_prepare", "Measure the page: deskew, staves, bars, noteheads (with ids), stems, ledger-based pitch, "
      "accidental signs. Writes layout.json, heads.txt, system{n}.png (annotated) and accidentals.png. Call once.",
      {"image": str})
async def omr_prepare(a):
    L = prepare(a["image"], str(OUT))
    return _text(dict(angle=L["angle"], spacing=L["spacing"], systems=[
        dict(n=s["n"], bars=[(b["n"], round(b["x0"]), round(b["x1"])) for b in s["bars"]],
             key_signature=s["key_signature"]) for s in L["systems"]], warnings=L["warnings"],
        files=["heads.txt", "accidentals.png"] + [f"system{s['n']}.png" for s in L["systems"]]))


@tool("omr_crop", "Clean zoomed crop of one system between page x0 and x1 (x ruler on top). Open it with Read.",
      {"system": int, "x0": float, "x1": float, "zoom": float})
async def omr_crop(a):
    return _text(K.crop(str(OUT), a["system"], a["x0"], a["x1"], a.get("zoom", 2.5)))


@tool("omr_tiles", "Zoomed crops around chosen head ids (comma separated), e.g. to check accidentals or ledger notes.",
      {"ids": str})
async def omr_tiles(a):
    return _text(K.tiles(str(OUT), [i.strip() for i in a["ids"].split(",") if i.strip()]))


@tool("omr_encode", "Encode reading.txt (in the output folder) into page.krn with all checks. Returns ERROR/WARN "
      "flags; fix every ERROR in the reading and run again.", {})
async def omr_encode(a):
    kern, F = encode(str(OUT / "layout.json"), (OUT / "reading.txt").read_text())
    (OUT / "page.krn").write_text(kern)
    (OUT / "page.polish.krn").write_text(to_polish(kern))
    txt = write_flags(F, OUT / "page.krn.flags.txt")
    return _text("\n".join(l for l in txt.splitlines() if not l.startswith("INFO")) or "no errors or warnings")


@tool("omr_verify", "Render page.krn system by system under the original. Returns compare_system{n}.png paths; "
      "open each with Read and compare bar by bar.", {})
async def omr_verify(a):
    return _text(verify(str(OUT), str(OUT / "page.krn")))


SERVER = create_sdk_mcp_server(name="omr", version="2.0.0",
                               tools=[omr_prepare, omr_crop, omr_tiles, omr_encode, omr_verify])
BUILTIN = ["Read", "Write", "Edit"]
CUSTOM = [f"mcp__omr__{n}" for n in ("omr_prepare", "omr_crop", "omr_tiles", "omr_encode", "omr_verify")]

WORKFLOW = """
You transcribe one printed piano page into Humdrum **kern with the omrkern pipeline.
Pitches and accidental spelling come from code. You decide only durations, voices, ties, grace notes,
clef changes, the key and meter, and which detections are not notes.

1. omr_prepare(image). Read heads.txt and every system{n}.png. Decide key and meter from omr_crop of the start
   of system 1 at zoom 5 (count the key signature glyphs in BOTH staves).
2. For each bar, open omr_crop slices (about half a system, zoom 2.2; zoom 4-5 for dense spots). For every staff,
   list the events left to right with their durations; use head ids from heads.txt. Chords: ids joined with +.
3. Write reading.txt (format below). Every detected head must be used or listed in 'ignore' (beam fragments,
   slurs, accidental glyphs read as heads). Small notes = grace notes (q8:..). A head measured one step off:
   ID=PITCH. A note the detector missed: =PITCH. A sign printed but not detected: ID!# / ID!- / ID!n; a sign
   detected that is not there: ID!0. Check every 'ink left of head: sign?' flag and accidentals.png with omr_tiles.
4. omr_encode. Fix every ERROR (bar lengths, unused heads, unknown ids). Re-check every WARN.
5. omr_verify and compare each compare_system{n}.png bar by bar: notes, rhythm, accidentals, clefs, voices.
   Fix the reading and repeat 4-5 until the rendering matches the print.
6. Finish with a short summary and the list of bars you are unsure about.

Reading format:
""" + (Path(__file__).parent / "omrkern" / "reading.py").read_text().split('"""')[1]


def build_options(handbook: Path, model, max_turns):
    return ClaudeAgentOptions(
        system_prompt=WORKFLOW + "\n\n--- HANDBOOK (YAML) ---\n" + handbook.read_text(),
        mcp_servers={"omr": SERVER}, tools=BUILTIN, allowed_tools=BUILTIN + CUSTOM,
        permission_mode="acceptEdits", cwd=str(OUT), model=model, max_turns=max_turns)


def page_image(source: Path, page: int, dpi: int = 300) -> Path:
    if source.suffix.lower() != ".pdf":
        return source
    out = OUT / f"page{page}"
    subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-png", "-singlefile",
                    "-gray", str(source), str(out)], check=True)
    return out.with_suffix(".png")


async def run(args):
    global OUT
    OUT = Path(args.out).resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    img = page_image(Path(args.source).resolve(), args.page)
    prompt = (f"Transcribe {img} with the omrkern workflow. Output folder: {OUT}. Write {OUT / 'reading.txt'}, "
              f"then encode and verify. {args.extra or ''}")
    async for msg in query(prompt=prompt, options=build_options(Path(args.handbook).resolve(), args.model,
                                                                 args.max_turns)):
        if isinstance(msg, AssistantMessage):
            for b in msg.content:
                if isinstance(b, TextBlock):
                    print(b.text)
                elif isinstance(b, ToolUseBlock):
                    print(f"  -> {b.name} {json.dumps(b.input)[:140]}")
        elif isinstance(msg, ResultMessage):
            print(f"\n=== done: turns {msg.num_turns}  cost_usd {msg.total_cost_usd}")


def main():
    ap = argparse.ArgumentParser(description="Score page -> **kern (omrkern pipeline + Claude Agent SDK)")
    ap.add_argument("source")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--handbook", required=True)
    ap.add_argument("--out", default="./out")
    ap.add_argument("--model", default=None)
    ap.add_argument("--max-turns", type=int, default=300)
    ap.add_argument("--extra", default=None)
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()
