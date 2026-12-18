# AGENTS.md

This repository is a 50-task Harbor benchmark for raw-data drug-repurposing evidence.

- Each top-level task directory contains `instruction.md`, `task.toml`, `environment/Dockerfile`, and `tests/` (FreeHand rubric, source policy, verifier).
- `bench/build_tasks.py` regenerates all task directories and metadata from `data/tasks.json` and the curated table in the script. Edit the script for structural changes, then rerun it.
- Never put API keys or judge credentials in the repository; use environment variables or an external env file.
- Do not fabricate rollouts or scores. Real trial outputs go under `results/` only after running Harbor.
- Judge-only briefs in `tests/rubric.toml` and `data/tasks.json` must not be copied into `instruction.md`.
