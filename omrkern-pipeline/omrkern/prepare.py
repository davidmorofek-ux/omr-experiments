"""Clef tables shared by the encoder and the measurement tools.

The notehead detector of the earlier omrkern `prepare` step is not part of this package: at 150 dpi
it merged chord heads and landed half a step off (page 4 runs A and C both dropped it). Pitches are
written by the readers from measured staff and ledger positions and spelled by the encoder.
"""
from __future__ import annotations

NAMES = "CDEFGAB"
# diatonic index (octave*7+letter) of the BOTTOM staff line for each clef
CLEF_BASE = {"G2": 4 * 7 + 2, "F4": 2 * 7 + 4, "C1": 4 * 7 + 0, "C2": 3 * 7 + 5, "C3": 3 * 7 + 3,
             "C4": 3 * 7 + 1, "G2_8vb": 3 * 7 + 2}


def pitch_name(clef: str, step: int) -> str:
    d = CLEF_BASE[clef] + step
    return f"{NAMES[d % 7]}{d // 7}"


def step_of_pitch(clef: str, letter: str, octave: int) -> int:
    return NAMES.index(letter) + 7 * octave - CLEF_BASE[clef]
