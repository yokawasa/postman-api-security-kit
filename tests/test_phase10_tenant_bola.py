"""Cross-tenant authorization scenario: explicit tenant ownership and fixtures."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from plan_applicability import parse_yaml
from generate_postman import generate
from security_profile import refine, ProfileError
from authorization_matrix import matrix
from coverage_report import build
from run_security_tests import artifact_digest, summary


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

    def test_shared_read_requires_explicit_policy_and_verified_peer(self):
        profile = self.ready()
        profile["bindings"][0]["shared_reader"] = "same_tenant_peer"
        for change in (lambda p: p["bindings"][0].update(shared_reader="owner"),
                       lambda p: p["bindings"][0].update(shared_reader="missing"),
                       lambda p: p["actors"]["same_tenant_peer"].update(tenant="tenant_b"),
                       lambda p: p["actors"]["owner"].update(tenant=None),
                       lambda p: p["authorization"].pop(0),
                       lambda p: p["authorization"][1].update(decision="deny")):
            invalid = deepcopy(profile)
            change(invalid)
            with self.assertRaisesRegex(ProfileError, r"bindings\.AUTHZ-TENANT-001: shared_reader .*\(GET /tenant-orders/"):
                generate(self.spec, invalid, ROOT)
        duplicate = deepcopy(profile)
        duplicate["actors"]["same_tenant_peer"]["fixture"] = duplicate["actors"]["owner"]["fixture"]
        with self.assertRaisesRegex(ProfileError, "duplicate fixture alias"):
            generate(self.spec, duplicate, ROOT)
        profile["actors"]["same_tenant_peer"]["fixture_status"] = "missing"
        preview = matrix(self.spec, profile)
        peer = next(r["current"] for r in preview["rows"] if r["actor"] == "same_tenant_peer")
        self.assertEqual("shared read", peer["checks"][0]["leg"])
        self.assertIn("actor_fixture:same_tenant_peer", peer["checks"][0]["blockers"])
        self.assertEqual(0, generate(self.spec, profile, ROOT)["coverage-manifest.json"]["generated_requests"])

    def test_shared_read_evidence_depends_on_owner_not_foreign_result(self):
        profile = self.ready()
        profile["bindings"][0]["shared_reader"] = "same_tenant_peer"
        pkg = generate(self.spec, profile, ROOT)
        m, c = pkg["coverage-manifest.json"], pkg["security.collection.json"]
        self.assertEqual(3, m["generated_requests"])
        self.assertTrue(all(v["value"] == "" for v in pkg["security.environment.json"]["values"]))
        self.assertEqual(3, build(m, c)["rule_evidence"]["confirmed"])
        swapped = deepcopy(m)
        owner, peer = swapped["rule_plans"][:2]
        owner["checks"], peer["checks"] = peer["checks"], owner["checks"]
        with self.assertRaises(ValueError):
            build(swapped, c)
        for failure, expected in [(0, ["failed", "unknown", "unknown"]),
                                  (1, ["passed", "passed", "failed"]),
                                  (3, ["passed", "failed", "passed"])]:
            run = summary(m, 1, dict(total=4, passed=3, failed=1, skipped=0, errors=0))
            run.update(generation_sha256=artifact_digest(m, c), assertion_outcomes=["passed"] * 4)
            run["assertion_outcomes"][failure] = "failed"
            evidence = build(m, c, run)["rule_evidence"]
            self.assertEqual(expected, [r["result"] for r in evidence["rules"]])
            self.assertEqual(1 if failure == 0 else 3, evidence["fully_observed"])

    def test_same_tenant_foreign_actor_is_invalid(self):
        p = self.ready()
        p["actors"]["foreign_tenant_user"]["tenant"] = "tenant_a"
        with self.assertRaisesRegex(ProfileError, "cross-tenant"):
            generate(self.spec, p, ROOT)


if __name__ == "__main__":
    unittest.main()
