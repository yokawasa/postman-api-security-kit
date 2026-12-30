"""Offline policy review and changes to planned checks."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from authorization_matrix import cell, markdown, matrix
from plan_applicability import parse_yaml
from profile_review import ReviewError, safe_merge
from security_profile import ProfileError, validate_profile
from skill_workflow import propose


class MatrixTests(unittest.TestCase):
    def setUp(self):
        self.spec = parse_yaml(ROOT / "examples/openapi/orders-tenant.yaml")
        self.profile = parse_yaml(ROOT / "examples/security-profile-tenant.example.yaml")

    def rows(self, previous=None):
        report = matrix(self.spec, self.profile, previous)
        self.assertEqual("not_run", report["execution"])
        return {r["actor"]: r for r in report["rows"]}

    def test_tenant_legs_and_uncovered_peer(self):
        original = deepcopy(self.profile)
        rows = self.rows()
        self.assertEqual(self.profile, original)
        self.assertEqual(3, len(rows))
        self.assertEqual("owner baseline", rows["owner"]["current"]["checks"][0]["leg"])
        peer = rows["same_tenant_peer"]["current"]
        self.assertEqual("allow", peer["decision"])
        self.assertEqual([], peer["checks"])
        self.assertEqual("no matching template binding", peer["gap"])
        denial, = rows["foreign_tenant_user"]["current"]["checks"]
        self.assertEqual([403, 404], denial["statuses"])
        self.assertEqual("blocked", denial["preview"])
        self.assertIn("target_authorization", denial["blockers"])
        self.profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for item in ("owner", "foreign_tenant_user"):
            self.profile["actors"][item]["fixture_status"] = "verified"
        self.profile["resources"]["tenant_resource"]["fixture_status"] = "verified"
        ready = self.rows()
        self.assertEqual("generated", ready["owner"]["current"]["checks"][0]["preview"])
        self.assertEqual("no execution evidence", ready["foreign_tenant_user"]["current"]["gap"])
        self.assertEqual(peer, ready["same_tenant_peer"]["current"])

    def test_change_statuses_without_changing_baseline(self):
        previous = deepcopy(self.profile)
        self.profile["bindings"][0]["allowed_statuses"] = [404]
        rows = self.rows(previous)
        self.assertEqual("unchanged", rows["owner"]["change"])
        self.assertEqual("unchanged", rows["same_tenant_peer"]["change"])
        row = rows["foreign_tenant_user"]
        self.assertEqual("changed", row["change"])
        self.assertEqual([403, 404], row["previous"]["checks"][0]["statuses"])
        self.assertEqual([404], row["current"]["checks"][0]["statuses"])
        text = markdown(matrix(self.spec, self.profile, previous))
        self.assertIn("denial 403/404", text)
        self.assertIn("denial 404", text)

    def test_declaring_a_rule_does_not_report_its_id_as_changed(self):
        previous = deepcopy(self.profile)
        del previous["authorization"][0]
        row = next(r for r in matrix(self.spec, self.profile, previous)["rows"] if r["actor"] == "owner")
        self.assertIn("decision", row["changed_fields"])
        self.assertNotIn("rule_id", row["changed_fields"])

    def test_added_removed_and_absent_owner(self):
        previous = deepcopy(self.profile)
        self.profile["authorization"] = self.profile["authorization"][2:]
        rows = self.rows(previous)
        self.assertEqual("removed", rows["same_tenant_peer"]["change"])
        self.assertIsNone(rows["same_tenant_peer"]["current"])
        self.assertEqual("undeclared", rows["owner"]["current"]["decision"])
        self.assertEqual("policy needed", rows["owner"]["current"]["gap"])
        reverse = matrix(self.spec, previous, self.profile)
        self.assertEqual(["same_tenant_peer"], [r["actor"] for r in reverse["rows"] if r["change"] == "added"])

    def test_review_only_decisions_and_markdown(self):
        peer = self.profile["authorization"][1]
        for decision in ("conditional", "filtered"):
            peer["decision"] = decision
            peer.pop("notes", None)
            self.assertTrue(validate_profile(self.profile, self.spec, ROOT))
            peer["notes"] = "  "
            self.assertTrue(validate_profile(self.profile, self.spec, ROOT))
            peer["notes"] = "Region | A\n<img src=x> __link__ https://example.invalid www.example.invalid"
            report = matrix(self.spec, self.profile)
            text = markdown(report)
            self.assertIn("manual check required", text)
            self.assertIn(decision, text)
            self.assertNotIn("<img", text)
            self.assertNotIn("Region |", text)
            self.assertNotIn("__link__", text)
            self.assertNotIn("https://", text)
            self.assertNotIn("www.", text)
        peer.update(decision="unknown", notes="Ask who may share")
        self.assertEqual("policy needed", self.rows()["same_tenant_peer"]["current"]["gap"])

    def test_confirmation_cannot_override_unresolved_or_conflicting_rules(self):
        for actor in ("owner", "foreign_tenant_user"):
            rule = next(r for r in self.profile["authorization"] if r["actor"] == actor)
            old = rule["decision"]
            for decision in ("unknown", "conditional", "filtered", "deny" if actor == "owner" else "allow"):
                rule.update(decision=decision, notes="Only in this region")
                with self.assertRaises(ProfileError):
                    self.rows()
            rule["decision"] = old

    def test_draft_does_not_invent_peer_role(self):
        answers = {"operation": {"method": "GET", "path": "/tenant-orders/{orderId}"},
                   "policy": "tenant_shared_cross_denied", "denial_statuses": [404],
                   "owner": {"role": "user", "tenant": "tenant_a"},
                   "peer": {"role": "user", "tenant": "tenant_b"}}
        self.profile = propose(self.spec, answers, ROOT)
        rows = self.rows()
        self.assertEqual("unreviewed", rows["same_tenant_peer"]["current"]["role"])
        self.assertEqual("allow", rows["same_tenant_peer"]["current"]["decision"])
        self.assertEqual("proposed", rows["owner"]["current"]["checks"][0]["review"])
        self.assertEqual(1, len(self.profile["bindings"]))

    def test_later_draft_keeps_the_reviewed_peer(self):
        other = "/tenant-invoices/{invoiceId}"
        self.spec["paths"][other] = json.loads(
            json.dumps(self.spec["paths"]["/tenant-orders/{orderId}"]).replace("orderId", "invoiceId"))

        def draft(path):
            return propose(self.spec, {"operation": {"method": "GET", "path": path},
                                       "policy": "tenant_shared_cross_denied", "denial_statuses": [404],
                                       "owner": {"role": "user", "tenant": "tenant_a"},
                                       "peer": {"role": "user", "tenant": "tenant_b"}}, ROOT)

        current, proposed = draft("/tenant-orders/{orderId}"), draft(other)
        current["actors"]["same_tenant_peer"].update(role="user", fixture_status="configured")
        merged = safe_merge(current, proposed, self.spec, ROOT)
        self.assertEqual(current["actors"]["same_tenant_peer"], merged["actors"]["same_tenant_peer"])
        self.assertEqual(2, len(merged["bindings"]))
        for field, value in (("tenant", "tenant_c"), ("fixture", "another_peer"), ("role", "admin")):
            changed = deepcopy(proposed)
            changed["actors"]["same_tenant_peer"][field] = value
            with self.subTest(field=field), self.assertRaises(ReviewError):
                safe_merge(current, changed, self.spec, ROOT)

    def test_cells_keep_word_boundaries(self):
        for space in ("\t", "\u00a0", "\u3000", "\n"):
            self.assertEqual("owner only", cell(f"owner{space}only"))
        self.assertEqual("a&#8205;b", cell("a\u200db"))

    def test_missing_decision_does_not_also_require_notes(self):
        del self.profile["authorization"][1]["decision"]
        errors = "; ".join(validate_profile(self.profile, self.spec, ROOT))
        self.assertIn("'decision' is a required property", errors)
        self.assertNotIn("'notes'", errors)

    def test_redirected_output_is_utf8_in_any_locale(self):
        result = subprocess.run([sys.executable, "scripts/authorization_matrix.py", "--spec",
                                 "examples/openapi/orders-tenant.yaml", "--profile",
                                 "examples/security-profile-tenant.example.yaml"],
                                cwd=ROOT, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp932"})
        self.assertEqual(0, result.returncode)
        self.assertIn("\u00b7", result.stdout.decode("utf-8"))

    def test_cli_reports_unruled_operations_without_target_or_fixture_values(self):
        data = subprocess.check_output([sys.executable, "scripts/authorization_matrix.py",
                                        "--spec", "examples/openapi/orders.yaml", "--profile",
                                        "examples/security-profile.example.yaml", "--format", "json"],
                                       cwd=ROOT, text=True)
        self.assertIn("PATCH /orders/{orderId}", json.loads(data)["operations_without_rules"])
        self.assertNotIn("example.invalid", data)
        self.assertNotIn("base_url", data)

    def test_check_context_changes_without_disclosing_values(self):
        previous = deepcopy(self.profile)
        self.profile["bindings"][0]["oracle"] = "Revised private expectation for a denied request"
        self.profile["resources"]["tenant_resource"].update(
            fixture="sensitive_resource", protected_properties=["private_marker"])
        self.profile["actors"]["foreign_tenant_user"]["fixture"] = "private_actor"
        report = matrix(self.spec, self.profile, previous)
        row = next(r for r in report["rows"] if r["actor"] == "foreign_tenant_user")
        self.assertEqual("changed", row["change"])
        self.assertEqual({"oracle", "actor_fixture", "resource_fixture", "protected_properties"},
                         set(row["changed_fields"]))
        for text in (json.dumps(report), markdown(report)):
            self.assertIn("oracle", text)
            for value in ("Revised private", "sensitive_resource", "private_marker", "private_actor"):
                self.assertNotIn(value, text)

    def test_owner_only_draft_and_conflicting_proposal(self):
        self.spec = parse_yaml(ROOT / "examples/openapi/orders.yaml")
        answers = {"operation": {"method": "GET", "path": "/orders/{orderId}"},
                   "policy": "owner_only", "denial_statuses": [403, 404],
                   "owner": {"role": "user", "tenant": "tenant_a"},
                   "peer": {"role": "user", "tenant": "tenant_a"}}
        self.profile = propose(self.spec, answers, ROOT)
        rows = self.rows()
        self.assertEqual({"owner", "non_owner"}, set(rows))
        self.assertEqual("deny", rows["non_owner"]["current"]["decision"])
        self.profile["authorization"][0]["decision"] = "allow"
        self.assertEqual("binding conflicts with policy", self.rows()["non_owner"]["current"]["gap"])

    def test_cli_markdown_and_bad_inputs(self):
        command = [sys.executable, "scripts/authorization_matrix.py", "--spec",
                   "examples/openapi/orders-tenant.yaml", "--profile",
                   "examples/security-profile-tenant.example.yaml"]
        self.assertIn("# Authorization matrix", subprocess.check_output(command, cwd=ROOT, encoding="utf-8"))
        for previous in ("missing-profile.yaml", "examples/security-profile.example.yaml"):
            result = subprocess.run(command + ["--previous", previous], cwd=ROOT,
                                    capture_output=True, encoding="utf-8")
            self.assertEqual(1, result.returncode)
            self.assertEqual("", result.stdout)
            self.assertTrue(result.stderr.startswith("ERROR:"))
