"""Results upload: after a run, its archive folder is copied into a git repository, committed and pushed.

The folder that is uploaded is the run archive (see archive.py): summary.md, page.krn, the logs and costs,
the prompts, the readings and the scan-over-rendering image of every system. It lands in

    <repository>/<folder>/<run name>/        e.g.  omr-experiments/runs/2026-12-06_1410_score_p4_fable_low/

Settings are in omr_config.yaml under `git_results` (defaults in DEFAULTS below):

    enabled      true / false. Off for one run with `--no-git` or the environment variable OMR_GIT=0.
    repo_dir     path of a clone of the repository. Empty: the clone that contains this pipeline folder,
                 which is the case after `git clone` of the repository.
    folder       folder inside the repository that receives the runs (default `runs`).
    images       systems (default): the image of every system; all: also the full-page images; none.
    push         true: commit and push. false: commit only, the push is left to you.
    max_file_mb  larger files are left out and named in the message.

The upload uses the git program of this computer and its own login; nothing is stored here. A failed upload never
fails the run: the message says what happened, and `python3 omr.py upload JOB` repeats the upload later.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DEFAULTS = dict(enabled=True, repo_dir="", folder="runs", images="systems", push=True, max_file_mb=25)


def config():
    cfg = dict(DEFAULTS)
    f = HERE / "omr_config.yaml"
    if f.exists():
        import yaml
        cfg.update((yaml.safe_load(open(f, encoding="utf-8")) or {}).get("git_results") or {})
    if os.environ.get("OMR_GIT", "").strip().lower() in ("0", "false", "no", "off"):
        cfg["enabled"] = False
    return cfg


def _git(root, *args, timeout=180):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=timeout, env=env,
                       stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def remote_url(root):
    """The address of the remote `origin`, without any login that is written into it."""
    import re
    _, url, _ = _git(root, "remote", "get-url", "origin", timeout=30)
    return re.sub(r"//[^/@\s]+@", "//", url)


def _last(text):
    lines = [l for l in (text or "").splitlines() if l.strip()]
    return lines[-1][:200] if lines else ""


def find_repo(cfg=None):
    """-> (root of the git clone, None) or (None, why not)."""
    cfg = cfg or config()
    if not shutil.which("git"):
        return None, "git is not installed on this computer"
    start = Path(os.path.expandvars(os.path.expanduser(str(cfg["repo_dir"])))) if cfg.get("repo_dir") else HERE
    if not start.is_dir():
        return None, f"repo_dir {start} does not exist"
    try:
        rc, out, _ = _git(start, "rev-parse", "--show-toplevel", timeout=30)
    except Exception as e:
        return None, f"git could not be run ({str(e)[:80]})"
    if rc != 0 or not out:
        return None, (f"{start} is not inside a git clone: clone the repository and run omr.py from the clone, "
                      "or set git_results.repo_dir in omr_config.yaml to a clone")
    return Path(out), None


def _copy(src: Path, dst: Path, images: str, max_mb: float):
    """Copy the archive folder; returns the names of the files left out because of their size."""
    skipped = []

    def ignore(folder, names):
        rel = Path(os.path.relpath(folder, src))
        at_top = rel == Path(".")
        out = []
        for n in names:
            p = Path(folder) / n
            if p.is_dir():
                # images/ holds the full-page pictures (the same content as systems/, stacked)
                if at_top and ((n == "images" and images != "all") or (n == "systems" and images == "none")):
                    out.append(n)
                continue
            if images == "none" and p.suffix.lower() in (".png", ".jpg", ".jpeg"):
                out.append(n); continue
            if max_mb and p.stat().st_size > max_mb * 1024 * 1024:
                out.append(n); skipped.append((rel / n).as_posix())
        return out
    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)
    return skipped


def _message(arc: Path):
    try:
        m = json.load(open(arc / "manifest.json", encoding="utf-8"))
        return f"Run {arc.name}: level {m.get('level', '?')}, {m.get('agents', '?')} agents, ${float(m.get('actual_usd') or 0):.2f}"
    except Exception:
        return f"Run {arc.name}"


def upload(archive_dir, cfg=None, message=None):
    """Copy one archive folder into the repository, commit it and push it.

    -> (True, message) uploaded or already there; (False, message) not uploaded; (None, "") switched off.
    """
    cfg = dict(DEFAULTS, **(cfg or config()))
    if not cfg.get("enabled"):
        return None, ""
    arc = Path(archive_dir)
    if not arc.is_dir():
        return False, f"no archive folder {arc}"
    root, why = find_repo(cfg)
    if root is None:
        return False, f"results not uploaded: {why}"
    dest = root / str(cfg["folder"]) / arc.name
    rel = dest.relative_to(root).as_posix()
    skipped = []
    try:
        if arc.resolve() != dest.resolve():
            dest.parent.mkdir(parents=True, exist_ok=True)
            skipped = _copy(arc, dest, str(cfg.get("images", "systems")).lower(), float(cfg.get("max_file_mb") or 0))
        rc, _, err = _git(root, "add", "--", rel)
        if rc != 0:
            return False, f"results not uploaded: git add failed ({_last(err)})"
        rc, out, _ = _git(root, "status", "--porcelain", "--", rel)
        note = (f"; left out as too large: {', '.join(skipped)}" if skipped else "")
        if not out:
            return True, f"results already in the repository at {rel}{note}"
        rc, out, err = _git(root, "commit", "-m", message or _message(arc), "--", rel)
        if rc != 0:
            return False, (f"results copied to {dest} but not committed ({_last(err) or _last(out)}); "
                           "if git asks who you are, set user.name and user.email with `git config`")
        _, sha, _ = _git(root, "rev-parse", "--short", "HEAD")
        if not cfg.get("push"):
            return True, f"results committed to {rel} (commit {sha}); push is off in omr_config.yaml{note}"
        rc, out, err = _git(root, "push")
        if rc != 0 and "upstream" in err:            # the branch was never pushed
            rc, out, err = _git(root, "push", "-u", "origin", "HEAD")
        if rc != 0:                                    # the remote moved on: take its commits, then push again
            prc, _, _ = _git(root, "pull", "--rebase", "--autostash")
            if prc != 0:
                _git(root, "rebase", "--abort")        # leave the clone as it was; the commit is kept
            else:
                rc, out, err = _git(root, "push")
            _, sha, _ = _git(root, "rev-parse", "--short", "HEAD")
        if rc != 0:
            return False, (f"results committed to {rel} (commit {sha}) but the push failed ({_last(err)}); "
                           f"run `git push` in {root}, or `python3 omr.py upload` on this job again{note}")
        return True, f"results uploaded to {remote_url(root) or 'the repository'}, folder {rel} (commit {sha}){note}"
    except subprocess.TimeoutExpired:
        return False, f"results not uploaded: git did not answer in time; run `git push` in {root}"
    except Exception as e:      # an upload problem must never fail the run
        return False, f"results not uploaded: {type(e).__name__}: {str(e)[:160]}"


def upload_job(job_dir, cfg=None):
    """Upload the latest archive of a job (the folder named in its manifest.json)."""
    try:
        arc = Path(json.load(open(Path(job_dir) / "manifest.json", encoding="utf-8"))["archive"])
    except Exception:
        return False, f"no run archive recorded for {job_dir}; run the page first"
    return upload(arc, cfg)
