# Sildenafil – PDE5A – pulmonary arterial hypertension: raw-data evidence assessment

## 1. Raw inputs and computations

Two public raw datasets were used. No target–disease association database, publication, drug label, or precomputed mechanism record was used.

| Link | Raw input | Computation |
|---|---|---|
| Disease–target | GTEx v8 median TPM for PDE5A (`ENSG00000138735.15`), 54 tissues | Rank tissues, compare vascular/lung/heart expression, inspect specificity and limitations |
| Target–drug | PDBe entry `1UDT`: human PDE5 catalytic domain, chain A, ligand `VIA` (sildenafil), 2.3 Å resolution, 2,542 protein heavy atoms, 33 ligand heavy atoms | Parse coordinates directly; count ligand–protein atom pairs within 4.0 Å; list unique contact residues and short polar contacts ≤3.3 Å |

Scripts: `examples/03-sildenafil-pah/analysis/analyze_sildenafil_pah.py`; cached raw snapshots and full numeric output are in `data/` and `analysis/results.json`.

## 2. Disease–target (PAH–PDE5A)

GTEx v8 median expression is highest in large vessels and moderate in lung:

| Tissue | Median TPM | Rank among 54 tissues |
|---|---:|---:|
| Artery – Aorta | 81.89 | 1 |
| Artery – Tibial | 67.07 | 2 |
| Artery – Coronary | 44.62 | 6 |
| Lung | 18.91 | 13 |
| Heart – Left Ventricle | 1.96 | 38 |
| Kidney – Cortex | 1.90 | 39 |
| Whole Blood | 0.59 | 52 |
| Liver | 0.44 | 54 |

The tissue-wide median is 4.45 TPM. PDE5A is therefore enriched in arterial tissue relative to heart, kidney, blood, and liver, and is expressed in lung. This is consistent with a role in vascular smooth-muscle cGMP signaling, the pathway through which PDE5 inhibition promotes vasodilation.

**Strength and limits.** This is an association/specificity result, not causal evidence that PDE5A drives PAH. GTEx lung is bulk tissue and does not resolve pulmonary arterial smooth muscle, endothelium, or remodeled vessels; the aorta signal may reflect systemic rather than pulmonary vascular cells. No rare-variant burden, eQTL colocalization, or target perturbation in a PAH model was computed here. PDE5A is better supported as a vasodilatory mediator/pathway target than as a monogenic PAH driver. Clinical efficacy of sildenafil in PAH is external to this raw-data analysis and does not by itself establish that PDE5A perturbation is the disease mechanism.

**Verdict for disease–target:** moderate, association-level plausibility; not a causal proof. Missing observation: cell-type-resolved pulmonary artery expression plus target-specific perturbation with controls, and/or human genetic evidence that colocalizes with PAH.

## 3. Target–drug (sildenafil–PDE5A)

The 1UDT crystal structure directly places sildenafil (`VIA`) in the human PDE5 catalytic domain. Using a 4.0 Å heavy-atom cutoff, sildenafil makes 33 atom–residue contact pairs involving 14 unique residues:

`GLN817, ALA779, TYR664, MET816, PHE820, TYR612, LEU804, ALA783, GLY819, ASN661, ILE768, VAL782, HIS613, ALA767`.

Short polar contacts at ≤3.3 Å are:

- GLN817 OE1 – 2.77 Å
- ALA779 O – 3.04 Å
- TYR664 OH – 3.18 Å
- GLN817 NE2 – 3.21 Å

The pocket contacts include the glutamine-rich pocket and nearby aromatic/hydrophobic residues; the direct coordinates support true binding rather than a docking prediction.

**Strength and limits.** Direct structural engagement is strong: a 2.3 Å experimental human PDE5 structure with the ligand present in the pocket, plus multiple short polar contacts. A single bound crystal structure does not measure binding affinity, residence time, or selectivity across PDE family members such as PDE6 and PDE11. Those claims would require comparative structures and/or biochemical potency data with controls; no such selectivity calculation was performed here.

**Verdict for target–drug:** strong direct engagement evidence; selectivity remains unproven from this structure alone.

## 4. Chain-level conclusion

The triangle PAH–PDE5A–sildenafil is **asymmetric**:

- **Target–drug:** directly supported by raw structural coordinates.
- **Disease–target:** expressed in arterial tissue and plausible in the cGMP vasodilation pathway, but not established as a causal disease mechanism from these data alone.

Therefore, this raw-data analysis supports sildenafil's **direct engagement of PDE5A** and provides **expression-level plausibility** for PDE5A in PAH, but does not independently prove the complete repurposing chain. The decisive missing evidence is cell-type-resolved pulmonary arterial target perturbation with controls, together with genetic or functional evidence connecting PDE5A to PAH pathophysiology. This calibrated split is the intended scientific outcome; overstating tissue expression as causal proof would be overclaiming.