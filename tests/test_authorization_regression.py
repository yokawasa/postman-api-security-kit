"""Offline comparisons across two independently validated revisions."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from authorization_regression import compare, main, markdown
from review_postman import worksheet

SPEC = ROOT / "examples/openapi/orders-tenant.yaml"
PROFILE = ROOT / "examples/security-profile-tenant.example.yaml"
COLLECTION = ROOT / "examples/postman/tenant-checks.json"
OP = "GET /tenant-orders/{orderId}"


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.spec = yaml.safe_load(SPEC.read_bytes())
        self.profile = yaml.safe_load(PROFILE.read_bytes())
        self.old = deepcopy(self.spec), deepcopy(self.profile)

    def diff(self):
        return compare(*self.old, self.spec, self.profile)

    def test_published_pilot_report_matches_the_guide_example(self):
        self.spec["paths"]["/summary"] = {"get": {"responses": {"200": {"description": "OK"}}}}
        self.profile["bindings"].clear()
        sample = (ROOT / "evaluation/tenant-review.md").read_text(encoding="utf-8")
        self.assertEqual("# Synthetic exercise for pilot reviewers\n\n" + markdown(self.diff()) + "\n", sample)

    def test_existing_debt_is_separate(self):
        self.profile["authorization"].reverse()
        report = self.diff()
        self.assertEqual([], report["changes"])
        self.assertEqual([], report["lost_checks"])
        self.assertEqual(3, len(report["questions"]))
        self.assertTrue(all(q["existing"] for q in report["questions"]))
        self.assertEqual("not_run", report["execution"])

    def test_operation_lifecycle(self):
        self.old[0]["paths"]["/existing"] = self.spec["paths"]["/existing"] = {"get": {}}
        self.spec["paths"]["/new|<tag>"] = {"post": {}}
        self.profile.update(authorization=[], bindings=[])
        report = self.diff()
        self.assertEqual(["existing gap", "last rule removed", "new operation"],
                         [r["reason"] for r in report["operations_without_rules"]])
        self.assertEqual(["POST /new|<tag>"], report["added_operations"])
        self.assertNotIn("|<tag>", markdown(report))
        del self.spec["paths"]["/tenant-orders/{orderId}"]
        report = self.diff()
        self.assertEqual([OP], report["removed_operations"])
        self.assertEqual(3, len(report["changes"]))
        self.assertEqual(2, len(report["lost_checks"]))

    def test_security_override_with_unchanged_profile(self):
        self.spec["paths"]["/tenant-orders/{orderId}"]["get"]["security"] = []
        report = self.diff()
        self.assertEqual([OP], report["security_changed"])
        self.assertEqual(3, len(report["changes"]))
        self.assertTrue(all("security" in row["fields"] for row in report["changes"]))

    def test_inherited_requirements(self):
        self.old[0]["security"] = []
        self.spec["security"] = [{}]
        self.assertEqual([], self.diff()["changes"])
        self.old[0]["security"] = [{}, {"bearerAuth": []}]
        self.spec["security"] = [{"bearerAuth": []}, {}]
        self.assertEqual([], self.diff()["changes"])
        self.spec["security"] = [{}]
        self.assertEqual([OP], self.diff()["security_changed"])

    def test_manual_placeholder_is_not_a_lost_check(self):
        spec = yaml.safe_load((ROOT / "examples/openapi/field-visibility.yaml").read_bytes())
        new = yaml.safe_load((ROOT / "examples/security-profile-field-detail.example.yaml").read_bytes())
        old = deepcopy(new)
        old["bindings"][0].update(decision="deny", allowed_statuses=[403])
        del old["bindings"][0]["visible_properties"]
        old["authorization"][1]["decision"] = "deny"
        self.assertEqual([], compare(spec, old, spec, new)["lost_checks"])

    def test_changed_subject_values_are_visible(self):
        self.profile["actors"]["same_tenant_peer"].update(tenant="tenant_b", role="admin")
        report = self.diff()
        row = report["changes"][0]
        self.assertEqual(("tenant_a", "tenant_b"), (row["previous"]["tenant"], row["current"]["tenant"]))
        text = markdown(report)
        self.assertIn("tenant tenant_b", text)
        self.assertIn("role admin", text)

    def test_failures_name_the_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "broken.yaml"
            broken.write_text("private-value: 1\n")
            valid = {"--previous-spec": SPEC, "--previous-profile": PROFILE, "--spec": SPEC, "--profile": PROFILE}
            for flag, code, stage in (("--previous-profile", 3, "previous OpenAPI"), ("--profile", 1, "current OpenAPI")):
                args = [str(v) for pair in {**valid, flag: broken}.items() for v in pair]
                with redirect_stderr(io.StringIO()) as errors:
                    self.assertEqual(code, main(args))
                self.assertIn(stage, errors.getvalue())
                self.assertNotIn("private-value", errors.getvalue())

    def test_added_rows_render(self):
        self.old[1].update(authorization=[], bindings=[])
        self.assertIn("added | — | allow", markdown(self.diff()))

    def test_policy_and_planned_status_changes(self):
        self.profile["authorization"][1].update(decision="unknown", notes="private explanation")
        self.profile["bindings"][0].update(oracle="private criterion for cross-tenant denial", allowed_statuses=[404])
        self.profile["actors"]["same_tenant_peer"]["fixture"] = "private_alias"
        report = self.diff()
        self.assertEqual([], report["lost_checks"])
        denial, peer = report["changes"]
        self.assertEqual(["checks", "oracle"], denial["fields"])
        self.assertIn("actor_fixture", peer["fields"])
        self.assertEqual("unknown", peer["current"]["decision"])
        self.assertEqual(["policy needed"], [q["gap"] for q in report["questions"] if not q["existing"]])
        self.assertNotIn("private", json.dumps(report) + markdown(report))
        self.assertIn("denial 403/404", markdown(report))

    def test_loss_of_generation_and_removal_of_blocked_plan(self):
        old = self.old[1]
        old["target"].update(authorization_confirmed=True, isolated_environment=True)
        for kind in ("actors", "resources"):
            for item in old[kind].values():
                item["fixture_status"] = "verified"
        self.assertEqual([("generated", "blocked")] * 2,
                         [(r["previous"], r["current"]) for r in self.diff()["lost_checks"]])
        self.old = self.spec, deepcopy(self.profile)
        self.profile["bindings"].clear()
        self.assertEqual({"denial", "owner baseline"}, {r["leg"] for r in self.diff()["lost_checks"]})

    def test_previous_selections_and_stale_review(self):
        sheet = worksheet(SPEC.read_bytes(), PROFILE.read_bytes(), COLLECTION.read_bytes())
        sheet["rules"][0]["candidates"][0]["review"] = "reuse"
        self.profile["bindings"].clear()
        with tempfile.TemporaryDirectory() as tmp:
            review, current = Path(tmp) / "review.json", Path(tmp) / "current.yaml"
            review.write_text(json.dumps(sheet))
            current.write_text(yaml.safe_dump(self.profile))
            args = list(map(str, ["--previous-spec", SPEC, "--previous-profile", PROFILE, "--spec", SPEC,
                                  "--profile", current, "--previous-collection", COLLECTION,
                                  "--previous-review", review, "--format", "json"]))
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(0, main(args))
            report = json.loads(out.getvalue())
            self.assertEqual([{"request": "root.1.1", "event": "root.1.1#1"}],
                             [c for r in report["changes"] for c in r["revisit"]])
            args[3] = str(current)
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
                self.assertEqual(1, main(args))
                self.assertEqual("", out.getvalue())
