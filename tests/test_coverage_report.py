"""Offline reporting with synthetic profiles and execution evidence."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from coverage_report import build, check_answers, main, markdown
from generate_postman import generate, write_package
from plan_applicability import parse_yaml
from run_security_tests import artifact_digest, summary
from skill_workflow import propose


class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = parse_yaml(ROOT / "examples/openapi/orders.yaml")
        cls.profile = parse_yaml(ROOT / "examples/security-profile.example.yaml")
        ready = deepcopy(cls.profile)
        ready["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for fixture in ready[group].values():
                fixture["fixture_status"] = "verified"
        cls.ready = ready
        cls.package = generate(cls.spec, ready, ROOT)
        cls.manifest = cls.package["coverage-manifest.json"]
        cls.collection = cls.package["security.collection.json"]

    def run_data(self, code=0, counts=None):
        data = summary(self.manifest, code, counts)
        data["generation_sha256"] = artifact_digest(self.manifest, self.collection)
        return data

    def test_blocked_and_exact_answer_match(self):
        answers = dict(operation=self.profile["bindings"][0]["operation"], policy="owner_only",
                       owner=dict(role="user", tenant="a"), peer=dict(role="user", tenant="a"),
                       denial_statuses=[404])
        draft = propose(self.spec, answers, ROOT)
        package = generate(self.spec, draft, ROOT)
        pair = package["coverage-manifest.json"], package["security.collection.json"]
        self.assertEqual("owner_only", check_answers(self.spec, draft, answers, *pair))
        with self.assertRaises(ValueError):
            check_answers(self.spec, draft, {**answers, "denial_statuses": [403]}, *pair)
        report = build(*pair)
        self.assertEqual(1, report["binding_counts"]["blocked"])
        self.assertIn("binding_review", report["bindings"][0]["missing"])
        self.assertEqual(0, report["generated_requests"])
        self.assertIsNone(report["execution"]["assertions"])
        self.assertIn("AUTHZ-TENANT-001", report["catalog"]["structural_candidates"])

    def test_aggregate_execution_never_becomes_a_scenario_pass(self):
        for code, counts, status in (
            (0, dict(total=3, passed=3, failed=0, errors=0, skipped=0), "passed"),
            (1, dict(total=3, passed=1, failed=1, errors=1, skipped=0), "failed"),
            (0, dict(total=3, passed=2, failed=0, errors=0, skipped=1), "failed"),
            (1, None, "incomplete"),
        ):
            with self.subTest(status=status):
                report = build(self.manifest, self.collection, self.run_data(code, counts))
                self.assertEqual(status, report["execution"]["status"])
                self.assertEqual(counts, report["execution"]["assertions"])
                self.assertTrue(all(v is None for v in report["scenario_results"].values()))
                self.assertIn("Owner can read", markdown(report))
                self.assertEqual(2, len(report["bindings"][0]["requests"]))
                self.assertIn("unknown", markdown(report))

    def test_profile_order_and_collection_order_are_independent(self):
        profile = deepcopy(self.ready)
        extra = deepcopy(profile["bindings"][0])
        extra.update(test_id="AUTHZ-OBJ-002", isolation_verified=True)
        extra["operation"]["method"] = "PATCH"
        profile["bindings"].insert(0, extra)
        profile["authorization"].append({**profile["authorization"][0], "operation": "PATCH /orders/{orderId}"})
        for review, expected in (("confirmed", "unsupported"), ("not_applicable", "not_applicable")):
            extra["review_state"] = review
            pkg = generate(self.spec, profile, ROOT)
            report = build(pkg["coverage-manifest.json"], pkg["security.collection.json"])
            first, second = report["bindings"]
            self.assertEqual(expected, first["status"])
            self.assertEqual("AUTHZ-OBJ-002", first["test_id"])
            self.assertEqual(0, second["requests"][0]["folder_index"])
            self.assertEqual(1, second["rule"]["binding_index"])
            self.assertEqual(1, report["binding_counts"][expected])
            self.assertTrue(markdown(report).isascii())

    def test_mismatched_or_inconsistent_inputs(self):
        run = self.run_data(0, dict(total=3, passed=3, failed=0, errors=0, skipped=0))
        for change in ({"generation_sha256": None}, {"execution_status": "failed"},
                       {"generated_requests": 4}, {"cli_exit_code": 1},
                       {"executed_assertions": {**run["executed_assertions"], "total": 2}}):
            with self.assertRaises(ValueError):
                build(self.manifest, self.collection, {**run, **change})
        for field, value in (("profile_review_state", "proposed"), ("expected_decision", "allow")):
            changed = deepcopy(self.manifest)
            changed["generation_traceability"][0][field] = value
            with self.assertRaises(ValueError):
                build(changed, self.collection)
        changed = deepcopy(self.collection)
        changed["info"]["name"] = "other"
        with self.assertRaises(ValueError):
            build(self.manifest, changed, run)
        changed = deepcopy(self.manifest)
        changed["generation_traceability"][0]["requests"][0]["assertions"] = ["stale"]
        with self.assertRaises(ValueError):
            build(changed, self.collection)

    def test_cli_without_environment_or_free_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "package"
            data = deepcopy(self.package)
            data["coverage-manifest.json"]["outcomes"][0]["reason"] = "PRIVATE"
            write_package(data, package)
            (package / "security.environment.json").unlink()
            for fmt in ("json", "markdown"):
                stdout = io.StringIO()
                with redirect_stdout(stdout), patch("subprocess.run", side_effect=AssertionError):
                    self.assertEqual(0, main(["--package", str(package), "--format", fmt]))
                self.assertNotIn("PRIVATE", stdout.getvalue())
                if fmt == "json":
                    self.assertEqual(1, json.loads(stdout.getvalue())["binding_counts"]["generated"])
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(1, main(["--package", str(package), "--execution", "missing"]))
            self.assertFalse(output.getvalue())
            with patch("coverage_report.markdown", side_effect=ValueError("PRIVATE")):
                with redirect_stderr(io.StringIO()) as errors:
                    self.assertEqual(1, main(["--package", str(package)]))
                self.assertNotIn("PRIVATE", errors.getvalue())
