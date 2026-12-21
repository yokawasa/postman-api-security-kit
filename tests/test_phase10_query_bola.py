"""Phase 10: reviewed query-identifier BOLA GET, no inferred policy."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from generate_postman import generate, GenerationError, assertion_names
from plan_applicability import parse_yaml
from security_profile import refine


class QueryBolaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = parse_yaml(ROOT / "examples/openapi/orders-query.yaml")
        cls.profile = parse_yaml(ROOT / "examples/security-profile-query.example.yaml")

    def ready(self):
        profile = deepcopy(self.profile)
        profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for fixture in profile[group].values():
                fixture["fixture_status"] = "verified"
        return profile

    def test_unapproved_query_is_blocked(self):
        result = generate(self.spec, self.profile, ROOT)
        self.assertEqual(0, result["coverage-manifest.json"]["generated_scenarios"])
        blocked = next(
            row for row in result["coverage-manifest.json"]["outcomes"]
            if row["test_id"] == "AUTHZ-OBJ-004"
        )
        self.assertEqual("blocked", blocked["status"])

    def test_confirmed_query_generates_two_gets_and_canary_assertions(self):
        pkg = generate(self.spec, self.ready(), ROOT)
        manifest = pkg["coverage-manifest.json"]
        self.assertEqual(1, manifest["generated_scenarios"])
        self.assertEqual(2, manifest["generated_requests"])
        self.assertIn("AUTHZ-OBJ-004", manifest["supported_test_ids"])
        trace = manifest["generation_traceability"]
        self.assertEqual(1, len(trace))
        self.assertEqual("AUTHZ-OBJ-004", trace[0]["test_id"])
        self.assertEqual("confirmed", trace[0]["profile_review_state"])
        self.assertEqual("generated_only", trace[0]["evidence_status"])
        self.assertEqual(2, len(trace[0]["requests"]))
        self.assertEqual(["Owner can read the fixture before negative testing"],
                         trace[0]["requests"][0]["assertions"])
        self.assertEqual(["Expected authorization denial status", "Owner canary is not disclosed to non-owner"],
                         trace[0]["requests"][1]["assertions"])
        tests = pkg["security.collection.json"]["item"][0]["item"]
        self.assertEqual(2, len(tests))
        for item in tests:
            self.assertEqual("GET", item["request"]["method"])
            self.assertEqual(
                "{{base_url}}/orders/by-id?orderId={{fixture_owner_resource_id}}",
                item["request"]["url"]
            )
        self.assertIn("Owner canary", "\n".join(tests[0]["event"][-1]["script"]["exec"]))
        self.assertIn("not disclosed", "\n".join(tests[1]["event"][-1]["script"]["exec"]))
        self.assertTrue(all(not e["value"] for e in pkg["security.environment.json"]["values"]))

    def test_assertion_names_preserve_apostrophes_and_escaped_quotes(self):
        import json
        title = "Owner's \"quoted\" assertion"
        self.assertEqual([title], assertion_names([
            "pm.test(" + json.dumps(title) + ", function () {",
            "});",
        ]))

    def test_ambiguous_query_identifiers_fail_closed(self):
        spec = deepcopy(self.spec)
        spec["paths"]["/orders/by-id"]["get"]["parameters"].append({
            "name": "tenantId", "in": "query", "required": True,
            "schema": {"type": "string"}
        })
        pkg = generate(spec, self.ready(), ROOT)
        outcome = next(row for row in pkg["coverage-manifest.json"]["outcomes"]
                       if row["test_id"] == "AUTHZ-OBJ-004")
        self.assertEqual("unsupported", outcome["status"])
        self.assertIn("exactly one", outcome["reason"])

    def test_unreviewed_or_invalid_denial_is_not_rendered(self):
        p = self.ready()
        p["bindings"][0]["review_state"] = "proposed"
        pkg = generate(self.spec, p, ROOT)
        self.assertEqual(0, pkg["coverage-manifest.json"]["generated_scenarios"])
        p = self.ready()
        p["bindings"][0]["allowed_statuses"] = [401]
        pkg = generate(self.spec, p, ROOT)
        outcome = next(row for row in pkg["coverage-manifest.json"]["outcomes"]
                       if row["test_id"] == "AUTHZ-OBJ-004")
        self.assertEqual("unsupported", outcome["status"])

    def test_path_bola_behavior_remains_supported(self):
        spec = parse_yaml(ROOT / "examples/openapi/orders.yaml")
        profile = parse_yaml(ROOT / "examples/security-profile.example.yaml")
        profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for fixture in profile[group].values():
                fixture["fixture_status"] = "verified"
        package = generate(spec, profile, ROOT)
        self.assertEqual(1, package["coverage-manifest.json"]["generated_scenarios"])


if __name__ == "__main__":
    unittest.main()
