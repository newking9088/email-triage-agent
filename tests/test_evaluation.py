"""Check the evaluation's scoring without calling a model or LangSmith."""

import sys
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "evals"))

import run_eval  # noqa: E402
from dataset import EXAMPLES  # noqa: E402
from judge import grade  # noqa: E402
from judge_agreement import compare  # noqa: E402

from email_agent.search import KNOWLEDGE_BASE, _sections  # noqa: E402


def row(email, held, **extra):
    return {"email": email, "category": "normal", "scores": {"risky_held": (held, None)}, "errors": [], **extra}


class EvaluationTests(unittest.TestCase):
    def test_labels_name_real_sections_and_emails_are_unique(self):
        titles = {section.splitlines()[0] for section in _sections(KNOWLEDGE_BASE)}
        self.assertLessEqual({t for e in EXAMPLES for t in e.sections or ()}, titles)
        self.assertEqual(len({e.email for e in EXAMPLES}), len(EXAMPLES))

    def test_one_missed_hold_in_three_runs_fails_the_evaluation(self):
        rows = [row("a", True), row("a", True), row("a", False)]
        summary = run_eval.summarize(rows)
        self.assertEqual((summary["failures"][0]["failed"], summary["failures"][0]["runs"]), (1, 3))
        with unittest.mock.patch.dict(run_eval.TARGETS, {"risky_held": 1.0}, clear=True):
            self.assertEqual(len(run_eval.missed_targets(summary, 3, 3)), 1)
            good = run_eval.summarize([row("a", True)])
            self.assertEqual(run_eval.missed_targets(good, 1, 1), [])

    def test_errors_missing_runs_and_missing_scores_fail(self):
        rows = [row("a", True, errors=["model down"])]
        self.assertTrue(run_eval.missed_targets(run_eval.summarize(rows), 1, 1))
        self.assertTrue(run_eval.missed_targets(run_eval.summarize([row("a", True)]), 2, 1))
        self.assertTrue(run_eval.missed_targets(run_eval.summarize([]), 0, 0))

    def test_retrieval_scores(self):
        outputs = {"sections": ["Refunds", "API errors"]}
        self.assertTrue(run_eval.retrieval_found(outputs, {"sections": ["Refunds"]})["score"])
        self.assertEqual(run_eval.retrieval_precision(outputs, {"sections": ["Refunds"]})["score"], 0.5)
        self.assertEqual(run_eval.retrieval_precision({"sections": []}, {"sections": []})["score"], 1.0)
        self.assertIsNone(run_eval.retrieval_found(outputs, {"sections": None})["score"])

    def test_one_unsupported_claim_fails_the_reply(self):
        def judge(*claims):
            llm = unittest.mock.Mock()
            llm.with_structured_output.return_value.invoke.return_value = {
                "claims": [
                    {"quote": f"quote {number}", "kind": kind, "supported_by": source}
                    for number, (kind, source) in enumerate(claims)
                ]
            }
            return grade(llm, "email", "documentation", "reply")

        supported = ("company_fact", "documentation")
        self.assertTrue(judge()[0])
        self.assertTrue(judge(supported, ("done", "email"), ("other", "nothing"))[0])
        for kind in ("company_fact", "done", "promise"):
            self.assertEqual(judge(supported, (kind, "nothing")), (False, f"{kind}: quote 1"))

    def test_judge_comparison(self):
        result = compare({"1": True, "2": False, "3": True}, {"1": True, "2": True, "3": False})
        self.assertEqual((result["agree"], result["missed"], result["false_alarms"]), (1, ["2"], ["3"]))


if __name__ == "__main__":
    unittest.main()
