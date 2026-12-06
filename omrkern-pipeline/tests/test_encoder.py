"""Encoder regression tests: the bug classes that silently cost notes in earlier runs."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from omrkern.encode import encode  # noqa: E402
from omrkern.reading import parse_reading  # noqa: E402
from omrkern.score import parse_kern  # noqa: E402


def layout(tmp_path, nbars=2, staves=2):
    bars = [dict(n=i + 1, x0=100.0 * i, x1=100.0 * (i + 1), barline=dict(kind="single", repeat=[])) for i in range(nbars)]
    L = dict(spacing=10.0, default_clefs=["G2", "F4"][:staves], heads=[], accidentals=[], image="x", deskewed="x",
             systems=[dict(n=1, x0=0, x1=100.0 * nbars, staves=[dict(index=i, lines=[0, 10, 20, 30, 40]) for i in range(staves)], bars=bars, key_signature=[])])
    p = tmp_path / "layout.json"; p.write_text(json.dumps(L)); return str(p)


def enc(tmp_path, reading, nbars=2, staves=2, profile="full"):
    kern, F = encode(layout(tmp_path, nbars, staves), reading, convention=profile)
    errs = [f for f in F.items if f["level"] == "ERROR"]
    return kern, errs


def test_grace_runs_keep_every_note(tmp_path):
    r = "key 0\nmeter 2/4\nbar 1\n  a: q16:=D5 q16:=E5 q16:=F5 4:=G5 4:=A5\n  b: 2:=C3\nbar 2\n  a: 2:=C5\n  b: 2:=C3\n"
    kern, errs = enc(tmp_path, r)
    assert not errs
    lines = [l for l in kern.splitlines() if "q" in l]
    assert len(lines) == 3, kern


def test_chord_per_head_ties(tmp_path):
    r = "key 0\nmeter 2/4\nbar 1\n  a: 4:=F4[+=A4 4:=F4]+=A4\n  b: 2:=C3\nbar 2\n  a: 2:=C5\n  b: 2:=C3\n"
    kern, errs = enc(tmp_path, r)
    assert not errs
    assert "4f[ 4a" in kern and "4f] 4a" in kern, kern


def test_key_change_and_accidental_carry(tmp_path):
    r = "key 1-\nmeter 2/4\nkey 4- @2\nbar 1\n  a: 4:=B4 4:=B4\n  b: 4:=E#3 4:=E3\nbar 2\n  a: 4:=D5 4:=Dn5\n  b: 2:=C3\n"
    kern, errs = enc(tmp_path, r)
    assert not errs
    bars = parse_kern(kern)
    a1 = sorted(n[1] for n in bars[0][1]["notes"]); b1 = sorted(n[1] for n in bars[0][0]["notes"])
    assert a1 == ["B-4", "B-4"], a1            # key signature applied
    assert b1 == ["E#3", "E#3"], b1            # printed sharp carried through the bar
    a2 = sorted(n[1] for n in bars[1][1]["notes"])
    assert a2 == ["D-5", "D5"], a2             # new key from bar 2, explicit natural respected


def test_inline_clef_change(tmp_path):
    r = "key 0\nmeter 2/4\nbar 1\n  a: 2:=C5\n  b: 4:=C3 *clefG2 4:=E4 *clefF4\nbar 2\n  a: 2:=C5\n  b: 2:=C3\n"
    kern, errs = enc(tmp_path, r)
    assert not errs
    assert kern.count("*clefG2") >= 2 and kern.count("*clefF4") >= 2, kern


def test_two_voices_split_and_merge(tmp_path):
    r = "key 0\nmeter 2/4\nbar 1\n  a1: 4:=E5 4:=F5\n  a2: 2:=C5\n  b: 2:=C3\nbar 2\n  a: 2:=C5\n  b: 2:=C3\n"
    kern, errs = enc(tmp_path, r)
    assert not errs
    assert "*^" in kern and "*v" in kern, kern
    bars = parse_kern(kern)
    assert len(bars[0][1]["notes"]) == 3


def test_bar_sum_error_is_flagged_not_repaired(tmp_path):
    r = "key 0\nmeter 2/4\nbar 1\n  a: 4:=C5\n  b: 2:=C3\nbar 2\n  a: 2:=C5\n  b: 2:=C3\n"
    kern, errs = enc(tmp_path, r)
    assert errs and any("lasts" in e["msg"] for e in errs)
    assert "r" not in [t for l in kern.splitlines() for t in l.split("\t") if t.endswith("r")]


def test_doubt_and_evidence_lines_are_parsed():
    r = "key 0\nmeter 2/4\nbar 3\n  a: 4:=C5 4:=D5\n  // b3 conf=M\n  // b3 ev: C5 head on the ledger stroke at y 120\n  // doubt b3 a 2: chosen D5 alt E5 why head touches the line\n"
    R = parse_reading(r)
    assert R.doubts and R.doubts[0]["bar"] == 3 and R.doubts[0]["chosen"] == "D5" and R.doubts[0]["alt"] == "E5"
    assert 3 in R.evidence


def test_polish_profile_drops_dynamics_and_articulation(tmp_path):
    r = "key 0\nmeter 2/4\nbar 1\n  a: <p> 4:=C5' 4:=D5^\n  b: 2:=C3\nbar 2\n  a: 2:=C5\n  b: 2:=C3\n"
    kern, errs = enc(tmp_path, r, profile="polish")
    assert "**dynam" not in kern and "'" not in kern and "^" not in kern
    kern2, _ = enc(tmp_path, r, profile="full")
    assert "**dynam" in kern2 and "4cc'" in kern2
