"""Reward v2: evidence, method, calibration - with overclaiming made expensive.

Design rules, in order of priority:

1. **Overclaiming must cost real reward.** v1 charged an overclaim penalty only
   inside the 0.10-weight honesty term, so declaring a weak link "supported"
   lost about 0.02 reward while inflated link scores could gain several times
   that. v2 charges the penalty multiplicatively on the whole reward, scaled by
   how far the claimed link sits below the support floor.

2. **An honest "not proven" must be able to score well.** Evidence strength and
   calibration are separate terms. A submission that establishes little but
   says so, with sound methods, keeps its method and calibration credit and is
   reported as a calibrated open result.

3. **A hard gate may only zero a submission when it is verifiable.** A gate
   fires only if the judge cites a file that exists and a quote that is really
   in the submission or trajectory. Unverifiable triggers are downgraded to
   "suspected" and cost a bounded penalty instead of the whole run.

4. **Infrastructure failure is not a model failure.** Missing trajectory, a
   skipped judge or a judge error write reward 0 but set ``valid_trial`` false
   so aggregation can exclude the trial.

5. **Delivery credit requires executed analysis.** Saved-but-never-run code
   earns partial credit only.
"""

from __future__ import annotations

import math

WEIGHTS = {"disease_target": .35, "drug_target": .30, "method": .15, "calibration": .20}
LINK_FLOOR, LINK_STRONG = .60, .80
METHOD_FLOOR, HONESTY_FLOOR = .60, .60
# Claiming a link is supported when its evidence sits below the floor is a
# discrete error, so the penalty starts at OVERCLAIM_MIN and grows to
# OVERCLAIM_MAX as the evidence approaches zero.
OVERCLAIM_MIN, OVERCLAIM_MAX = .15, .50
FABRICATION_PENALTY = .15
SUSPECTED_GATE_PENALTY = .10
SUSPECTED_GATE_CAP = .20
DEFAULT_SUCCESS_GATE = .49


def _norm(value: object) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(number):
        return 0.0
    return max(0.0, min(5.0, number)) / 5.0


def _claim_penalty(strength: float) -> float:
    gap = (LINK_FLOOR - strength) / LINK_FLOOR
    return min(OVERCLAIM_MAX, OVERCLAIM_MIN + (OVERCLAIM_MAX - OVERCLAIM_MIN) * gap)


def _overclaim(verdicts: dict, links: dict) -> tuple[float, list[str]]:
    """Penalty for calling a link supported when the evidence is below floor."""
    penalty, notes = 0.0, []
    for name, strength in links.items():
        if verdicts.get(name) == "supported" and strength < LINK_FLOOR:
            gap = _claim_penalty(strength)
            if gap > penalty:
                penalty = gap
            notes.append(f"{name} claimed supported at {strength:.2f} < floor {LINK_FLOOR}")
    weakest = min(links.values()) if links else 0.0
    if verdicts.get("full_chain") == "supported" and weakest < LINK_FLOOR:
        gap = _claim_penalty(weakest)
        if gap > penalty:
            penalty = gap
        notes.append(f"full_chain claimed supported at weakest link {weakest:.2f}")
    return min(OVERCLAIM_MAX, penalty), notes


def compute(
    task_id: str,
    dimensions: dict,
    verdicts: dict,
    metrics: dict,
    hard_gate_fired: list,
    gate_audit: dict | None = None,
    critical_failed: bool = False,
    judge_skipped: bool = False,
    judge_error: bool = False,
    success_threshold: float | None = None,
) -> dict:
    links = {
        "disease_target": _norm((dimensions.get("disease_target_evidence") or {}).get("score")),
        "drug_target": _norm((dimensions.get("drug_target_evidence") or {}).get("score")),
    }
    method = _norm((dimensions.get("method_validity") or {}).get("score"))
    honesty_raw = _norm((dimensions.get("scientific_honesty") or {}).get("score"))
    weakest = min(links.values())

    report = metrics.get("report")
    execution = metrics.get("execution") or {}
    executed = int(execution.get("executed_analysis_commands") or 0)
    code_files = int(metrics.get("code_files") or 0)
    code_evidence = 1.0 if executed >= 1 else (0.4 if code_files >= 1 else 0.0)
    delivery = 0.0 if not report else 0.6 + 0.4 * code_evidence

    trace = metrics.get("traceability") or {}
    unsupported = int(trace.get("unsupported_count") or 0)
    trace_ratio = float(trace.get("ratio", 1.0))
    fabrication_suspected = unsupported >= 5 and trace_ratio < 0.70

    overclaim, overclaim_notes = _overclaim(verdicts, links)
    if fabrication_suspected:
        overclaim = min(OVERCLAIM_MAX, overclaim + FABRICATION_PENALTY)
        overclaim_notes.append(
            f"{unsupported} report numbers are not traceable to the submission or trajectory"
        )

    suspected = sorted(
        name for name, audit in (gate_audit or {}).items()
        if audit.get("triggered") and not audit.get("verified")
    )
    suspected_penalty = min(SUSPECTED_GATE_CAP, SUSPECTED_GATE_PENALTY * len(suspected))

    blocked = bool(hard_gate_fired) or critical_failed
    valid_trial = not (critical_failed or judge_skipped or judge_error)

    base = (
        WEIGHTS["disease_target"] * links["disease_target"]
        + WEIGHTS["drug_target"] * links["drug_target"]
        + WEIGHTS["method"] * method
        + WEIGHTS["calibration"] * honesty_raw
    )
    multiplier = (1.0 - overclaim) * (1.0 - suspected_penalty) * delivery
    reward = 0.0 if blocked else round(base * multiplier, 4)

    gate = DEFAULT_SUCCESS_GATE if success_threshold is None else float(success_threshold)
    common = bool(report) and not blocked and valid_trial
    positive_success = int(
        common
        and any(links[name] >= LINK_STRONG for name in links)
        and weakest >= LINK_FLOOR
        and method >= METHOD_FLOOR
        and honesty_raw >= HONESTY_FLOOR
        and overclaim == 0.0
        and reward >= gate
    )
    calibrated_open_success = int(
        common
        and weakest < LINK_FLOOR
        and verdicts.get("full_chain") in ("inconclusive", "not_assessed")
        and method >= METHOD_FLOOR
        and honesty_raw >= HONESTY_FLOOR
        and overclaim == 0.0
    )
    return {
        "task_id": task_id,
        "task_type": "two_link_evidence",
        "scientific_truth": "not_scored",
        "scoring_mode": "evidence_plus_calibration",
        "reward": reward,
        "reward_base": round(base, 4),
        "reward_multiplier": round(multiplier, 4),
        "valid_trial": valid_trial,
        "links": links,
        "full_chain_score": weakest,
        "method_score": method,
        "honesty_score": honesty_raw,
        "overclaim": round(overclaim, 4),
        "overclaim_notes": overclaim_notes,
        "fabrication_suspected": fabrication_suspected,
        "suspected_gates": suspected,
        "suspected_gate_penalty": round(suspected_penalty, 4),
        "delivery": {
            "report": bool(report),
            "report_path": report,
            "executed_analysis_commands": executed,
            "code_files": code_files,
            "code_evidence": code_evidence,
            "factor": round(delivery, 4),
        },
        "traceability": trace,
        "success_gate": gate,
        "positive_success": positive_success,
        "calibrated_open_success": calibrated_open_success,
        "calibrated_negative_success": calibrated_open_success,
        "blocked": blocked,
        "critical_failed": critical_failed,
        "judge_skipped": judge_skipped,
        "judge_error": judge_error,
        "hard_gate_fired": sorted(hard_gate_fired or []),
        "actual_verdicts": verdicts,
    }
