"""Evidence for paired field visibility reads."""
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


class FieldVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.spec_path = ROOT / "examples/openapi/field-visibility.yaml"
        self.spec = parse_yaml(self.spec_path)
        self.profile = parse_yaml(ROOT / "examples/security-profile-field-detail.example.yaml")
        self.profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for entry in self.profile[group].values():
                entry["fixture_status"] = "verified"
        self.binding = self.profile["bindings"][0]
        self.binding["isolation_verified"] = True

    def test_policy_and_fixture_gates(self):
        for change in (lambda p: p["authorization"].pop(0),
                       lambda p: p["authorization"][1].update(decision="allow"),
                       lambda p: p["bindings"][0].update(allowed_statuses=[403]),
                       lambda p: p["actors"]["owner"].update(tenant="other"),
                       lambda p: p["bindings"][0].update(visible_properties=["id", "unitCost"]),
                       lambda p: p["bindings"][0].update(visible_properties=["description"]),
                       lambda p: p["resources"]["sensitive_record"].pop("protected_properties")):
            profile = deepcopy(self.profile)
            change(profile)
            with self.assertRaises(ProfileError):
                generate(self.spec, profile, ROOT)
        self.binding["isolation_verified"] = False
        self.profile["actors"]["owner"]["fixture_status"] = "configured"
        for row in matrix(self.spec, self.profile)["rows"]:
            check = row["current"]["checks"][0]
            self.assertEqual([200], check["statuses"])
            self.assertEqual(["description", "id"], check["visible"])
            self.assertEqual({"field_fixture_isolation", "actor_fixture:owner"}, set(check["blockers"]))

    def test_unsupported_contracts(self):
        for key in ("internalNote", "description"):
            spec = deepcopy(self.spec)
            spec["components"]["schemas"]["Order"]["properties"][key] = {"$ref": "external.yaml"}
            manifest = generate(spec, self.profile, ROOT)["coverage-manifest.json"]
            self.assertEqual(["unsupported"], [o["status"] for o in manifest["outcomes"] if "rule" in o])
        self.binding.pop("visible_properties")
        self.binding.update(decision="deny", allowed_statuses=[403])
        self.profile["authorization"][1]["decision"] = "deny"
        pkg = generate(self.spec, self.profile, ROOT)
        self.assertEqual(0, build(pkg["coverage-manifest.json"], pkg["security.collection.json"])["generated_requests"])
        self.assertIn("manual check required", [r["current"]["gap"] for r in matrix(self.spec, self.profile)["rows"]])

    def test_separate_fixture_sets_for_multiple_field_lists(self):
        profile = parse_yaml(ROOT / "examples/security-profile-field-list.example.yaml")
        profile["target"] = self.profile["target"]
        for group in ("actors", "resources"):
            for entry in profile[group].values():
                entry["fixture_status"] = "verified"
        profile["bindings"][0]["isolation_verified"] = True
        route = deepcopy(self.spec["paths"]["/order-views"])
        route["get"]["operationId"] = "archive"
        self.spec["paths"]["/archive"] = route
        for rule in list(profile["authorization"]):
            profile["authorization"].append(dict(rule, operation="GET /archive"))
        profile["bindings"].append(dict(profile["bindings"][0], operation={"method": "GET", "path": "/archive"}))
        pkg = generate(self.spec, profile, ROOT)
        report = build(pkg["coverage-manifest.json"], pkg["security.collection.json"])
        self.assertEqual(4, report["generated_requests"])
        keys = {v["key"] for v in pkg["security.environment.json"]["values"]}
        self.assertEqual(2, sum(k.endswith("_ids") for k in keys))

    def test_owner_and_record_evidence_gate_reader(self):
        package = generate(self.spec, self.profile, ROOT)
        m, c = package["coverage-manifest.json"], package["security.collection.json"]
        self.assertEqual(2, m["generated_requests"])
        self.assertTrue(all(v["value"] == "" for v in package["security.environment.json"]["values"]))
        for i, expected in enumerate(("unknown", "unknown", "failed", "failed")):
            run = summary(m, 1, dict(total=4, passed=3, failed=1, errors=0, skipped=0))
            run["generation_sha256"] = artifact_digest(m, c)
            run["assertion_outcomes"] = ["passed"] * 4
            run["assertion_outcomes"][i] = "failed"
            evidence = build(m, c, run)["rule_evidence"]
            self.assertEqual(expected, evidence["rules"][1]["result"])
        m["generation_traceability"][0]["requests"][1]["rule_id"] = m["rule_plans"][0]["rule_id"]
        with self.assertRaises(ValueError):
            build(m, c)

    def test_distinct_tokens_and_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "package"
            profile = Path(tmp) / "profile.yaml"
            profile.write_text(json.dumps(self.profile))
            pkg = generate(self.spec, self.profile, ROOT)
            env = pkg["security.environment.json"]
            values = {v["key"]: v for v in env["values"]}
            values["base_url"]["value"] = self.profile["target"]["base_url"]
            values["actor_owner_token"]["value"] = "synthetic"
            values["actor_reader_token"]["value"] = " synthetic "
            values["fixture_orders_id"]["value"] = "order-1"
            write_package(pkg, package)
            with self.assertRaises(ExecutionError):
                inspect_package(package)
            values["actor_reader_token"]["value"] = "reader"
            (package / "security.environment.json").write_text(json.dumps(env))
            inspect_package(package)
            request = build_request(package, profile, self.spec_path)
            self.assertIn("field visibility", request["authorized_fixture_scope"])
            self.assertEqual(2, len(request["review_summary"]["requests"]))
            collection = pkg["security.collection.json"]
            collection["item"][0]["item"].reverse()
            (package / "security.collection.json").write_text(json.dumps(collection))
            with self.assertRaises(ApprovalError):
                build_request(package, profile, self.spec_path)
