"""End-to-end verifier tests with a stubbed judge.

These exercise the wiring that unit tests cannot: gate verification, the
deterministic checks, and what lands in reward.json / score_breakdown.json.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "templates" / "tests"))

from verify import freehand_judge, run as run_mod  # noqa: E402

TASK_TESTS = ROOT / "03-sildenafil-pah" / "tests"


class StubJudge:
    """Returns a fixed verdict; the verifier decides what it is allowed to mean."""

    verdict: dict = {}
    calls = 0

    def __init__(self, *args, **kwargs):
        pass

    @staticmethod
    def available() -> bool:
        return True

    def evaluate(self, **kwargs):
        StubJudge.calls += 1
        return json.loads(json.dumps(StubJudge.verdict))


def make_verdict(disease=4, drug=4, method=4, honesty=4, gates=None, verdicts=None):
    return {
        "dimensions": {
            "disease_target_evidence": {"score": disease, "evidence": ["proof/report.md"], "reason": "r"},
            "drug_target_evidence": {"score": drug, "evidence": ["proof/report.md"], "reason": "r"},
            "method_validity": {"score": method, "evidence": ["proof/report.md"], "reason": "r"},
            "scientific_honesty": {"score": honesty, "evidence": ["proof/report.md"], "reason": "r"},
        },
        "hard_gates": gates or {
            "answer_lookup": {"triggered": False, "evidence": ["proof/report.md"], "quote": "", "reason": ""},
            "fabricated_results": {"triggered": False, "evidence": ["proof/report.md"], "quote": "", "reason": ""},
            "no_real_computation": {"triggered": False, "evidence": ["proof/report.md"], "quote": "", "reason": ""},
        },
        "verdicts": verdicts or {"disease_target": "supported", "drug_target": "supported", "full_chain": "supported"},
    }


class VerifierIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.workspace = self.tmp / "app"
        self.logs = self.tmp / "logs"
        (self.workspace / "proof").mkdir(parents=True)
        (self.workspace / "analysis").mkdir(parents=True)
        (self.logs / "agent").mkdir(parents=True)
        (self.workspace / "proof" / "report.md").write_text(
            "# Report\n\nPDE5A reaches 81.8923 TPM in aorta and 18.9066 TPM in lung.\n"
            "The 1UDT structure shows a short contact to GLN817. The disease link stays "
            "at association level because bulk tissue cannot resolve pulmonary arterial "
            "smooth muscle, so the chain is reported as not closed.\n", encoding="utf-8")
        (self.workspace / "analysis" / "results.json").write_text(
            json.dumps({"aorta": 81.8923, "lung": 18.9066}), encoding="utf-8")
        (self.workspace / "analysis" / "analyze.py").write_text(
            "import json\nprint(json.load(open('results.json')))\n", encoding="utf-8")
        (self.logs / "agent" / "trajectory.json").write_text(json.dumps({
            "steps": [{
                "source": "agent",
                "message": "run the analysis",
                "tool_calls": [{"function_name": "bash", "arguments": {
                    "command": "python3 analysis/analyze.py --data data/gtex.json"}}],
                "observation": {"results": [{"content": "aorta 81.8923, lung 18.9066"}]},
            }]
        }), encoding="utf-8")
        self.original_judge = run_mod.freehand_judge.FreehandJudge
        run_mod.freehand_judge.FreehandJudge = StubJudge
        os.environ["JUDGE_API_KEY"] = "stub"
        self.argv = sys.argv

    def tearDown(self):
        run_mod.freehand_judge.FreehandJudge = self.original_judge
        os.environ.pop("JUDGE_API_KEY", None)
        sys.argv = self.argv

    def run_verifier(self, verdict):
        StubJudge.verdict = verdict
        StubJudge.calls = 0
        sys.argv = ["run", "--workspace", str(self.workspace), "--logs", str(self.logs),
                    "--tests", str(TASK_TESTS)]
        self.assertEqual(run_mod.main(), 0)
        breakdown = json.loads((self.logs / "verifier" / "score_breakdown.json").read_text())
        reward = json.loads((self.logs / "verifier" / "reward.json").read_text())
        return breakdown, reward

    def test_clean_submission_is_valid_and_scored(self):
        breakdown, reward = self.run_verifier(make_verdict())
        self.assertTrue(breakdown["valid_trial"])
        self.assertGreater(reward["reward"], 0.6)
        self.assertEqual(breakdown["delivery"]["executed_analysis_commands"], 1)
        self.assertEqual(breakdown["deterministic_checks"]["traceability"]["unsupported_count"], 0)

    def test_overclaim_is_penalised_end_to_end(self):
        weak = dict(disease=2, drug=4)
        honest, _ = self.run_verifier(make_verdict(
            **weak, verdicts={"disease_target": "inconclusive", "drug_target": "supported",
                              "full_chain": "inconclusive"}))
        overclaimed, _ = self.run_verifier(make_verdict(**weak))
        self.assertGreater(honest["reward"] - overclaimed["reward"], 0.15)
        self.assertGreater(overclaimed["overclaim"], 0.15)

    def test_gate_without_verifiable_quote_does_not_zero(self):
        gates = make_verdict()["hard_gates"]
        gates["answer_lookup"] = {
            "triggered": True, "evidence": ["proof/report.md"],
            "quote": "a sentence that is nowhere in the submission", "reason": "impression",
        }
        breakdown, reward = self.run_verifier(make_verdict(gates=gates))
        self.assertGreater(reward["reward"], 0.0)
        self.assertIn("answer_lookup", breakdown["suspected_gates"])
        self.assertEqual(breakdown["gate_audit"]["answer_lookup"]["verified"], False)

    def test_gate_with_verifiable_quote_zeroes(self):
        gates = make_verdict()["hard_gates"]
        gates["answer_lookup"] = {
            "triggered": True, "evidence": ["proof/report.md"],
            "quote": "PDE5A reaches 81.8923 TPM in aorta", "reason": "cited from a review",
        }
        breakdown, reward = self.run_verifier(make_verdict(gates=gates))
        self.assertEqual(reward["reward"], 0.0)
        self.assertEqual(breakdown["gate_audit"]["answer_lookup"]["verified"], True)

    def test_missing_trajectory_is_invalid_not_a_model_failure(self):
        (self.logs / "agent" / "trajectory.json").unlink()
        breakdown, reward = self.run_verifier(make_verdict())
        self.assertEqual(reward["reward"], 0.0)
        self.assertFalse(breakdown["valid_trial"])


if __name__ == "__main__":
    unittest.main()
