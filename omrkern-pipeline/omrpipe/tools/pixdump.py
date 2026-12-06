"""pixdump: native pixels of a bar (or a column window) as text, rows tagged with the measured staff and
ledger pitches. The measuring tool: line or space, ledger count, beam thickness, dots, hollow heads.

    pixdump JOB SYSTEM BAR [--staff a|b] [--around X [--half 14]] [--x XA XB] [--step 1]

One character per pixel ('#' dark, '+' mid, '.' light, ' ' white). The row tag names the pitch of a
staff line or ledger position for the clef of that staff at the system start (inside a clef change
count lines yourself). 'L1 E2' = first ledger line below (measured where a printed stroke exists in
this window, '~' when extrapolated from the staff spacing). The first line gives page x of every 10th column.
Beam reference: one beam on this page is about BEAM px thick (printed in the header).
"""
from __future__ import annotations

import argparse
import sys

import numpy as np

from omrpipe.lib import LET, bar_of, ledger_y, lines_at, load, step_y
from omrkern.prepare import pitch_name


def dump(job, S, bar, staff=None, around=None, half=None, xr=None, step=1, context=3):
    d, L, g = load(job); sp = L["spacing"]; s, b = bar_of(L, S, bar)
    half = half if half is not None else int(sp * 1.5)
    if around is not None:
        xa, xb = int(around - half), int(around + half) + 1
    elif xr:
        xa, xb = int(xr[0]), int(xr[1]) + 1
    else:
        xa, xb = int(b["x0"] - sp * 0.3), int(b["x1"] + sp * 0.3) + 1
    xa, xb = max(0, xa), min(g.shape[1], xb)
    staves = s["staves"] if staff is None else [s["staves"][LET.index(staff)]]
    clefs = s.get("clefs") or ["G2"] * len(s["staves"])
    xc = (xa + xb) / 2
    tags = {}
    for si, st in enumerate(s["staves"]):
        if staff is not None and st is not staves[0]:
            continue
        clef = clefs[si] if si < len(clefs) else "G2"
        Lx = lines_at(st, xc)
        for k in range(5):
            tags[int(round(Lx[k]))] = f"{LET[si]} {pitch_name(clef, 2 * (4 - k))} line"
        for stp in list(range(-2, -2 * context - 1, -2)) + list(range(10, 10 + 2 * context, 2)):
            y = ledger_y(L, s, si, xc, stp)
            mark = "" if y is not None else "~"
            if y is None:
                y = step_y(st, xc, stp)
            n = (stp - 8) // 2 if stp > 8 else (-stp) // 2
            tags.setdefault(int(round(y)), f"{LET[si]} {pitch_name(clef, stp)} L{n}{mark}")
    ys = sorted(tags)
    if staff is None:
        y0, y1 = min(ys) - 2, max(ys) + 3
    else:
        st = staves[0]; Lx = lines_at(st, xc)
        y0, y1 = int(Lx[0] - sp * (context + 0.5)), int(Lx[4] + sp * (context + 0.5))
    y0, y1 = max(0, y0), min(g.shape[0], y1)
    # trim blank margins: keep from 2 rows above the first ink row to 2 rows below the last
    ink = np.where((g[y0:y1, xa:xb] < 150).any(axis=1))[0]
    if len(ink):
        y0, y1 = y0 + max(0, ink[0] - 2), y0 + min(y1 - y0, ink[-1] + 3)
    out = [f"pixdump job {job} system {S} bar {bar} x {xa}-{xb - 1} y {y0}-{y1 - 1} step {step}; staff space {sp:.1f} px; one beam about {L.get('beam_px') or '?'} px; '#'<110 '+'<150 '.'<190"]
    cols = range(xa, xb, step)
    out.append("      " + "".join((str((x // 10) % 10) if x % 10 == 0 else " ") for x in cols))
    out.append("      " + "".join((str((x // 100) % 10) if x % 100 == 0 else " ") for x in cols))
    a = g.astype(int)
    for y in range(y0, y1):
        row = "".join("#" if a[y, x] < 110 else "+" if a[y, x] < 150 else "." if a[y, x] < 190 else " " for x in cols)
        out.append(f"{y:5d} {row}  {tags.get(y, '')}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pixdump")
    ap.add_argument("job"); ap.add_argument("system", type=int); ap.add_argument("bar", type=int)
    ap.add_argument("--staff"); ap.add_argument("--around", type=float); ap.add_argument("--half", type=int)
    ap.add_argument("--x", nargs=2, type=float); ap.add_argument("--step", type=int, default=1)
    a = ap.parse_args(argv)
    print(dump(a.job, a.system, a.bar, a.staff, a.around, a.half, a.x, a.step))


if __name__ == "__main__":
    main()
