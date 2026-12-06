"""omr doctor: checks the machine, the renderer, the model access and the encoder before a run."""
from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def check():
    rows = []; ok_all = True

    def row(name, ok, note=""):
        nonlocal ok_all
        ok_all &= bool(ok) or name.startswith("optional")
        rows.append(f"  [{'ok' if ok else 'MISSING'}] {name}" + (f": {note}" if note else ""))
    for mod in ("cv2", "numpy", "scipy", "PIL", "yaml"):
        try:
            importlib.import_module(mod); row(mod, True)
        except ImportError:
            row(mod, False, "pip install opencv-python-headless numpy scipy pillow pyyaml")
    try:
        import verovio
        tk = verovio.toolkit(); res = os.path.join(os.path.dirname(verovio.__file__), "data")
        if not os.path.isfile(os.path.join(tk.getResourcePath() or "", "Bravura.xml")) and os.path.isfile(os.path.join(res, "Bravura.xml")):
            tk.setResourcePath(res)
        fonts = os.path.isfile(os.path.join(tk.getResourcePath() or "", "Bravura.xml"))
        row("verovio", fonts, "renderer, fonts at " + (tk.getResourcePath() or "?") if fonts else "installed but its font resources (verovio/data/Bravura.xml) were not found; set VEROVIO_RESOURCES")
    except ImportError:
        from omrpipe.fallback import JS
        row("optional verovio", JS.exists() and shutil.which("node") and shutil.which("rsvg-convert"), "renderer; else `omr fallback-setup` (needs node and rsvg-convert)")
    svg = None
    try:
        importlib.import_module("cairosvg"); svg = "cairosvg"
    except (ImportError, OSError):
        if importlib.util.find_spec("fitz"):
            svg = "PyMuPDF"
        elif shutil.which("rsvg-convert"):
            svg = "rsvg-convert"
    row("svg to png", svg, svg or "pip install pymupdf (cairosvg needs the native cairo library, usually missing on Windows)")
    fitz = importlib.util.find_spec("fitz") is not None
    pop = shutil.which("pdfimages") and shutil.which("pdftoppm")
    row("pdf reader" if (pop or fitz) else "pdf reader", pop or fitz,
        "poppler-utils (pdfimages, pdftoppm)" if pop else ("PyMuPDF" if fitz else "pip install pymupdf (or poppler-utils)"))
    sdk = importlib.util.find_spec("claude_agent_sdk") is not None
    row("claude-agent-sdk", sdk, "" if sdk else "pip install claude-agent-sdk (runner falls back to `claude -p`)")
    from omrpipe.lib import claude_bin
    cli = claude_bin()
    row("claude CLI", cli, (subprocess.run([cli, "--version"], capture_output=True, text=True).stdout.strip() + f" ({cli})") if cli else "irm https://claude.ai/install.ps1 | iex (Windows) or curl -fsSL https://claude.ai/install.sh | bash")
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        row("credential", True, "ANTHROPIC_API_KEY set: runs are billed to this key (pay per use, no usage windows)")
    else:
        logged = False
        if cli:
            try:
                r = subprocess.run([cli, "-p", "Reply with the single word ok.", "--output-format", "json", "--max-turns", "1", "--model", "haiku"],
                                   capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
                j = json.loads(r.stdout); logged = not j.get("is_error")
                note = (f"Claude login found (subscription usage; test call ${j.get('total_cost_usd', 0):.4f} API-equivalent)" if logged else
                        f"the Claude CLI answered with an error: {str(j.get('result') or '')[:100]}. Agents cannot run here: use a computer where `claude` is logged in, or set ANTHROPIC_API_KEY (pay per use)")
            except Exception as e:
                note = f"no working login ({str(e)[:80]}): run `claude` once and log in, or set ANTHROPIC_API_KEY; if claude.exe lives elsewhere set OMR_CLAUDE to its full path"
        else:
            note = "no CLI, no key"
        row("credential", logged, note if logged else note)
    # results upload to git (optional: a run never depends on it)
    try:
        from omrpipe import gitsync
        gc = gitsync.config()
        if not gc.get("enabled"):
            row("optional results upload", True, "off (git_results.enabled in omr_config.yaml, or OMR_GIT=0)")
        else:
            root, why = gitsync.find_repo(gc)
            if root is None:
                row("optional results upload", False, f"{why}; runs still work, results stay on this computer")
            else:
                url = gitsync.remote_url(root)
                _, br, _ = gitsync._git(root, "rev-parse", "--abbrev-ref", "HEAD", timeout=30)
                row("optional results upload", True, f"runs go to {root / str(gc['folder'])}, pushed to {url or 'no remote named origin'} (branch {br})")
    except Exception as e:
        row("optional results upload", False, str(e)[:100])
    # encoder tests
    try:
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(Path(__file__).resolve().parent.parent / "tests")],
                           capture_output=True, text=True, timeout=300, env=env, encoding="utf-8", errors="replace")
        out = (r.stdout + "\n" + r.stderr).strip().splitlines()
        summary = next((l for l in reversed(out) if "passed" in l or "failed" in l or "error" in l.lower()), out[-1] if out else "")
        row("encoder tests", r.returncode == 0 or ("passed" in summary and "failed" not in summary), summary[:120])
    except Exception as e:
        row("encoder tests", False, str(e)[:100])
    print("omr doctor:"); print("\n".join(rows))
    from omrpipe.controller import LEVELS, MAIN_LEVELS
    print("  levels: " + ", ".join(f"{k} (${LEVELS['levels'][k]['budget_per_bar']:.2f}/bar)" for k in MAIN_LEVELS))
    print("  jobs directory: " + os.environ.get("OMR_JOBS", str(Path.cwd() / "omr_jobs")))
    return ok_all
