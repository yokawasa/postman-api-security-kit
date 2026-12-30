"""Read-only role policy, evidence and approval gates."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from authorization_matrix import matrix
from coverage_report import build
from execution_approval import ApprovalError, build_request
from generate_postman import generate, write_package
from plan_applicability import parse_yaml
from run_security_tests import artifact_digest, ExecutionError, inspect_package, summary
from security_profile import ProfileError


class RoleReadTests(unittest.TestCase):
    def setUp(self):
        self.spec_path = ROOT / "examples/openapi/role-read.yaml"
        self.spec = parse_yaml(self.spec_path)
        self.profile = parse_yaml(ROOT / "examples/security-profile-role.example.yaml")
        self.profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for entry in self.profile[group].values():
                entry["fixture_status"] = "verified"
        self.binding = self.profile["bindings"][0]
        self.binding["isolation_verified"] = True

    def test_explicit_role_policy(self):
        for change in (lambda p: p["authorization"].pop(0),
                       lambda p: p["authorization"].pop(1),
                       lambda p: p["actors"]["member"].update(role="admin"),
                       lambda p: p["actors"]["admin"].update(tenant="other"),
                       lambda p: p["resources"]["restricted_report"].update(owner_actor="admin"),
                       lambda p: p["bindings"][0].update(allowed_statuses=[401, 403])):
            profile = deepcopy(self.profile)
            change(profile)
            with self.assertRaises(ProfileError):
                generate(self.spec, profile, ROOT)
        self.binding["isolation_verified"] = False
        self.profile["actors"]["admin"]["fixture_status"] = "configured"
        checks = {r["actor"]: r["current"]["checks"][0] for r in matrix(self.spec, self.profile)["rows"]}
        self.assertEqual([200], checks["admin"]["statuses"])
        self.assertEqual([403], checks["member"]["statuses"])
        self.assertEqual({"actor_fixture:admin", "role_fixture_isolation"}, set(checks["member"]["blockers"]))

    def test_unsupported_contracts(self):
        for changes in ({"security": []}, {"responses": {200: {"$ref": "external.yaml"}}},
                        {"parameters": [{"in": "query", "name": "id", "schema": {"type": "string"}}]}):
            spec = deepcopy(self.spec)
            spec["paths"]["/admin/report"]["get"].update(changes)
            manifest = generate(spec, self.profile, ROOT)["coverage-manifest.json"]
            self.assertEqual(["unsupported"], [o["status"] for o in manifest["outcomes"] if "rule" in o])

    def test_evidence_requires_both_rule_links_and_admin_success(self):
        pkg = generate(self.spec, self.profile, ROOT)
        m, c = pkg["coverage-manifest.json"], pkg["security.collection.json"]
        self.assertTrue(all(v["value"] == "" for v in pkg["security.environment.json"]["values"]))
        self.assertEqual(2, m["generated_requests"])
        for i, result in enumerate(("unknown", "failed", "failed")):
            run = summary(m, 1, dict(total=3, passed=2, failed=1, errors=0, skipped=0))
            run["generation_sha256"] = artifact_digest(m, c)
            run["assertion_outcomes"] = ["passed"] * 3
            run["assertion_outcomes"][i] = "failed"
            by_rule = build(m, c, run)["rule_evidence"]["rules"]
            self.assertEqual(result, by_rule[1]["result"])
        m["rule_plans"][0]["checks"].clear()
        with self.assertRaises(ValueError):
            build(m, c)

    def test_distinct_credentials_and_signed_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            package, policy = Path(tmp) / "package", Path(tmp) / "policy.yaml"
            policy.write_text(json.dumps(self.profile))
            pkg = generate(self.spec, self.profile, ROOT)
            env = pkg["security.environment.json"]
            entries = {v["key"]: v for v in env["values"]}
            entries["base_url"]["value"] = self.profile["target"]["base_url"]
            entries["actor_admin_token"]["value"] = "synthetic"
            entries["actor_member_token"]["value"] = " synthetic "
            entries["canary_report"]["value"] = "test-report-marker"
            write_package(pkg, package)
            with self.assertRaises(ExecutionError):
                inspect_package(package)
            entries["actor_member_token"]["value"] = "other"
            (package / "security.environment.json").write_text(json.dumps(env))
            inspect_package(package)
            request = build_request(package, policy, self.spec_path)
            self.assertIn("role report", request["authorized_fixture_scope"])
            self.assertEqual("AUTHZ-FUNC-008", request["review_summary"]["role_template"])
            self.assertNotIn("test-report-marker", json.dumps(request))
            collection = pkg["security.collection.json"]
            collection["item"][0]["item"].reverse()
            (package / "security.collection.json").write_text(json.dumps(collection))
            with self.assertRaises(ApprovalError):
                build_request(package, policy, self.spec_path)
