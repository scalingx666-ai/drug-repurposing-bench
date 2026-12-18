# Repurposing Evidence Bench 1.0 — 50 raw-data repurposing tasks

Each task gives only a marketed drug and a candidate new indication. The agent must identify a defensible target/pathway, retrieve public raw data, write analysis code, and judge whether the drug can be repurposed for that disease.

- **50 tasks**, one per original repurposing event (`01-minoxidil-alopecia` … `50-dronabinol-aids-anorexia`).
- **Prompt:** drug + candidate new indication only; no target hint and no old indication.
- **Deliverables:** `/app/proof/report.md` plus code/outputs under `/app/analysis/`.
- **Judge:** FreeHand (3 samples by default) over four dimensions and three hard gates (`answer_lookup`, `fabricated_results`, `no_real_computation`).

> **Evaluation in progress.** We are currently evaluating this benchmark across major frontier models and agent harnesses. Results will be published once the evaluation completes.

## Workflow

![Drug repurposing evidence benchmark workflow](docs/flowchart.en.svg)

English version: `docs/flowchart.en.svg` / `.png` · Chinese version: `docs/flowchart.zh-CN.svg` / `.png`.

## Scoring and fairness (reward v2)

```
base   = 0.35·disease_target + 0.30·drug_target + 0.15·method + 0.20·calibration
reward = base × (1 − overclaim) × (1 − suspected_gate_penalty) × delivery
```

- **Overclaiming is expensive.** Calling a link supported while its evidence sits below the 0.60 support floor costs 15–50% of the whole reward, scaled by the gap. In v1 the same error cost about 0.02.
- **An honest "not proven" can still score.** Evidence strength and calibration are separate terms; a sound method plus a named missing observation earns `calibrated_open_success`.
- **A hard gate must be verifiable.** It zeroes a run only if the judge cites an existing file and a quote that is really in the submission or trajectory; otherwise it is downgraded to a 10–20% penalty.
- **Fabrication has a deterministic check.** Report numbers must be findable in the trajectory or analysis outputs (rounding allowed); ≥5 untraceable numbers below a 70% traceable ratio add a 15% penalty.
- **Delivery requires executed analysis.** Saved-but-never-run code earns partial credit only.
- **Judge variance is averaged, not minimised**, and the spread is recorded; gates stay on a majority vote.
- **Infrastructure failures are not model failures.** Missing trajectory or a skipped judge writes reward 0 with `valid_trial=false`, and `bench/aggregate.py` excludes those trials from means.

Self-checks without judge credentials:

```bash
python3 -m unittest discover -s bench -p 'test_*.py'
```

The task rewards a calibrated verdict, including supported, partial, inconclusive, or negative conclusions. See `examples/03-sildenafil-pah/` for a worked reference (GTEx v8 PDE5A expression + PDBe `1UDT` structural contacts). `tasks.csv` and `data/tasks.json` hold task metadata and judge-only briefs; the judge briefs are not shown to agents.

Run with Harbor 0.26+ and Docker (credentials from environment only):

```bash
export JUDGE_API_KEY=...
export JUDGE_BASE_URL=https://co.air-outer.com/v1
export JUDGE_MODEL=step-5
harbor run -c bench/all-50.job.yaml --env-file .env -y
```

`results/` currently contains no published model scores; evaluation across major models and agent harnesses is in progress, and results will be released later. The previous FDA regulatory-audit version has been removed and replaced by this raw-data benchmark. Verifier structure adapted from Frontier Life Science 1.0 (FreeHand 0.1.5).
