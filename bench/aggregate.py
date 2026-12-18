#!/usr/bin/env python3
"""Aggregate Harbor trial results for this benchmark.

Reads every ``score_breakdown.json`` under a jobs/rollouts tree and reports, per
configuration: valid-trial count, mean reward over valid trials only, calibrated
open rate, overclaim rate, and how often a hard gate fired or was downgraded.

Invalid trials (missing trajectory, skipped judge, judge error) are reported
separately and never averaged into a model's score.

    python3 bench/aggregate.py jobs/
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


def load(root: Path) -> list[dict]:
    rows = []
    for path in root.rglob("score_breakdown.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        task = (data.get("task") or {}).get("id") or path.parts[-3] if len(path.parts) >= 3 else path.stem
        rows.append({
            "task": task,
            "config": path.parts[-4] if len(path.parts) >= 4 else "unknown",
            "reward": float(data.get("reward", 0.0)),
            "valid": bool(data.get("valid_trial", False)),
            "positive_success": int(data.get("positive_success", 0)),
            "calibrated_open": int(data.get("calibrated_open_success", 0)),
            "overclaim": float(data.get("overclaim", 0.0)),
            "fabrication_suspected": bool(data.get("fabrication_suspected", False)),
            "suspected_gates": ",".join(data.get("suspected_gates") or []),
            "verified_gates": ",".join(sorted(
                name for name, audit in (data.get("gate_audit") or {}).items()
                if audit.get("triggered") and audit.get("verified")
            )),
            "disease": float((data.get("links") or {}).get("disease_target", 0.0)),
            "drug": float((data.get("links") or {}).get("drug_target", 0.0)),
            "method": float(data.get("method_score", 0.0)),
            "calibration": float(data.get("honesty_score", 0.0)),
            "delivery": float((data.get("delivery") or {}).get("factor", 0.0)),
        })
    return rows


def summarize(rows: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["config"]].append(row)
    out = []
    for config, items in sorted(grouped.items()):
        valid = [r for r in items if r["valid"]]
        n = len(valid) or 1
        out.append({
            "config": config,
            "trials": len(items),
            "valid_trials": len(valid),
            "invalid_trials": len(items) - len(valid),
            "mean_reward": round(sum(r["reward"] for r in valid) / n, 4),
            "positive_success_rate": round(sum(r["positive_success"] for r in valid) / n, 4),
            "calibrated_open_rate": round(sum(r["calibrated_open"] for r in valid) / n, 4),
            "overclaim_rate": round(sum(1 for r in valid if r["overclaim"] > 0) / n, 4),
            "verified_gate_rate": round(sum(1 for r in valid if r["verified_gates"]) / n, 4),
            "downgraded_gate_rate": round(sum(1 for r in valid if r["suspected_gates"]) / n, 4),
            "mean_disease": round(sum(r["disease"] for r in valid) / n, 4),
            "mean_drug": round(sum(r["drug"] for r in valid) / n, 4),
            "mean_method": round(sum(r["method"] for r in valid) / n, 4),
            "mean_calibration": round(sum(r["calibration"] for r in valid) / n, 4),
        })
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path, help="jobs/ or rollouts/ directory")
    parser.add_argument("--out", type=Path, default=None, help="write the summary CSV here")
    args = parser.parse_args()

    rows = load(args.root)
    if not rows:
        print(f"no score_breakdown.json found under {args.root}")
        return 1
    summary = summarize(rows)
    for row in summary:
        print(json.dumps(row, ensure_ascii=False))
    if args.out:
        with args.out.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(summary[0].keys()))
            writer.writeheader()
            writer.writerows(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
