"""Agent runner: one unit of work per agent, with the turn cap, image allowance and dollar cap of its
level. Two backends with the same prompts:

- sdk (default): the Claude Agent SDK in-process. Our tools are typed MCP tools (no shell); a
  PreToolUse hook blocks reads outside the job directory and enforces the image allowance; cost and
  usage come from the result message.
- cli: `claude -p` as a subprocess (when the SDK is not installed). Tools are the python commands.

Both use whatever credential the Claude Code binary has: the user's own Claude login (subscription) or
ANTHROPIC_API_KEY. The runner never carries a credential of its own.
"""
from __future__ import annotations

import asyncio
import concurrent.futures as cf
import json
import os
import subprocess
import time
from pathlib import Path

from omrpipe.lib import J

SYS = ("You read printed music from images and pixel dumps and edit text files. Follow the prompt file exactly. "
       "Keep tool calls few, view each image once, prefer pixel dumps to zooms for measuring, and keep the final message short.")
MODELS = {"sonnet": "sonnet", "opus": "opus", "haiku": "haiku"}


def _tools_server(job):
    """In-process MCP server exposing the pipeline tools to SDK agents."""
    from claude_agent_sdk import create_sdk_mcp_server, tool
    from omrpipe.tools import pixdump as _pd, grid as _gr, tiles as _ti, zoom as _zo
    from omrpipe.stages import check as _ck, physcheck as _pc, render as _re, pitchcheck as _pk, relayout as _rl

    def text(s):
        return {"content": [{"type": "text", "text": str(s)}]}

    def S(props, required):
        T = {str: "string", int: "integer", float: "number"}
        return {"type": "object", "properties": {k: {"type": T[v]} for k, v in props.items()}, "required": required}

    @tool("pixdump", "Native pixels of a bar (or a window) as text with staff and measured ledger pitch tags. The measuring tool.",
          S({"job": str, "system": int, "bar": int, "staff": str, "around": float, "half": int, "step": int}, ["job", "system", "bar"]))
    async def pixdump(a):
        return text(_pd.dump(a["job"], int(a["system"]), int(a["bar"]), a.get("staff") or None, a.get("around"), int(a["half"]) if a.get("half") else None,
                             None, int(a.get("step") or 1)))

    @tool("grid", "Zoomed crop with every staff step labelled; measured ledger strokes green. Give bar, or xa and xb (page x).",
          S({"job": str, "system": int, "bar": int, "xa": float, "xb": float, "zoom": float}, ["job", "system"]))
    async def grid(a):
        from omrpipe.lib import load, bar_of
        if a.get("bar"):
            _, L, _ = load(a["job"]); sp = L["spacing"]; s, b = bar_of(L, int(a["system"]), int(a["bar"]))
            return text(_gr.make(a["job"], int(a["system"]), b["x0"] - sp, b["x1"] + sp, a.get("zoom") or 5, name=f"grid{a['system']}_bar{a['bar']}.png"))
        return text(_gr.make(a["job"], int(a["system"]), a["xa"], a["xb"], a.get("zoom") or 5))

    @tool("tiles", "Re-cut the listed bar segments of a system (positions within the system, 1-based, e.g. '2,3') at a larger zoom (max 10).",
          S({"job": str, "system": int, "bars": str, "zoom": float}, ["job", "system", "bars"]))
    async def tiles(a):
        info, paths = _ti.make(a["job"], int(a["system"]), a.get("bars") or "all", a.get("zoom"))
        return text(info + "\n" + "\n".join(paths))

    @tool("zoom", "Plain crop of a system between page x values.", S({"job": str, "system": int, "xa": float, "xb": float, "zoom": float}, ["job", "system", "xa", "xb"]))
    async def zoom(a):
        return text(_zo.make(a["job"], int(a["system"]), a["xa"], a["xb"], a.get("zoom") or 3))

    @tool("check", "Bar numbers, voice sums, triplet hints, hard spots and doubts of a reading file.", S({"job": str, "system": int, "file": str}, ["job", "system", "file"]))
    async def check(a):
        return text(_ck.report(_ck.analyse(a["job"], int(a["system"]), a["file"])))

    @tool("physcheck", "Written ledger lines and beam counts against the measured page.", S({"job": str, "system": int, "file": str}, ["job", "system", "file"]))
    async def physcheck(a):
        fl = _pc.analyse(a["job"], int(a["system"]), a["file"])
        return text("\n".join(f["msg"] for f in fl) + f"\nphyscheck done: {len(fl)} flags")

    @tool("render_sys", "Compare image of a system: scan on top, rendering of reading A below. Returns the image path.", S({"job": str, "system": int}, ["job", "system"]))
    async def render_sys(a):
        try:
            return text(_re.run(a["job"], "sys", a["system"])[0])
        except Exception as e:
            return text(f"render failed: {e}")

    @tool("pitchcheck", "Confirms the marks pass changed no note.", S({"job": str, "system": int}, ["job", "system"]))
    async def pitchcheck(a):
        return text(_pk.run(a["job"], int(a["system"]))[1])

    @tool("relayout", "Apply facts.json to the layout and run the page sanity check.", S({"job": str}, ["job"]))
    async def relayout(a):
        n, segs, fixed = _rl.run(a["job"]); pc = _rl.pagecheck(a["job"])
        return text(("relayout fix: " + "; ".join(fixed) + "\n" if fixed else "") + f"bars {n}; segments per system {segs}\n" + "\n".join(pc))

    return create_sdk_mcp_server("omr", tools=[pixdump, grid, tiles, zoom, check, physcheck, render_sys, pitchcheck, relayout])


def _builtin_tools_kw():
    """Only the three built-in file tools are loaded; with tool search off this keeps the fixed context small.
    Older claude-agent-sdk versions have no `tools` option: then the CLI default set is used."""
    import inspect
    from claude_agent_sdk import ClaudeAgentOptions
    return {"tools": ["Read", "Write", "Edit"]} if "tools" in inspect.signature(ClaudeAgentOptions).parameters else {}


try:
    _BUILTIN_TOOLS = _builtin_tools_kw()
except Exception:
    _BUILTIN_TOOLS = {}


RUN_T0 = None            # set by the controller at run start, for the status line


def _status_loop(stop, label, n, done, recs_cost, say, every):
    """Prints a status line every `every` seconds while a stage's agents are working."""
    import time
    t_stage = time.time()
    while not stop.wait(every):
        el = time.time() - (RUN_T0 or t_stage)
        say(f"[status {int(el // 60):02d}:{int(el % 60):02d} elapsed] step: {label} | agents working {n - done[0]}, done {done[0]} of {n}"
            f" | stage time {int(time.time() - t_stage)} s | cost so far this stage ${recs_cost[0]:.2f}")


class UsageLimit(RuntimeError):
    """The Claude login's usage window is exhausted; the run must stop and be resumed later with --from."""


class Runner:
    def __init__(self, job, mode=None, parallel=20):
        self.job = job; self.d = J(job); self.mode = mode or os.environ.get("OMR_RUNNER", "sdk"); self.parallel = parallel
        if self.mode == "sdk":
            try:
                import claude_agent_sdk  # noqa
            except ImportError:
                self.mode = "cli"
        os.environ["OMR_RUNNER"] = self.mode
        self.costs = self.d / "costs.jsonl"

    def _log(self, rec):
        with open(self.costs, "a") as f:
            f.write(json.dumps(rec) + "\n")

    # ------------------------------------------------------------------ SDK backend
    async def _run_sdk(self, prompt_path, model, effort, turns, images, budget_usd, tag):
        from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, ResultMessage, query
        state = {"images": 0, "zooms": 0}
        jobdir = str(self.d)

        async def pre(inp, tool_use_id, ctx):
            name = inp.get("tool_name"); ti = inp.get("tool_input") or {}
            deny = None
            if name == "Read":
                p = str(ti.get("file_path", ""))
                if any(x in p for x in ("reference", ".krn", ".parquet", ".jsonl", ".musicxml")) or (not p.startswith(jobdir) and not p.startswith(str(Path(__file__).parent))):
                    deny = f"reading {p} is not allowed in this job"
                elif p.lower().endswith((".png", ".jpg", ".jpeg")):
                    state["images"] += 1
                    if state["images"] > images + 2:
                        deny = f"image allowance of {images} used up: decide from the pixel dumps and the images already seen"
            if name in ("Write", "Edit") and not str(ti.get("file_path", "")).startswith(jobdir):
                deny = "writing outside the job directory is not allowed"
            if name and name.startswith("mcp__omr__") and name.split("__")[-1] in ("grid", "tiles", "zoom"):
                state["zooms"] += 1
            if deny:
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": deny}}
            return {}
        from omrpipe.lib import claude_bin
        opts = ClaudeAgentOptions(
            cli_path=claude_bin(), system_prompt=SYS, model=MODELS.get(model, model), effort=effort, max_turns=turns, max_budget_usd=budget_usd,
            mcp_servers={"omr": _tools_server(self.job)},
            allowed_tools=["Read", "Write", "Edit", "mcp__omr__pixdump", "mcp__omr__grid", "mcp__omr__tiles", "mcp__omr__zoom", "mcp__omr__check",
                           "mcp__omr__physcheck", "mcp__omr__render_sys", "mcp__omr__pitchcheck", "mcp__omr__relayout"],
            disallowed_tools=["Bash", "WebSearch", "WebFetch", "Task", "Agent", "NotebookEdit", "Glob", "Grep"],
            permission_mode="bypassPermissions", setting_sources=[], cwd=jobdir, max_buffer_size=64 * 1024 * 1024,
            hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[pre])]},
            env={"OMR_JOBS": str(self.d.parent), "OMR_RUNNER": "sdk",
                 # load our tools up front instead of making every agent fetch them with ToolSearch (tested 2026-11-14)
                 "ENABLE_TOOL_SEARCH": "false"},
            **_BUILTIN_TOOLS)
        final = None; result = None; err = None
        try:
            async for msg in query(prompt=f"Follow the instructions in {prompt_path} exactly. Read that file first.", options=opts):
                if isinstance(msg, ResultMessage):
                    result = msg
                elif hasattr(msg, "content"):
                    for c in getattr(msg, "content", []) or []:
                        if getattr(c, "text", None):
                            final = c.text
        except Exception as e:      # a turn cap, a budget cap or a CLI error ends the agent; the pipeline goes on with what it wrote
            err = f"{type(e).__name__}: {str(e)[:200]}"
        rec = dict(tag=tag, model=model, effort=effort, backend="sdk", cost=(result.total_cost_usd if result else 0) or 0,
                   turns=result.num_turns if result else None, usage=result.usage if result else {}, error=bool(err) or (result.is_error if result else True),
                   stop=result.stop_reason if result else (err or "no result"), images=state["images"], zooms=state["zooms"],
                   result=(str(final or (result.result if result else "") or "") + (f" [{err}]" if err else ""))[:600])
        return rec

    # ------------------------------------------------------------------ CLI backend
    def _run_cli(self, prompt_path, model, effort, turns, images, budget_usd, tag):
        from omrpipe.lib import claude_bin
        cmd = [claude_bin() or "claude", "-p", f"Follow the instructions in {prompt_path} exactly. Read that file first.", "--model", MODELS.get(model, model),
               "--output-format", "json", "--system-prompt", SYS, "--tools", "Read,Write,Edit,Bash", "--allowedTools", "Read,Write,Edit,Bash",
               "--permission-mode", "bypassPermissions", "--strict-mcp-config", "--setting-sources", "", "--effort", str(effort), "--max-turns", str(turns)]
        env = {**os.environ, "OMR_JOBS": str(self.d.parent), "OMR_RUNNER": "cli", "ENABLE_TOOL_SEARCH": "false"}
        out = {}
        for attempt in range(2):
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=2400, stdin=subprocess.DEVNULL, env=env, cwd=str(self.d))
            try:
                out = json.loads(r.stdout); break
            except Exception:
                out = {"result": (r.stdout + r.stderr)[-400:], "total_cost_usd": 0, "is_error": True}
        return dict(tag=tag, model=model, effort=effort, backend="cli", cost=out.get("total_cost_usd", 0), turns=out.get("num_turns"),
                    usage=out.get("usage", {}), error=out.get("is_error", False), images=None, zooms=None, result=str(out.get("result", ""))[:600])

    def run_one(self, prompt_path, model="sonnet", effort="high", turns=15, images=6, budget_usd=None, tag=""):
        t0 = time.time()
        try:
            if self.mode == "sdk":
                rec = asyncio.run(self._run_sdk(str(prompt_path), model, effort, turns, images, budget_usd, tag or os.path.basename(str(prompt_path))))
            else:
                rec = self._run_cli(str(prompt_path), model, effort, turns, images, budget_usd, tag or os.path.basename(str(prompt_path)))
        except Exception as e:
            rec = dict(tag=tag or os.path.basename(str(prompt_path)), model=model, effort=effort, backend=self.mode, cost=0, turns=None, usage={},
                       error=True, stop=f"runner error: {type(e).__name__}", images=None, zooms=None, result=str(e)[:600])
        rec["seconds"] = round(time.time() - t0); rec["prompt"] = str(prompt_path); rec["when"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self._log(rec)
        return rec

    def run_all(self, jobs, label, say=print):
        """jobs: list of dicts with prompt, model, effort, turns, images, budget_usd, tag"""
        import time
        t0 = time.time(); n = len(jobs)
        if os.environ.get("OMR_DRY_RUN"):
            say(f"DRY RUN, stage {label}: would start {n} agents; prompts written:")
            for j in jobs:
                say(f"  {j.get('tag','')}: model {j.get('model')}, effort {j.get('effort')}, turns {j.get('turns')}, images {j.get('images')} -> {j['prompt']}")
            raise SystemExit(0)
        say(f"STAGE {label}: {n} agents started in parallel ({min(self.parallel, max(1, n))} at a time): " + ", ".join(j.get("tag", "") for j in jobs))

        import threading
        done = [0]; cost = [0.0]; lock = threading.Lock(); stop = threading.Event()

        def one(j):
            r = self.run_one(j["prompt"], j.get("model", "sonnet"), j.get("effort", "high"), j.get("turns", 15), j.get("images", 6), j.get("budget_usd"), j.get("tag", ""))
            with lock:
                done[0] += 1; cost[0] += r["cost"] or 0
            say(f"  {r['tag']}: {'ERROR ' if r['error'] else ''}{r['turns'] or 0} turns, ${(r['cost'] or 0):.2f}, {int(time.time() - t0)} s  ({done[0]} of {n} done)")
            return r
        hb = threading.Thread(target=_status_loop, args=(stop, label, n, done, cost, say, int(os.environ.get("OMR_STATUS_SECS", "30"))), daemon=True)
        hb.start()
        try:
            with cf.ThreadPoolExecutor(min(self.parallel, max(1, n))) as ex:
                recs = list(ex.map(one, jobs))
        finally:
            stop.set()
        c = sum(r["cost"] or 0 for r in recs); err = [r["tag"] for r in recs if r["error"]]
        say(f"STAGE {label}: {len(recs)} agents, ${c:.2f}, {sum(r['turns'] or 0 for r in recs)} turns" + (f"; errors {err}" if err else ""))
        lim = [r for r in recs if "hit your" in (str(r.get("stop", "")) + str(r.get("result", ""))) and "limit" in (str(r.get("stop", "")) + str(r.get("result", "")))]
        if lim:
            raise UsageLimit(str(lim[0]["stop"])[:160])
        return recs
