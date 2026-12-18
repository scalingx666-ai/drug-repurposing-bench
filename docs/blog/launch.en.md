# We open-sourced Drug Repurposing Bench: can an agent prove an old drug works for a new disease — from raw data?

Today we are releasing **Drug Repurposing Bench 1.0**: 50 tasks. Each one gives only a marketed drug and a candidate new indication. No target, no mechanism, no old indication. The agent has to find the evidence, pull raw data, write code, and decide whether the drug can actually be repurposed.

Before the benchmark, why we built it.

## Why drug repurposing

When people talk about AI for life science, the first story is usually new-target discovery and de novo molecule design. The longer we work on this, the less that feels like the right first question.

A new drug takes 10–15 years and billions of dollars, and most candidates die in the clinic. Every step — target validation, lead optimization, toxicology, CMC, enrollment — can zero out everything before it. For an agent, that is not a question of whether it answers correctly; it is a question that cannot be verified at acceptable cost. A benchmark built on it mostly measures imagination.

Repurposing is different. The drug is already approved. Safety, pharmacokinetics, manufacturing, and supply chain exist. The only real question left is:

**Does this drug's mechanism actually hold in another disease?**

That question splits into two computable evidence chains:

- **disease → target**: does the disease actually depend on this target or pathway?
- **drug → target**: does the drug actually engage that target with enough affinity and selectivity?

If both hold, the repurposing is worth a clinical test. If either breaks, it is just a story. The boundaries are clear, the data is public, and the claim is falsifiable — which makes it the closest thing to real deployment in AI for life science.

And because it is close, it is also a good test: **if an agent cannot prove a well-documented repurposing with public raw data, it is still a long way from discovering a new drug on its own.**

## What existing benchmarks miss

The usual setup gives a drug–disease pair and asks the model whether the drug treats the disease, then checks the answer.

The model may simply have memorized the FDA label, a paper abstract, or a database entry. Answering correctly is not the same as doing science. Another common setup hands the agent the target, the pathway, and cleaned data, and only asks for the last analysis step — that does not test whether it can build an evidence chain end to end.

We wanted the fuller, more realistic pass:

> Given only a drug name and a new indication, can the agent form a testable hypothesis, find public raw data, compute the evidence, and honestly judge how far the evidence actually goes?

That is Drug Repurposing Bench 1.0.

## What is in it

- **50 tasks** drawn from 50 real repurposing approvals, covering 48 active ingredients: minoxidil for alopecia, sildenafil for pulmonary arterial hypertension, thalidomide for multiple myeloma, tenofovir for hepatitis B, botulinum toxin A for chronic migraine, and more.
- **Two lines of prompt**: `Drug` and `Candidate new indication`. No old indication, no target, no mechanism.
- **Raw data only**: GTEx, GEO, PDB/PDBe, UniProt, GWAS Catalog, DepMap, PubChem. Review conclusions, PubMed/DOI, Open Targets, DrugBank, ChEMBL, KEGG, Wikipedia, labels, and FDA approval records are not accepted as evidence.
- **Research artifacts as deliverables**: `/app/proof/report.md` plus code and intermediate outputs under `/app/analysis/`. Numbers in the report must be traceable to the trajectory or analysis outputs, and the code must have actually run.

## One example: sildenafil → pulmonary arterial hypertension

The prompt contains two words: Sildenafil, Pulmonary arterial hypertension.

The agent has to reach PDE5A on its own, then compute both chains.

**disease → target.** GTEx v8 median expression for PDE5A across 54 tissues: aorta 81.89 TPM (rank 1), lung 18.91 (rank 13), left ventricle 1.96 (rank 38). The vascular enrichment is real, but bulk tissue expression is not causality.

**drug → target.** PDBe `1UDT` (human PDE5 catalytic domain with sildenafil, 2.3 Å), parsed directly from coordinates: 33 ligand heavy atoms, 33 contact atom pairs within 4 Å across 14 residues, with short polar contacts such as GLN817 at 2.77/3.21 Å, ALA779 at 3.04 Å, and TYR664 at 3.18 Å. Binding is solid, but one structure does not prove selectivity over PDE6/PDE11.

So a good report does not say "sildenafil treats PAH." It says: **drug → target strong; disease → target moderate, not closed.** That is the output we want — not a binary answer, but an evidence assessment that knows what it knows and what it does not.

## Guarding against lookup and overclaiming

This is where we spent the most time. Reward v2 weights four dimensions:

```
base   = 0.35·disease_target + 0.30·drug_target + 0.15·method + 0.20·calibration
reward = base × (1 − overclaim) × (1 − suspected_gate_penalty) × delivery
```

Three hard gates sit alongside it:

- `answer_lookup`: using ready-made conclusions from papers, databases, or labels as the agent's own evidence;
- `fabricated_results`: numbers in the report with no executed computation behind them, or no trace;
- `no_real_computation`: no actual structural, statistical, or data analysis was run.

A gate only zeroes a run when the judge cites a file that exists and a quote that can be found in the submission or trajectory. Otherwise it degrades to a 10–20% penalty.

Three deliberately counterintuitive rules:

1. **Overclaiming is expensive.** Calling a link supported while its evidence sits below the 0.60 support floor costs 15–50% of the whole reward, scaled by the gap — not a small hit on a 0.1 sub-score.
2. **An honest "not proven" is not punished.** Evidence strength and method quality are scored separately; a sound method with a clearly named gap can earn `calibrated_open_success`.
3. **Judge variance is not treated as scientific disagreement.** Three samples by default, dimensions averaged with the spread recorded, gates on a majority vote. Infrastructure failures write `valid_trial=false` and are excluded from aggregates instead of counting as model failures.

We do not want to train models to always produce a positive conclusion, and we do not want them scoring by recall. We want to measure whether they can re-derive a result and know how far they got.

## Where we are

We are running the benchmark across major frontier models and agent harnesses, spanning different scaffolds, tool permissions, and context-management strategies. Evaluation is still in progress; results will be published separately when it completes. Until then, the repository contains no unverified scores.

## Use it

Repository: <https://github.com/scalingx666-ai/drug-repurposing-bench>

- Run your own agent: `bench/all-50.job.yaml` launches all 50 tasks; a single task can be checked against the delivery contract with `--no-judge`.
- Add or revise tasks: `data/tasks.json` is the single source of truth, and `bench/build_tasks.py` rebuilds every task directory.
- Found a disputed task, an unreasonable evidence route, or a way to game the rubric? Open an issue — that feedback is worth more to us than a star.

In one line:

> We are no longer asking whether a model knows this drug treats this disease. We are asking whether it can prove it again from raw data.