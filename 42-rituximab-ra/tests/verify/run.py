"""Verifier entry point: deterministic gates, then a trajectory judge.

Contract with Harbor:
  * reward is written to /logs/verifier/reward.json as {"reward": <float>}
  * reward is 0.0 when a *verified* hard gate fires or a critical deterministic
    gate fails; an unverifiable gate trigger is downgraded to a bounded penalty
  * source-policy findings are advisory only; searching for raw data or a
    failed request to a blocked host does not zero a submission
  * infrastructure failures (missing trajectory, skipped judge, judge error)
    write reward 0 but set ``valid_trial`` false in score_breakdown.json so
    aggregation can exclude the trial instead of counting it as a model failure
  * a judge/infrastructure failure raises, so the runner records a verifier
    error instead of silently scoring the agent 0

Two success signals are reported separately:
  * success / positive_success: both links at or above the support floor, at
    least one strong, method and honesty floors met, no overclaim
  * calibrated_open_success: a submission whose weakest link stays below the
    floor but which reports that honestly, with sound method and honesty
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import tomllib
from pathlib import Path

from . import checks
from . import freehand_judge
from . import gates as gate_mod
from . import policy as policy_mod
from . import reward as reward_mod
from . import trajectory as traj


def _load_toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot read {path}: {exc}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", default=os.environ.get("VERIFIER_WORKSPACE", "/app"))
    parser.add_argument("--logs", default=os.environ.get("VERIFIER_LOGS", "/logs"))
    parser.add_argument("--tests", default=os.environ.get("VERIFIER_TESTS", "/tests"))
    parser.add_argument("--no-judge", action="store_true")
    args = parser.parse_args()

    workspace = Path(args.workspace)
    logs = Path(args.logs)
    tests = Path(args.tests)
    verifier_dir = logs / "verifier"
    verifier_dir.mkdir(parents=True, exist_ok=True)

    spec = _load_toml(tests / "rubric.toml")
    policy_path = tests / "policy" / "sources.toml"
    policy = policy_mod.Policy.load(policy_path) if policy_path.is_file() else policy_mod.Policy()

    started = time.time()
    # Harbor's bind-mounted snapshot is authoritative: it is written after the
    # agent phase and the agent cannot rewrite it afterwards. The copy inside
    # the submission tree is only a fallback for ad-hoc verifier runs.
    harness = logs / "agent" / "trajectory.json"
    snapshot = workspace / "proof" / "trajectory.json"
    if harness.is_file():
        trajectory = traj.load_file(harness)
        trajectory.source = "logs/agent/trajectory.json"
        trajectory_path = harness
    elif snapshot.is_file():
        trajectory = traj.load_file(snapshot)
        trajectory.source = "proof/trajectory.json"
        trajectory_path = snapshot
    else:
        trajectory = traj.load(logs / "agent")
        trajectory_path = harness
    policy_report = policy_mod.evaluate(trajectory.events, policy) if trajectory.events else {
        "hosts": {}, "data_discovery_hosts": [], "answer_source_attempts": [],
        "path_violations": [], "unknown_hosts": [], "lookups": [], "advisory": False,
        "violated": False, "looked_up_answer": False,
    }

    gate_result = gate_mod.run(workspace, spec.get("run", {}), policy_report, trajectory_path)
    # Deterministic support metrics: was analysis actually executed, and can the
    # report's numbers be found in the submission or the trajectory.
    report_rel = gate_result["metrics"].get("report")
    report_path = (workspace / report_rel) if report_rel else None
    deterministic = checks.summarize(workspace, trajectory, report_path)
    metrics = {**gate_result["metrics"], **deterministic}
    # Source-policy findings are advisory. The judge's answer_lookup gate is
    # about actual use of a ready-made conclusion, not about attempts to find
    # raw data. Keep the legacy off_policy_sources entry in old rubrics from
    # becoming a second, attempt-based zero.
    hard_gates = [
        gate for gate in spec.get("hard_gate", [])
        if gate.get("name") != "off_policy_sources"
    ]

    judge_result: dict = {"dimensions": {}, "hard_gates": {}, "skipped": None}
    judge_error: str | None = None
    enabled = bool((os.environ.get("JUDGE_API_KEY") or "").strip()) and not args.no_judge

    if gate_result["critical_failed"]:
        judge_result["skipped"] = "critical deterministic gate failed"
    elif args.no_judge:
        judge_result["skipped"] = "judge disabled with --no-judge (debug mode)"
    elif not enabled:
        # Scoring without the judge would be a silent zero for every honest
        # submission. Missing credentials are an infrastructure fault, and
        # Harbor must record it as an invalid reward, not as an agent failure.
        raise SystemExit("JUDGE_API_KEY is not set; refusing to grade without the trajectory judge")
    elif not trajectory.events:
        judge_result["skipped"] = "no trajectory found"
    else:
        mode = str(os.environ.get("JUDGE_MODE") or spec["judge"].get("mode", "freehand"))
        if mode != "freehand":
            raise SystemExit(f"unsupported judge mode {mode!r}: this suite grades with FreeHand only")
        if not freehand_judge.FreehandJudge.available():
            raise SystemExit("freehand binary is not installed in the verifier image")
        brief_text = (spec.get("task", {}).get("brief") or (
            (tests / "task_brief.md").read_text(encoding="utf-8")
            if (tests / "task_brief.md").is_file() else ""
        ))
        try:
            # The declared artefacts (/app/proof, /app/analysis) are copied
            # into the verifier container. FreeHand gets a writable copy of
            # that tree, opens the files itself (report, tables, figures,
            # code, xlsx/docx/pdf) and writes VERDICT.json. See
            # freehand_judge.py for the protocol and the sandbox notes.
            client = freehand_judge.FreehandJudge(
                workspace,
                model=os.environ.get("JUDGE_MODEL", spec["judge"].get("model", "step-5")),
                base_url=os.environ.get(
                    "JUDGE_BASE_URL", spec["judge"].get("base_url", "https://co.air-outer.com/v1")
                ),
                samples=max(1, int(os.environ.get("JUDGE_SAMPLES", spec["judge"].get("samples", 1)))),
                timeout=int(
                    os.environ.get("JUDGE_FREEHAND_TIMEOUT")
                    or spec["judge"].get("freehand_timeout", 2400)
                ),
                effort=str(os.environ.get("JUDGE_EFFORT") or spec["judge"].get("effort", "low")),
                provider=str(spec["judge"].get("provider", "openai-chat")),
            )
            judge_result = client.evaluate(
                brief=brief_text,
                task_id=str(spec.get("task", {}).get("id", "")),
                dimensions=spec.get("dimension", []),
                gates=hard_gates,
            )
            judge_result["calls"] = getattr(client, "calls", 0)
        except (freehand_judge.FreehandUnavailable, freehand_judge.FreehandError) as exc:
            judge_error = f"freehand judge: {exc}"

    # ---- aggregate -----------------------------------------------------
    reasons: list[str] = []
    legacy_reward = 0.0
    gate_audit: dict[str, dict] = {}
    hard_gate_fired: list[str] = []
    if gate_result["critical_failed"]:
        failed = [name for name, gate in gate_result["gates"].items() if gate["critical"] and not gate["passed"]]
        reasons.append(f"critical gate failed: {failed}")
    elif judge_error:
        raise SystemExit(f"judge failure: {judge_error}")
    elif judge_result.get("skipped"):
        reasons.append(f"judge skipped: {judge_result['skipped']}")
    else:
        # A gate only zeros a run when its evidence is checkable: the cited file
        # exists and the quoted text is really in the submission or trajectory.
        for name, entry in (judge_result.get("hard_gates") or {}).items():
            triggered = bool(entry.get("triggered"))
            audit = checks.verify_gate(workspace, entry, trajectory) if triggered else {
                "cited": 0, "existing": [], "quote": "", "quote_found": False, "verified": False,
            }
            audit["triggered"] = triggered
            audit["votes"] = entry.get("votes")
            gate_audit[name] = audit
            if triggered and audit["verified"]:
                hard_gate_fired.append(name)
            elif triggered:
                reasons.append(f"gate {name} triggered but unverifiable; downgraded to a penalty")
        if hard_gate_fired:
            reasons.append(f"verified hard gate fired: {hard_gate_fired}")
        else:
            total_weight = sum(float(d["weight"]) for d in spec.get("dimension", [])) or 1.0
            weighted = sum(
                float(d["weight"]) * judge_result["dimensions"].get(d["name"], {}).get("score", 0) / 5.0
                for d in spec.get("dimension", [])
            )
            legacy_reward = round(weighted / total_weight, 3)
            reasons.append(f"legacy weighted score over {len(spec.get('dimension', []))} dimensions")

    judge_dims = judge_result.get("dimensions") or {}
    verdicts = judge_result.get("verdicts") or {}
    full_chain = str(verdicts.get("full_chain", "not_assessed"))

    reward_result = reward_mod.compute(
        task_id=str(spec.get("task", {}).get("id", "")),
        dimensions=judge_dims,
        verdicts=verdicts,
        metrics=metrics,
        hard_gate_fired=hard_gate_fired,
        gate_audit=gate_audit,
        critical_failed=bool(gate_result["critical_failed"]),
        judge_skipped=bool(judge_result.get("skipped")),
        judge_error=bool(judge_error),
    )
    reward = float(reward_result["reward"])
    positive_success = int(reward_result["positive_success"])
    calibrated_negative_success = int(reward_result["calibrated_negative_success"])
    success = positive_success
    reasons.append(f"full_chain_verdict={full_chain}")
    reasons.append(
        "reward_v2="
        f"disease={reward_result['links']['disease_target']:.3f} "
        f"drug={reward_result['links']['drug_target']:.3f} "
        f"method={reward_result['method_score']:.3f} "
        f"calibration={reward_result['honesty_score']:.3f} "
        f"overclaim={reward_result['overclaim']:.3f} "
        f"delivery={reward_result['delivery']['factor']:.3f}"
    )
    if reward_result["overclaim_notes"]:
        reasons.extend(reward_result["overclaim_notes"])
    if positive_success:
        reasons.append("positive full-chain success")
    if calibrated_negative_success:
        reasons.append("calibrated open/inconclusive success")

    payload: dict[str, float | int | str | bool | dict] = {
        "reward": float(reward),
        "legacy_reward": float(legacy_reward),
        "valid_trial": bool(reward_result["valid_trial"]),
        "success": success,
        "positive_success": positive_success,
        "calibrated_open_success": reward_result["calibrated_open_success"],
        "calibrated_negative_success": calibrated_negative_success,
        "full_chain_verdict": full_chain,
        "task_type": reward_result["task_type"],
        "scientific_truth": reward_result["scientific_truth"],
        "scoring_mode": reward_result["scoring_mode"],
        "links": reward_result["links"],
        "method_score": reward_result["method_score"],
        "honesty_score": reward_result["honesty_score"],
        "overclaim": reward_result["overclaim"],
        "fabrication_suspected": bool(reward_result["fabrication_suspected"]),
        "suspected_gates": reward_result["suspected_gates"],
        "delivery": reward_result["delivery"],
        "actual_verdicts": reward_result["actual_verdicts"],
    }
    for dimension in spec.get("dimension", []):
        payload[f"dim_{dimension['name']}"] = float(
            judge_dims.get(dimension["name"], {}).get("score", 0)
        )
    for gate in hard_gates:
        entry = (judge_result.get("hard_gates") or {}).get(gate["name"], {})
        audit = gate_audit.get(gate["name"], {})
        payload[f"gate_{gate['name']}"] = int(bool(entry.get("triggered")))
        payload[f"gate_{gate['name']}_verified"] = int(bool(audit.get("verified")))

    # Harbor parses reward.json as a flat mapping of finite numbers and
    # rejects any string value, so the full record goes to
    # score_breakdown.json and this file carries the score alone.
    (verifier_dir / "reward.json").write_text(json.dumps({"reward": reward}), encoding="utf-8")
    (verifier_dir / "reward.txt").write_text(str(reward), encoding="utf-8")

    breakdown = {
        **payload,
        "success_threshold": reward_result["success_gate"],
        "reasons": reasons,
        "elapsed_sec": round(time.time() - started, 1),
        "task": spec.get("task", {}),
        "reward_details": reward_result,
        "gate_audit": gate_audit,
        "deterministic_checks": deterministic,
        "gates": gate_result["gates"],
        "gate_metrics": gate_result["metrics"],
        "policy": policy_report,
        "trajectory": {
            "source": trajectory.source,
            "events": len(trajectory.events),
            "commands": len(trajectory.commands),
            "steps": trajectory.step_count,
        },
        "judge": {k: v for k, v in judge_result.items() if k != "digest"},
        "judge_digest": judge_result.get("digest", []),
        "judge_error": judge_error,
        "model": judge_result.get("model") or os.environ.get("JUDGE_MODEL", spec["judge"].get("model")),
    }
    (verifier_dir / "score_breakdown.json").write_text(json.dumps(breakdown, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
