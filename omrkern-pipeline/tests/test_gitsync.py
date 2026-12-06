"""Results upload (omrpipe/gitsync.py) against a temporary repository and remote. No network, no agents."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from omrpipe import gitsync  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def git(cwd, *args):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """A bare remote with one commit and a clone of it."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(remote), str(clone)], check=True, capture_output=True)
    git(clone, "config", "user.name", "Test"); git(clone, "config", "user.email", "test@example.com")
    git(clone, "checkout", "-q", "-B", "main")
    (clone / "README.md").write_text("repo\n"); git(clone, "add", "README.md"); git(clone, "commit", "-q", "-m", "first")
    git(clone, "push", "-q", "-u", "origin", "main")
    return remote, clone


def archive(tmp_path, name="2026-12-06_1410_score_p4_fable_low"):
    a = tmp_path / "Runs" / name
    (a / "systems").mkdir(parents=True); (a / "images").mkdir(); (a / "prompts").mkdir()
    (a / "summary.md").write_text("# Run score_p4\n"); (a / "page.krn").write_text("**kern\n*-\n")
    (a / "manifest.json").write_text(json.dumps(dict(level="fable_low", agents=7, actual_usd=6.5)))
    (a / "prompts" / "read_s1A.md").write_text("prompt\n")
    (a / "systems" / "system_01.png").write_bytes(b"\x89PNG system")
    (a / "images" / "layout_1.png").write_bytes(b"\x89PNG page")
    return a


def cfg(clone, **kw):
    return dict(gitsync.DEFAULTS, repo_dir=str(clone), **kw)


def remote_files(remote, tmp_path, tag):
    out = tmp_path / f"check_{tag}"
    subprocess.run(["git", "clone", "-q", str(remote), str(out)], check=True, capture_output=True)
    return sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file() and ".git/" not in p.as_posix() + "/")


def test_upload_commits_and_pushes(repo, tmp_path):
    remote, clone = repo; a = archive(tmp_path)
    ok, msg = gitsync.upload(a, cfg(clone))
    assert ok is True and "uploaded" in msg, msg
    files = remote_files(remote, tmp_path, "a")
    base = f"runs/{a.name}/"
    assert base + "summary.md" in files and base + "page.krn" in files and base + "prompts/read_s1A.md" in files
    assert base + "systems/system_01.png" in files          # the image of every system goes up by default
    assert base + "images/layout_1.png" not in files         # the full-page images do not
    assert "fable_low, 7 agents, $6.50" in git(clone, "log", "-1", "--format=%s")


def test_second_upload_adds_only_what_changed(repo, tmp_path):
    remote, clone = repo; a = archive(tmp_path)
    assert gitsync.upload(a, cfg(clone))[0] is True
    ok, msg = gitsync.upload(a, cfg(clone))
    assert ok is True and "already" in msg
    (a / "score.json").write_text("{}")                      # what `omr score` adds later
    ok, msg = gitsync.upload(a, cfg(clone), message="Score for run")
    assert ok is True and "uploaded" in msg
    assert f"runs/{a.name}/score.json" in remote_files(remote, tmp_path, "b")
    assert git(clone, "rev-list", "--count", "HEAD") == "3"


def test_images_settings(repo, tmp_path):
    remote, clone = repo
    a = archive(tmp_path, "run_all"); b = archive(tmp_path, "run_none")
    assert gitsync.upload(a, cfg(clone, images="all"))[0] is True
    assert gitsync.upload(b, cfg(clone, images="none"))[0] is True
    files = remote_files(remote, tmp_path, "c")
    assert "runs/run_all/images/layout_1.png" in files and "runs/run_all/systems/system_01.png" in files
    assert not [f for f in files if f.startswith("runs/run_none/") and f.endswith(".png")]
    assert "runs/run_none/page.krn" in files


def test_unrelated_local_changes_stay_out_of_the_commit(repo, tmp_path):
    remote, clone = repo; a = archive(tmp_path)
    (clone / "notes.txt").write_text("work in progress\n"); git(clone, "add", "notes.txt")
    assert gitsync.upload(a, cfg(clone))[0] is True
    assert "notes.txt" not in remote_files(remote, tmp_path, "d")
    assert "notes.txt" in git(clone, "status", "--porcelain")


def test_push_after_the_remote_moved_on(repo, tmp_path):
    remote, clone = repo; a = archive(tmp_path)
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(remote), str(other)], check=True, capture_output=True)
    git(other, "config", "user.name", "Other"); git(other, "config", "user.email", "other@example.com")
    (other / "elsewhere.txt").write_text("x\n"); git(other, "add", "."); git(other, "commit", "-q", "-m", "elsewhere"); git(other, "push", "-q")
    ok, msg = gitsync.upload(a, cfg(clone))
    assert ok is True and "uploaded" in msg, msg
    files = remote_files(remote, tmp_path, "e")
    assert "elsewhere.txt" in files and f"runs/{a.name}/page.krn" in files


def test_not_a_clone_and_switched_off(tmp_path):
    a = archive(tmp_path); plain = tmp_path / "plain"; plain.mkdir()
    ok, msg = gitsync.upload(a, cfg(plain))
    assert ok is False and "not inside a git clone" in msg
    assert gitsync.upload(a, cfg(plain, enabled=False)) == (None, "")


def test_push_off_commits_only(repo, tmp_path):
    remote, clone = repo; a = archive(tmp_path)
    ok, msg = gitsync.upload(a, cfg(clone, push=False))
    assert ok is True and "push is off" in msg
    assert not [f for f in remote_files(remote, tmp_path, "f") if f.startswith("runs/")]
