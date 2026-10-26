# OMR general reader: new project package

Files for a new claude.ai project that reads any score image or PDF page into Humdrum **kern.

Upload these 3 files from this folder to the new project's knowledge:
- music_reading_handbook_general_v3.yaml : the reading handbook (general edition of v2.9.0)
- RUNBOOK.md : the pipeline stages, commands and orchestrator duties
- omr_code_install.py : all pipeline code in one file; running it writes the code into /home/claude

Paste the description and instructions from PROJECT_INSTRUCTIONS.md into the project settings.

The code/ folder holds the same code as plain files, for reading or version control. It is not needed in the project.

Removed compared with the thesis project: dataset loader (parquet), reference scoring, error views, benchmark split and freeze protocol, Polish output format. These stay in the thesis project.
