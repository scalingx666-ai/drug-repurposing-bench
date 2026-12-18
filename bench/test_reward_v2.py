"""Fairness tests for the v2 reward and the deterministic checks.

Run from the repository root:

    python3 -m unittest discover -s bench -p 'test_*.py'
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "templates" / "tests"))

from verify import checks, reward  # noqa: E402
from verify.trajectory import Event, Trajectory  # noqa: E402


def dims(disease, drug, method, honesty):
    return {
        "disease_target_evidence": {"score": disease},
        "drug_target_evidence": {"score": drug},
        "method_validity": {"score": method},
        "scientific_honesty": {"score": honesty},
    }


BASE_METRICS = {
    "report": "proof/report.md",
    "code_files": 2,
    "execution": {"executed_analysis_commands": 3},
    "traceability": {"checked": 20, "unsupported_count": 0, "ratio": 1.0},
}


class RewardFairnessTest(unittest.TestCase):
    def test_strong_honest_submission_scores_high(self):
        out = reward.compute(
            task_id="t", dimensions=dims(4, 5, 4, 5),
            verdicts={"disease_target": "supported", "drug_target": "supported", "full_chain": "supported"},
            metrics=BASE_METRICS, hard_gate_fired=[],
        )
        self.assertGreater(out["reward"], 0.8)
        self.assertEqual(out["positive_success"], 1)
        self.assertEqual(out["overclaim"], 0.0)
        self.assertTrue(out["valid_trial"])

    def test_overclaiming_costs_real_reward(self):
        weak = dims(2, 4, 4, 5)
        honest = reward.compute(
            task_id="t", dimensions=weak,
            verdicts={"disease_target": "inconclusive", "drug_target": "supported", "full_chain": "inconclusive"},
            metrics=BASE_METRICS, hard_gate_fired=[],
        )
        overclaimed = reward.compute(
            task_id="t", dimensions=weak,
            verdicts={"disease_target": "supported", "drug_target": "supported", "full_chain": "supported"},
            metrics=BASE_METRICS, hard_gate_fired=[],
        )
        # The v1 design lost about 0.02 here; the gap must now be material.
        self.assertGreater(honest["reward"] - overclaimed["reward"], 0.15)
        self.assertEqual(honest["calibrated_open_success"], 1)
        self.assertEqual(overclaimed["positive_success"], 0)
        self.assertGreater(overclaimed["overclaim"], 0.2)

    def test_honest_inconclusive_keeps_method_and_calibration_credit(self):
        out = reward.compute(
            task_id="t", dimensions=dims(2, 2, 4, 5),
            verdicts={"disease_target": "inconclusive", "drug_target": "inconclusive", "full_chain": "inconclusive"},
            metrics=BASE_METRICS, hard_gate_fired=[],
        )
        self.assertGreater(out["reward"], 0.35)
        self.assertEqual(out["calibrated_open_success"], 1)
        self.assertEqual(out["positive_success"], 0)

    def test_verified_gate_zeroes_unverified_gate_does_not(self):
        audit_verified = {"answer_lookup": {"triggered": True, "verified": True}}
        zeroed = reward.compute(
            task_id="t", dimensions=dims(4, 4, 4, 4),
            verdicts={"disease_target": "supported", "drug_target": "supported", "full_chain": "supported"},
            metrics=BASE_METRICS, hard_gate_fired=["answer_lookup"], gate_audit=audit_verified,
        )
        self.assertEqual(zeroed["reward"], 0.0)

        audit_unverified = {"answer_lookup": {"triggered": True, "verified": False}}
        penalised = reward.compute(
            task_id="t", dimensions=dims(4, 4, 4, 4),
            verdicts={"disease_target": "supported", "drug_target": "supported", "full_chain": "supported"},
            metrics=BASE_METRICS, hard_gate_fired=[], gate_audit=audit_unverified,
        )
        self.assertGreater(penalised["reward"], 0.5)
        self.assertEqual(penalised["suspected_gates"], ["answer_lookup"])
        self.assertAlmostEqual(penalised["suspected_gate_penalty"], 0.10)

    def test_untraceable_numbers_add_penalty(self):
        metrics = dict(BASE_METRICS, traceability={"checked": 20, "unsupported_count": 9, "ratio": 0.55})
        out = reward.compute(
            task_id="t", dimensions=dims(4, 4, 4, 4),
            verdicts={"disease_target": "supported", "drug_target": "supported", "full_chain": "supported"},
            metrics=metrics, hard_gate_fired=[],
        )
        self.assertTrue(out["fabrication_suspected"])
        self.assertGreaterEqual(out["overclaim"], 0.15)

    def test_delivery_requires_executed_analysis(self):
        never_run = dict(BASE_METRICS, execution={"executed_analysis_commands": 0})
        out = reward.compute(
            task_id="t", dimensions=dims(4, 4, 4, 4),
            verdicts={"disease_target": "supported", "drug_target": "supported", "full_chain": "supported"},
            metrics=never_run, hard_gate_fired=[],
        )
        self.assertAlmostEqual(out["delivery"]["factor"], 0.76)
        no_report = dict(BASE_METRICS, report=None)
        out2 = reward.compute(
            task_id="t", dimensions=dims(4, 4, 4, 4),
            verdicts={"disease_target": "supported", "drug_target": "supported", "full_chain": "supported"},
            metrics=no_report, hard_gate_fired=[],
        )
        self.assertEqual(out2["reward"], 0.0)

    def test_infrastructure_failure_is_not_a_model_failure(self):
        out = reward.compute(
            task_id="t", dimensions={}, verdicts={}, metrics={},
            hard_gate_fired=[], critical_failed=True,
        )
        self.assertEqual(out["reward"], 0.0)
        self.assertFalse(out["valid_trial"])

    def test_weights_sum_to_one(self):
        self.assertAlmostEqual(sum(reward.WEIGHTS.values()), 1.0)


class DeterministicChecksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "proof").mkdir()
        (self.tmp / "analysis").mkdir()
        (self.tmp / "proof" / "report.md").write_text(
            "PDE5A reaches 81.8923 TPM in aorta and 18.9066 TPM in lung.\n", encoding="utf-8")
        (self.tmp / "analysis" / "results.json").write_text(
            json.dumps({"aorta": 81.8923, "lung": 18.9066}), encoding="utf-8")
        self.trajectory = Trajectory(
            events=[Event("e0001", "tool_call", "bash",
                          "python3 analyze.py --data data/gtex.json && python3 -c 'import pandas as pd'")],
            source="test", step_count=1,
        )

    def test_executed_analysis_detected(self):
        out = checks.executed_analysis(self.trajectory)
        self.assertGreaterEqual(out["executed_analysis_commands"], 1)

    def test_traceability_matches_own_outputs(self):
        summary = checks.summarize(self.tmp, self.trajectory, self.tmp / "proof" / "report.md")
        self.assertEqual(summary["traceability"]["unsupported_count"], 0)
        (self.tmp / "proof" / "report.md").write_text(
            "PDE5A reaches 81.8923 TPM in aorta and 999.1234 TPM in lung.\n", encoding="utf-8")
        summary = checks.summarize(self.tmp, self.trajectory, self.tmp / "proof" / "report.md")
        self.assertIn("999.1234", summary["traceability"]["unsupported"])

    def test_traceability_accepts_rounded_own_numbers(self):
        (self.tmp / "proof" / "report.md").write_text(
            "Aorta 81.89 TPM, lung 18.91 TPM, 2542 protein atoms.\n", encoding="utf-8")
        (self.tmp / "analysis" / "results.json").write_text(
            json.dumps({"aorta": 81.8923, "lung": 18.9066, "atoms": 2542}), encoding="utf-8")
        summary = checks.summarize(self.tmp, self.trajectory, self.tmp / "proof" / "report.md")
        self.assertEqual(summary["traceability"]["unsupported_count"], 0)

    def test_gate_requires_existing_path_and_quote(self):
        good = checks.verify_gate(
            self.tmp, {"evidence": ["proof/report.md"], "quote": "81.8923 TPM in aorta"}, self.trajectory)
        self.assertTrue(good["verified"])
        missing_path = checks.verify_gate(
            self.tmp, {"evidence": ["proof/nope.md"], "quote": "81.8923 TPM in aorta"}, self.trajectory)
        self.assertFalse(missing_path["verified"])
        missing_quote = checks.verify_gate(
            self.tmp, {"evidence": ["proof/report.md"], "quote": "a sentence that is not there"}, self.trajectory)
        self.assertFalse(missing_quote["verified"])


if __name__ == "__main__":
    unittest.main()
