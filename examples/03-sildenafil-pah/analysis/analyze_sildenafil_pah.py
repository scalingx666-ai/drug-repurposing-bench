#!/usr/bin/env python3
"""Rebuild PDE5A PAH expression and sildenafil-PDE5A structural evidence from raw data.

Inputs (cached snapshots in ../data, or fetch with --fetch):
  - GTEx v8 median TPM for PDE5A (ENSG00000138735.15), 54 tissues
  - PDBe PDB entry 1UDT (human PDE5 catalytic domain + sildenafil)
Outputs:
  - results.json and a printed summary
No external chemistry library is required.
"""
import argparse, json, math, re, time
from pathlib import Path
import requests

GTEX_URL = "https://gtexportal.org/api/v2/expression/medianGeneExpression"
PDB_URL = "https://www.ebi.ac.uk/pdbe/entry-files/download/pdb1udt.ent"
GENCODE_ID = "ENSG00000138735.15"


def load_gtex(data_dir: Path, fetch: bool):
    p = data_dir / "gtex_PDE5A_v8.json"
    if not p.exists():
        if not fetch:
            raise SystemExit(f"missing {p}; run with --fetch")
        for attempt in range(6):
            r = requests.get(GTEX_URL, params={"gencodeId": GENCODE_ID, "datasetId": "gtex_v8"}, timeout=60)
            if r.status_code == 200:
                p.write_text(r.text)
                break
            time.sleep(2 * (attempt + 1))
        else:
            raise SystemExit(f"GTEx request failed: HTTP {r.status_code}")
    return json.loads(p.read_text())


def load_pdb(data_dir: Path, fetch: bool):
    p = data_dir / "1udt.ent"
    if not p.exists():
        if not fetch:
            raise SystemExit(f"missing {p}; run with --fetch")
        r = requests.get(PDB_URL, timeout=120)
        r.raise_for_status()
        p.write_text(r.text)
    return p.read_text().splitlines()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent.parent / "data")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "results.json")
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()

    gtex = load_gtex(args.data_dir, args.fetch)
    tissues = sorted(
        [{"tissue": x["tissueSiteDetailId"], "median_tpm": float(x["median"])} for x in gtex],
        key=lambda x: x["median_tpm"], reverse=True,
    )
    n = len(tissues)
    for i, t in enumerate(tissues, 1):
        t["rank"] = i
        t["percentile_from_top"] = round(100 * (n - i + 1) / n, 1)
    selected = {t["tissue"]: t for t in tissues}
    focus = ["Artery_Aorta", "Artery_Tibial", "Artery_Coronary", "Lung",
             "Heart_Left_Ventricle", "Kidney_Cortex", "Whole_Blood", "Liver"]
    focus_rows = [selected[t] for t in focus if t in selected]
    median_all = sorted(t["median_tpm"] for t in tissues)[n // 2]

    pdb = load_pdb(args.data_dir, args.fetch)
    resolution = None
    protein = []
    ligand = []
    for line in pdb:
        if line.startswith("REMARK   2 RESOLUTION") and resolution is None:
            m = re.search(r"RESOLUTION\.\s*([0-9.]+)\s*ANGSTROM", line)
            if m:
                resolution = float(m.group(1))
        if line.startswith("ATOM") and line[21] == "A":
            protein.append((line[12:16].strip(), line[17:20].strip(), int(line[22:26]),
                            float(line[30:38]), float(line[38:46]), float(line[46:54])))
        elif line.startswith("HETATM") and line[17:20].strip() == "VIA":
            ligand.append((line[12:16].strip(), float(line[30:38]), float(line[38:46]), float(line[46:54])))

    contacts = {}
    for la in ligand:
        for pa in protein:
            d = math.dist(la[1:4], pa[3:6])
            if d <= 4.0:
                key = (pa[0], pa[1], pa[2])
                if key not in contacts or d < contacts[key]:
                    contacts[key] = d
    residues = {}
    for (atom, resn, resi), d in contacts.items():
        residues.setdefault(f"{resn}{resi}", []).append({"atom": atom, "distance_A": round(d, 2)})
    polar = sorted(
        [{"atom": f"{k[0]} {k[1]}{k[2]}", "distance_A": round(v, 2)} for k, v in contacts.items() if v <= 3.3],
        key=lambda x: x["distance_A"],
    )
    ordered_res = sorted(residues, key=lambda r: min(x["distance_A"] for x in residues[r]))

    result = {
        "task": "01-sildenafil-pah",
        "raw_inputs": {
            "gtex": {"dataset": "GTEx v8", "gene": "PDE5A", "gencodeId": GENCODE_ID, "n_tissues": n},
            "pdb": {"id": "1UDT", "source": "PDBe", "resolution_A": resolution,
                    "protein_chain": "A", "protein_atoms_chain_A": len(protein),
                    "ligand_resname": "VIA", "ligand_heavy_atoms": len(ligand)},
        },
        "gtex_summary": {
            "focus_tissues": focus_rows,
            "median_across_tissues_tpm": median_all,
            "top5": tissues[:5],
        },
        "structure_summary": {
            "contact_cutoff_A": 4.0,
            "ligand_contact_atom_pairs": len(contacts),
            "unique_contact_residues": len(residues),
            "contact_residues_ordered_by_min_distance": ordered_res,
            "polar_contacts_le_3.3A": polar,
        },
        "all_tissues": tissues,
    }
    args.out.write_text(json.dumps(result, indent=2))
    print(json.dumps({k: result[k] for k in ("raw_inputs", "gtex_summary", "structure_summary")}, indent=2))


if __name__ == "__main__":
    main()
