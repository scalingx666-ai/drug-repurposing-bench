# Can Icosapent ethyl be repurposed for Cardiovascular risk reduction in patients with elevated triglycerides on statin therapy?

You are given a marketed drug and a candidate new indication:

- **Drug:** Icosapent ethyl
- **Candidate new indication:** Cardiovascular risk reduction in patients with elevated triglycerides on statin therapy

Your job is to assess, from raw public data and your own computation, whether Icosapent ethyl can be repurposed for Cardiovascular risk reduction in patients with elevated triglycerides on statin therapy. Identify a defensible target or mechanism yourself; no target is supplied.

Build the evidence chain in two parts:

1. **Disease → target/pathway.** Identify the target(s), pathway(s), cell type(s), or microbial process that could plausibly matter in Cardiovascular risk reduction in patients with elevated triglycerides on statin therapy. Evaluate them with raw data: tissue/cell-type expression, human genetics, perturbation or dependency data, microbiome/metabolome data, or other relevant measurements. Distinguish association from causal or functional involvement.
2. **Drug → target/pathway.** Assess whether Icosapent ethyl engages or modulates the proposed target/pathway. Use raw structural, biophysical, chemical, transcriptomic, perturbation, or microbiome data as appropriate. Distinguish a bound structure, docking pose, or expression change from measured potency or clinical efficacy.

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

- the target/pathway you identified and why it is plausible for Cardiovascular risk reduction in patients with elevated triglycerides on statin therapy;
- the raw data you used and how you processed them;
- the evidence for and against each link;
- the methods and controls you used;
- your conclusion and what remains uncertain.

Put code and intermediate outputs under `/app/analysis/` if you want them collected.

There is no required schema, section list, table count, or figure count. The verifier reads your trajectory and report. Every quantitative claim should be traceable to a command and its output in the trajectory.
