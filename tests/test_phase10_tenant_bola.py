"""Cross-tenant authorization scenario: explicit tenant ownership and fixtures."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from plan_applicability import parse_yaml
from generate_postman import generate
from security_profile import refine
from execution_approval import build_request, ApprovalError


class CrossTenantReadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = parse_yaml(ROOT / "examples/openapi/orders-tenant.yaml")
        cls.profile = parse_yaml(ROOT / "examples/security-profile-tenant.example.yaml")

    def ready(self):
        p = deepcopy(self.profile)
        p["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for value in p[group].values():
                value["fixture_status"] = "verified"
        return p

    def test_declarative_unready_does_not_generate(self):
        result = generate(self.spec, self.profile, ROOT)
        self.assertEqual(0, result["coverage-manifest.json"]["generated_scenarios"])

    def test_reviewed_cross_tenant_get_has_owner_baseline_and_denial(self):
        p = self.ready()
        self.assertEqual(1, refine(self.spec, p, ROOT)["profile_assessment_counts"]["ready"])
        result = generate(self.spec, p, ROOT)
        manifest = result["coverage-manifest.json"]
        self.assertEqual(1, manifest["generated_scenarios"])
        self.assertEqual(2, manifest["generated_requests"])
        self.assertIn("AUTHZ-TENANT-001", manifest["supported_test_ids"])
        trace = manifest["generation_traceability"]
        self.assertEqual("AUTHZ-TENANT-001", trace[0]["test_id"])
        items = result["security.collection.json"]["item"][0]["item"]
        self.assertEqual(2, len(items))
        self.assertTrue(all(item["request"]["method"] == "GET" for item in items))
        self.assertIn("{{actor_foreign_tenant_user_token}}", str(items[1]["request"]["auth"]))
        self.assertIn("{{actor_owner_token}}", str(items[0]["request"]["auth"]))
        keys = {entry["key"] for entry in result["security.environment.json"]["values"]}
        self.assertIn("fixture_tenant_resource_id", keys)
        self.assertIn("canary_tenant_resource", keys)

    def test_same_tenant_foreign_actor_is_invalid(self):
        p = self.ready()
        p["actors"]["foreign_tenant_user"]["tenant"] = "tenant_a"
        result = generate(self.spec, p, ROOT)
        self.assertEqual(0, result["coverage-manifest.json"]["generated_scenarios"])
        binding = next(
            r for r in result["coverage-manifest.json"]["outcomes"]
            if r["test_id"] == "AUTHZ-TENANT-001"
        )
        self.assertIn(binding["status"], ("blocked", "unsupported"))


if __name__ == "__main__":
    unittest.main()
