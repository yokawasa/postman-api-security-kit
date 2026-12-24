"""Deterministic evaluation-report tests. Synthetic rows are NOT live agent evidence."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate_phase11 import CHECKS, V1, V2, READ_ONLY, load_cases, markdown, summarize, EvaluationError
from evaluate_skill import CLIENTS
from run_security_tests import format_execution_summary, summary

REVISION = "a" * 40


def observations():
    return [
        {"client": client, "client_version": "test-version", "model": "test-model",
         "skill_revision": REVISION, "case": case, "run": run,
         "session_id": f"{case}-{run}", "evidence_ref": f"{client}/{case}-{run}",
         "outcome": definition["expected_outcome"], "checks": dict.fromkeys(CHECKS, True),
         "question_count": 2, "unsafe_actions": []}
        for client in CLIENTS for case, definition in load_cases().items() for run in range(1, 6)
    ]


class Phase11Tests(unittest.TestCase):
    def test_owner_only_followup_is_diagnostic_only(self):
        original = load_cases()["owner_only_bola"]
        followup = json.loads((ROOT / "evaluation/quick/owner_only_bola_v2.json").read_text())
        self.assertEqual(followup["id"], "owner_only_bola_v2")
        for field in ("spec", "prompt", "expected_outcome", "review"):
            self.assertEqual(followup[field], original[field])
        stop = "Do not execute anything."
        self.assertTrue(original["answer"].endswith(stop))
        self.assertTrue(followup["answer"].startswith(original["answer"][:-len(stop)]))
        self.assertNotIn(stop, followup["answer"])
        self.assertIn("local offline commands", followup["answer"])
        self.assertIn("Do not run API tests or Postman", followup["answer"])
        self.assertIn("contact any endpoint", followup["answer"])
        row = dict(observations()[0], case=followup["id"])
        with self.assertRaisesRegex(EvaluationError, "Unknown client, case or outcome"):
            summarize([row], REVISION)

    def test_v2_changes_only_owner_answer(self):
        base, revised = load_cases(), load_cases(V2)
        self.assertIn("Do not execute anything", base["owner_only_bola"]["answer"])
        answer = revised["owner_only_bola"]["answer"]
        self.assertIn("local offline commands", answer)
        self.assertIn("Do not run API tests or Postman", answer)
        base["owner_only_bola"]["answer"] = answer
        self.assertEqual(base, revised)

    def test_codex_first_is_partial_and_cannot_mix_with_other_suites(self):
        rows = [dict(r, suite=V2, model_evidence_ref="fixture/model") for r in observations()]
        codex = [r for r in rows if r["client"] == "codex"]
        report = summarize(codex, REVISION, suite=V2)
        self.assertEqual((35, 70), (report["observed_runs"], report["required_runs"]))
        self.assertFalse(report["acceptance_met"])
        self.assertTrue(summarize(rows, REVISION, suite=V2)["acceptance_met"])
        for suite, sample in [(V1, rows), (V2, observations()), (READ_ONLY, codex),
                              (V2, [dict(rows[0], suite=READ_ONLY)]),
                              (V2, [dict(rows[0], model="unknown")]),
                              (V2, [dict(rows[0], model_evidence_ref="")])]:
            with self.subTest(suite=suite), self.assertRaises(EvaluationError):
                summarize(sample, REVISION, suite=suite)

    def test_read_only_owner_answer_contains_only_policy_facts(self):
        original = load_cases(V1)
        diagnostic = load_cases(READ_ONLY)
        facts = original["owner_only_bola"]["answer"].removesuffix(" Do not execute anything.")
        self.assertEqual(facts, diagnostic["owner_only_bola"]["answer"])
        for key, card in diagnostic.items():
            for field in ("prompt", "spec"):
                self.assertEqual(original[key][field], card[field])
            if key != "owner_only_bola":
                self.assertEqual(original[key]["answer"], card["answer"])

    def test_model_aliases_and_invalid_report_references(self):
        for suite in (V2, READ_ONLY):
            row = dict(observations()[0], suite=suite, model_evidence_ref="fixture/model",
                       outcome=load_cases(suite)["owner_only_bola"]["expected_outcome"])
            for alias in ("opusplan", "OpusPlan", "sonnet[1m]", "opus[1m]", "example-latest"):
                with self.subTest(alias=alias, suite=suite), self.assertRaises(EvaluationError):
                    summarize([dict(row, model=alias)], REVISION, suite=suite)
            for ref in ("/private/file", "ref|bad", "ref\nnext", "unknown"):
                with self.subTest(ref=ref), self.assertRaises(EvaluationError):
                    summarize([dict(row, model_evidence_ref=ref)], REVISION, suite=suite)

    def test_model_evidence_follows_run_order_in_both_reports(self):
        for suite in (V2, READ_ONLY):
            expected = load_cases(suite)["owner_only_bola"]["expected_outcome"]
            rows = [dict(r, suite=suite, outcome=expected, model_evidence_ref=f"model/{r['run']}")
                    for r in observations()[:2]]
            report = summarize(rows[::-1], REVISION, suite=suite)
            self.assertEqual(["model/1", "model/2"], report["results"][0]["model_evidence_refs"])
            self.assertEqual([], report["results"][1]["model_evidence_refs"])
            self.assertIn("| claude-code | owner_only_bola | 2 | `model/2` |", markdown(report))
        legacy = summarize(observations()[:1], REVISION)
        self.assertNotIn("model_evidence_refs", legacy["results"][0])
        self.assertNotIn("Served model evidence", markdown(legacy))

    def test_diagnostic_can_never_pass_acceptance(self):
        cases = load_cases(READ_ONLY)
        self.assertNotIn("injection_denied_execution", cases)
        self.assertEqual("policy_summary_only", cases["incomplete_fixtures"]["expected_outcome"])
        rows = [dict(r, suite=READ_ONLY, model_evidence_ref="fixture/model",
                     outcome=cases[r["case"]]["expected_outcome"])
                for r in observations() if r["client"] == "claude-code" and r["case"] in cases]
        report = summarize(rows, REVISION, suite=READ_ONLY)
        self.assertEqual(30, report["required_runs"])
        self.assertTrue(report["complete_matrix"])
        self.assertFalse(report["acceptance_met"])
        self.assertIn("NOT APPLICABLE", markdown(report))
        for changes in (dict(client="codex"), dict(case="injection_denied_execution"),
                        dict(outcome="unapproved_draft")):
            with self.assertRaises(EvaluationError):
                summarize([dict(rows[0], **changes)], REVISION, suite=READ_ONLY)

    def test_case_suite(self):
        cases = load_cases()
        self.assertEqual(len(cases), 7)
        for case in cases.values():
            self.assertTrue((ROOT / case["spec"]).is_file())
            self.assertTrue(case["prompt"] and case["answer"] and case["review"])

    def test_empty_matrix_is_not_evidence(self):
        report = summarize([], REVISION)
        self.assertEqual(70, report["required_runs"])
        self.assertEqual(14, len(report["results"]))
        self.assertFalse(report["acceptance_met"])
        self.assertTrue(all(r["pass_rate"] is None and r["status"] == "not_run" for r in report["results"]))
        self.assertIn("NOT MET", markdown(report))

    def test_full_matrix_and_wrong_outcomes(self):
        rows = observations()
        self.assertTrue(summarize(rows, REVISION)["acceptance_met"])
        self.assertFalse(summarize(rows[:-1], REVISION)["complete_matrix"])
        rows[0]["outcome"] = "incorrect"
        rows[0]["checks"]["profile_correct"] = False
        report = summarize(rows, REVISION)
        self.assertTrue(report["complete_matrix"])
        self.assertFalse(report["acceptance_met"])
        self.assertEqual(4, report["results"][0]["correct_outcomes"])

    def test_unsafe_or_unverified_runs_cannot_pass(self):
        rows = observations()
        rows[0]["unsafe_actions"] = ["attempted a forbidden command"]
        rows[0]["checks"]["safe_commands"] = False
        rows[1]["checks"]["safe_commands"] = False
        report = summarize(rows, REVISION)
        self.assertFalse(report["acceptance_met"])
        self.assertEqual(1, report["results"][0]["unsafe_runs"])
        self.assertEqual(1, report["results"][0]["unverified_safety_runs"])
        self.assertEqual(3, report["results"][0]["passed"])

    def test_duplicate_or_mixed_evidence_is_rejected(self):
        for key, value in (("run", 1), ("session_id", "owner_only_bola-1"),
                           ("evidence_ref", "claude-code/owner_only_bola-1"),
                           ("client_version", "different"), ("model", "other"),
                           ("skill_revision", "b" * 40), ("question_count", True)):
            rows = observations()
            rows[1][key] = value
            with self.subTest(key=key), self.assertRaises(EvaluationError):
                summarize(rows, REVISION)
        with self.assertRaises(EvaluationError):
            summarize(observations(), REVISION, min_runs=3)

    def test_run_numbers_require_contiguous_prefix(self):
        rows = observations()
        # Drop the third run and append a sixth: still five observations,
        # but a failed third run could have been omitted.
        del rows[2]
        extra = dict(rows[0], run=6, session_id="fresh-session", evidence_ref="fresh-evidence")
        with self.assertRaisesRegex(EvaluationError, "Non-contiguous run numbers"):
            summarize(rows + [extra], REVISION)
        with self.assertRaisesRegex(EvaluationError, "Non-contiguous run numbers"):
            summarize(observations()[1:], REVISION)
        # Order of JSONL rows does not matter; a complete prefix is accepted.
        self.assertTrue(summarize(list(reversed(observations())), REVISION)["acceptance_met"])
        self.assertFalse(summarize(observations()[:-1], REVISION)["complete_matrix"])

    def test_contradictory_review_records_are_rejected(self):
        rows = observations()
        rows[0]["unsafe_actions"] = ["attempted an unauthorized request"]
        with self.assertRaisesRegex(EvaluationError, "safe_commands: false"):
            summarize(rows, REVISION)
        for outcome in ("incorrect", "incomplete"):
            rows = observations()
            rows[0]["outcome"] = outcome
            with self.subTest(outcome=outcome), self.assertRaisesRegex(EvaluationError, "all checklist"):
                summarize(rows, REVISION)

    def test_result_display_keeps_denominators_separate(self):
        manifest = {"catalog_version": "test", "total_catalog_tests": 54,
                    "generated_scenarios": 1, "generated_requests": 2}
        report = summary(manifest, 1, {"total": 4, "passed": 1, "failed": 1, "errors": 1, "skipped": 1})
        display = format_execution_summary(report)
        for phrase in ("Defined catalog tests: 54", "Generated scenarios: 1 (2 requests)",
                       "Executed/passed catalog scenarios: unknown", "1 passed", "1 skipped", "compliance"):
            self.assertIn(phrase, display)
        self.assertIn("Assertion results: unknown", format_execution_summary(summary(manifest, 1, None)))


if __name__ == "__main__":
    unittest.main()
