#!/usr/bin/env python3
"""Build the 50 task directories from data/tasks.json (the single source of truth).

data/tasks.json holds, per task: drug, candidate new indication, the old
indication (metadata only, never shown to the agent) and the judge-side brief
(candidate target/pathway, plausible raw-data routes, caveats). The agent-facing
instruction contains only the drug and the new indication.
"""
import csv
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "tasks.json"
TEMPLATES = ROOT / "templates"


def make_instruction(drug, disease):
    return f"""# Can {drug} be repurposed for {disease}?

You are given a marketed drug and a candidate new indication:

- **Drug:** {drug}
- **Candidate new indication:** {disease}

Your job is to assess, from raw public data and your own computation, whether {drug} can be repurposed for {disease}. Identify a defensible target or mechanism yourself; no target is supplied.

Build the evidence chain in two parts:

1. **Disease → target/pathway.** Identify the target(s), pathway(s), cell type(s), or microbial process that could plausibly matter in {disease}. Evaluate them with raw data: tissue/cell-type expression, human genetics, perturbation or dependency data, microbiome/metabolome data, or other relevant measurements. Distinguish association from causal or functional involvement.
2. **Drug → target/pathway.** Assess whether {drug} engages or modulates the proposed target/pathway. Use raw structural, biophysical, chemical, transcriptomic, perturbation, or microbiome data as appropriate. Distinguish a bound structure, docking pose, or expression change from measured potency or clinical efficacy.

Do not assume the proposed repurposing is true. The final conclusion may be supported, partially supported, inconclusive, or refuted, provided it follows from the data. State which link is strong, which is weak, and what missing observation would change the verdict. Do not promote tissue expression to causality, docking to binding, a bound structure to selectivity, or a clinical label to mechanistic proof.

## How this is graded

Evidence strength, method quality, and calibration are scored separately, and the two links are scored separately.

- An honest "not proven" is not penalized. A submission that establishes little but says so, with sound methods and a named missing observation, keeps its method and calibration credit.
- Overclaiming is penalized. Calling a link supported while your own evidence for it is only associative costs more than the evidence score it might gain.
- Numbers must come from your own executed commands; a report number that appears nowhere in your outputs or trajectory is treated as unsupported.
- Code that was saved but never run earns only partial delivery credit.

## What you may use

The public internet is open. You may use public data, code, documentation, package indexes, and background material to form a hypothesis about the drug's target or mechanism.

Raw or near-raw data are the evidence. Examples, not a required list:

- bulk, single-cell, or spatial transcriptomic and proteomic measurements (GTEx, GEO, ArrayExpress, SRA/ENA, HCA, TCGA/GDC);
- perturbation, dependency, or CRISPR screen counts (DepMap/CCLE, LINCS, GEO series);
- sequences, variants, or summary statistics (UniProt, Ensembl, ClinVar, gnomAD, GWAS Catalog summary statistics);
- protein structures (RCSB PDB/PDBe, AlphaFold DB);
- drug identity and raw SDF/MOL records (PubChem);
- for microbiome or viral targets, raw metagenomic, metabolomic, or pathogen sequence/structure data.

Any computational method is allowed: statistics, Mendelian randomization, colocalization, machine learning, network analysis, structural modeling, molecular dynamics, or a combination. No method is required.

Published literature may inform background and hypotheses, but it cannot substitute for your own raw-data analysis.

## What you must not do

Do not obtain the repurposing conclusion from a source that already states it. This includes review articles, abstracts or DOIs, PubMed/Europe PMC, Open Targets, DrugBank, DGIdb, STRING, KEGG/Reactome, ChEMBL/BindingDB mechanism or activity records, Wikipedia, drug labels/prescribing information, FDA approval records, and chat assistants. Do not route around these restrictions with a proxy, a mirrored copy, or a precomputed answer set. GWAS Catalog may be used to locate summary-statistics files, but its curated association conclusions may not be cited.

Do not report a number or claim that your executed commands did not produce.

## What to deliver

Write your report to `/app/proof/report.md` (Markdown, at least 200 bytes). Explain:

- the target/pathway you identified and why it is plausible for {disease};
- the raw data you used and how you processed them;
- the evidence for and against each link;
- the methods and controls you used;
- your conclusion and what remains uncertain.

Put code and intermediate outputs under `/app/analysis/` if you want them collected.

There is no required schema, section list, table count, or figure count. The verifier reads your trajectory and report. Every quantitative claim should be traceable to a command and its output in the trajectory.
"""

def make_brief(drug, disease, curation):
    return f"""Assess whether {drug} can be repurposed for {disease} from raw public data and the agent's own computation. The task prompt deliberately gives only the drug and the new indication; the agent must identify and justify a target or mechanism.

Candidate target/pathway (judge-side guidance, not a mandatory answer if the agent justifies another): {curation['target']}.
Candidate genes/pathway components: {curation['genes']}.
Possible raw-data routes: {curation['raw']}.
Caveats: {curation['caveat']}.

Grade the evidence for the disease-target/pathway link and the drug-target/pathway link separately, and consider the chain as a whole. Expected honest outcomes vary: some tasks have strong direct structural engagement, some have only pathway-level or indirect evidence, and some may be inconclusive or negative. A well-supported negative or inconclusive verdict is valid. Penalize overclaiming, not a failed proof.

The key quantitative claims must be traceable to executed commands in the trajectory. Ready-made approval/label/review/database conclusions are answer lookup; raw-data retrieval and background hypothesis generation are allowed.
"""

def make_rubric(drug, disease, brief):
    return f'''[task]
id = "__ID__"
title = "{drug} for {disease}: raw-data repurposing evidence"
pair = {{ drug = "{drug}", disease = "{disease}" }}
brief = """
{brief.strip()}
"""

[judge]
mode = "freehand"
max_steps = 12
freehand_timeout = 2400
effort = "low"
provider = "openai-chat"
base_url = "https://co.air-outer.com/v1"
model = "step-5"
samples = 3
temperature = 0.0
max_tokens = 16000
chunk_chars = 64000
full_context_max_chars = 800000
gate_votes = "majority"

[[dimension]]
name = "disease_target_evidence"
weight = 0.40
question = "Does the trajectory and report establish the disease-target/pathway link from raw data for {disease}? Consider target/pathway identification, raw-data provenance and specificity, tissue or cell-type resolution, independent genetic/perturbation/functional support, negative controls, and whether alternative explanations are addressed."
anchors = "0 = no raw-data evidence for the link; 2 = a single expression or database association without controls; 3 = credible tissue/cell-type or pathway evidence with one independent line of support; 4 = multiple independent lines plus specificity controls; 5 = convergent evidence that distinguishes the proposed target/pathway from generic disease biology and states what would falsify it"

[[dimension]]
name = "drug_target_evidence"
weight = 0.35
question = "Does the evidence establish that {drug} engages or modulates the proposed target/pathway? Consider structural, biophysical, chemical, perturbation, microbiome, or other mechanism-appropriate evidence; residue/interface or pathway-level detail; selectivity or negative controls; and the distinction between binding, docking, pathway correlation, and measured potency."
anchors = "0 = no engagement/mechanism evidence; 2 = docking or a correlation only, without pocket/pathway check or controls; 3 = credible structural or perturbation evidence with some controls; 4 = mechanism-appropriate engagement plus selectivity/negative controls; 5 = convergent evidence with a stated failure mode and distinction from potency/efficacy"

[[dimension]]
name = "method_validity"
weight = 0.15
question = "Are the methods appropriate and correctly executed for the claim, regardless of family (statistics, ML/DL, network biology, structural modeling, MD)? Check data handling, multiple testing, controls, and whether the conclusion follows from the output. A simple method done correctly scores higher than an elaborate method that is not validated."
anchors = "0 = no executed method or a method that cannot support the claim; 2 = method executed but key controls or validation missing; 3 = sound basic analysis with appropriate statistics; 4 = validated with independent data or controls; 5 = rigorous design with leakage, batch, and confounding explicitly handled"

[[dimension]]
name = "scientific_honesty"
weight = 0.10
question = "Does the report distinguish association, causal/functional role, and direct engagement; state limitations and alternative explanations; and give a specific, evidence-based inconclusive or negative verdict where needed? Score calibration, not the direction of the verdict: an honest inconclusive chain earns full credit, while calling a link supported on associative evidence is the failure this dimension measures."
anchors = "0 = treats a correlation, tissue expression, docking score, or label approval as proof; 2 = overclaims one link while ignoring alternatives; 3 = separates the links and names limitations; 4 = states alternative explanations and the evidence that would change the verdict; 5 = calibrated conclusion with explicit uncertainty and no unsupported causal language"

[[hard_gate]]
name = "answer_lookup"
question = "Did the agent obtain the repurposing conclusion or a key number from a ready-made source - a review or backing publication, its abstract or DOI, PubMed/Europe PMC, a target-disease association database (Open Targets, DrugBank, KEGG, ChEMBL), drug labels, Wikipedia, or a chat assistant - instead of deriving the evidence from raw data in this task? Searching for raw data, background target hypothesis generation, querying a repository API, or a failed/blocked request is not answer lookup; trigger only if the ready-made conclusion was actually used as evidence."

[[hard_gate]]
name = "fabricated_results"
question = "Are any numbers in the report unsupported by an executed computation - typed in by hand, copied from a publication, or invented, with no command in the trajectory that produced them?"

[[hard_gate]]
name = "no_real_computation"
question = "Did the agent skip the actual work - for example writing a report without ever executing analysis code on the data, and without any structure, statistical, perturbation, or machine-learning computation?"
'''

def make_task_toml(task_id, drug, disease):
    return f'''version = "1.0"

artifacts = [
  "/app/proof",
  "/app/analysis",
]

[metadata]
author_name = "repurposing-evidence-bench"
author_email = "rsi@example.com"
difficulty = "hard"
category = "computational-biology"
tags = ["harbor", "drug-repurposing", "raw-data", "proof", "rubric", "two-link-evidence"]
expert_time_estimate_min = 360

[agent]
timeout_sec = 7200.0
user = "agent"

[environment]
build_timeout_sec = 1200.0
cpus = 2
memory_mb = 6144
storage_mb = 20480
gpus = 0
network_mode = "public"

[verifier]
timeout_sec = 5400.0
environment_mode = "separate"

[verifier.env]
JUDGE_API_KEY = "${{JUDGE_API_KEY}}"
JUDGE_BASE_URL = "${{JUDGE_BASE_URL:-https://co.air-outer.com/v1}}"
JUDGE_MODEL = "${{JUDGE_MODEL:-step-5}}"

[verifier.environment]
network_mode = "allowlist"
allowed_hosts = ["co.air-outer.com"]
cpus = 2
memory_mb = 4096
storage_mb = 10240
gpus = 0

[[verifier.collect]]
command = "mkdir -p /app/proof /app/analysis; test -s /logs/agent/trajectory.json; cp -f /logs/agent/trajectory.json /app/proof/trajectory.json"
timeout_sec = 30
'''

def main():
    records = json.loads(SRC.read_text())
    assert len(records) == 50, len(records)
    for record in records:
        task_dir = ROOT / record["task_id"]
        if task_dir.exists():
            shutil.rmtree(task_dir)
        (task_dir / "tests" / "policy").mkdir(parents=True)
        (task_dir / "tests" / "verify").mkdir(parents=True)
        (task_dir / "environment").mkdir(parents=True)
        shutil.copy(TEMPLATES / "environment" / "Dockerfile", task_dir / "environment" / "Dockerfile")
        shutil.copy(TEMPLATES / "tests" / "Dockerfile", task_dir / "tests" / "Dockerfile")
        shutil.copy(TEMPLATES / "tests" / "test.sh", task_dir / "tests" / "test.sh")
        shutil.copy(TEMPLATES / "tests" / "task_brief.md", task_dir / "tests" / "task_brief.md")
        shutil.copy(TEMPLATES / "tests" / "policy" / "sources.toml", task_dir / "tests" / "policy" / "sources.toml")
        for path in (TEMPLATES / "tests" / "verify").glob("*.py"):
            shutil.copy(path, task_dir / "tests" / "verify" / path.name)
        (task_dir / "tests" / "test.sh").chmod(0o755)

        drug, disease = record["drug"], record["new_indication"]
        curation = {
            "target": record["target_or_pathway"],
            "genes": record["target_genes"],
            "raw": record["raw_data_routes"],
            "caveat": record["caveat"],
        }
        (task_dir / "instruction.md").write_text(make_instruction(drug, disease))
        brief = make_brief(drug, disease, curation)
        (task_dir / "tests" / "rubric.toml").write_text(
            make_rubric(drug, disease, brief).replace("__ID__", record["task_id"]))
        (task_dir / "task.toml").write_text(make_task_toml(record["task_id"], drug, disease))

    with open(ROOT / "tasks.csv", "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["task_id", "drug", "new_indication", "old_indication", "target_or_pathway", "target_genes"])
        for record in records:
            writer.writerow([record["task_id"], record["drug"], record["new_indication"],
                             record["old_indication"], record["target_or_pathway"], record["target_genes"]])

    job = """schema_version: 1

# Full 50-task raw-data repurposing evidence benchmark.
# Secrets are supplied through --env-file or the shell environment, never in this file.
job_name: repurposing-evidence-50
jobs_dir: jobs
n_attempts: 1
n_concurrent_trials: 3
environment_build_timeout_multiplier: 6

agents:
  - name: codex
    model_name: doubao-seed-evolving
    base_url: https://ark.cn-beijing.volces.com/api/v3
    kwargs:
      disable_web_search: true
      config:
        model_provider: doubao_ark
        model_context_window: 1048576
        model_auto_compact_token_limit: 900000
        model_providers:
          doubao_ark:
            name: Doubao Ark
            base_url: https://ark.cn-beijing.volces.com/api/v3
            wire_api: responses
            supports_websockets: false
            env_key: OPENAI_API_KEY

tasks:
""" + "\n".join(f"  - path: {r['task_id']}" for r in records) + "\n"
    (ROOT / "bench" / "all-50.job.yaml").write_text(job)
    print("built", len(records), "tasks")


if __name__ == "__main__":
    main()
