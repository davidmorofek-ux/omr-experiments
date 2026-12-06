#!/usr/bin/env python3
"""omr.py: run the omrkern pipeline as a plain Python script from this folder.

    python3 omr.py doctor
    python3 omr.py run score.pdf --page 4 --level good
    python3 omr.py run score.pdf --page 4 --level excellent --page-readers 2
    python3 omr.py run score.pdf --page 4 --from 3          (resume after a stop)
    python3 omr.py score JOB reference.krn
    python3 omr.py upload JOB                               (upload the job's results to the git repository again)
    python3 omr.py report JOB
    python3 omr.py pixdump JOB S BAR | grid | tiles | zoom  (the measurement tools)

Nothing is installed: this file puts its own folder on sys.path and calls omrpipe.cli.
Jobs go to $OMR_JOBS, default ./omr_jobs next to this file.
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("OMR_JOBS", str(HERE / "omr_jobs"))

from omrpipe.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
