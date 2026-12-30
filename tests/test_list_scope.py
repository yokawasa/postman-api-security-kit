"""A filtered list has one reviewed scope and no owner baseline."""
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


class ListScopeTests(unittest.TestCase):
    def setUp(self):
        self.spec_path = ROOT / "examples/openapi/tenant-list.yaml"
        self.spec = parse_yaml(self.spec_path)
        self.profile = parse_yaml(ROOT / "examples/security-profile-list.example.yaml")
        self.profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for entry in self.profile[group].values():
                entry["fixture_status"] = "verified"
        self.binding = self.profile["bindings"][0]
        self.binding["isolation_verified"] = True

    def test_policy_and_fixture_gates(self):
        self.binding["isolation_verified"] = False
        row = matrix(self.spec, self.profile)["rows"][0]["current"]
        self.assertEqual("filtered", row["checks"][0]["expected"])
        self.assertEqual(["list_fixture_isolation"], row["checks"][0]["blockers"])
        for change in (lambda p: p["authorization"][0].update(decision="allow"),
                       lambda p: p["bindings"][0].update(allowed_statuses=[403]),
                       lambda p: p["actors"]["tenant_user"].update(tenant=None),
                       lambda p: p["resources"]["multi_tenant_records"].update(tenant="other")):
            profile = deepcopy(self.profile)
            change(profile)
            with self.assertRaises(ProfileError):
                generate(self.spec, profile, ROOT)

    def test_reject_incompatible_contracts(self):
        for change in (lambda op: op["parameters"][0].update(required=True),
                       lambda op: op["parameters"][0].update(name="pageId"),
                       lambda op: op["responses"].clear(),
                       lambda op: op["responses"]["200"]["content"]["application/json"]["schema"].update(type="object"),
                       lambda op: op.update(security=[])):
            spec = deepcopy(self.spec)
            change(spec["paths"]["/tenant-orders"]["get"])
            self.binding.update(structural_override=True, structural_override_reason="Explicit review of the list path")
            m = generate(spec, self.profile, ROOT)["coverage-manifest.json"]
            self.assertEqual(0, m["generated_requests"])
            self.assertIn("unsupported", [r["status"] for r in m["outcomes"]])

    def test_accept_equivalent_contracts(self):
        def referenced_path(spec):
            spec["components"]["pathItems"] = {"List": spec["paths"]["/tenant-orders"]}
            spec["paths"]["/tenant-orders"] = {"$ref": "#/components/pathItems/List"}

        def integer_status(spec):
            responses = spec["paths"]["/tenant-orders"]["get"]["responses"]
            responses[200] = responses.pop("200")

        def overridden_parameter(spec):
            spec["paths"]["/tenant-orders"]["parameters"] = [
                {"name": "tenantId", "in": "query", "required": True, "schema": {"type": "string"}}]

        for change in (referenced_path, integer_status, overridden_parameter):
            with self.subTest(change=change.__name__):
                spec = deepcopy(self.spec)
                change(spec)
                manifest = generate(spec, self.profile, ROOT)["coverage-manifest.json"]
                self.assertEqual(1, manifest["generated_requests"])

    def test_referenced_parameter_override_and_duplicates(self):
        self.add_invoice_list()
        route = self.spec["paths"]["/tenant-orders"]
        optional = route["get"]["parameters"][0]
        self.spec["components"]["parameters"] = {
            "Optional": optional, "Required": dict(optional, required=True)
        }
        required_ref = {"$ref": "#/components/parameters/Required"}
        optional_ref = {"$ref": "#/components/parameters/Optional"}
        for path_params, op_params, expected in (
            ([required_ref], [optional_ref], "generated"),
            ([optional_ref], [required_ref], "unsupported"),
            ([required_ref, optional_ref], [optional_ref], "unsupported"),
            ([optional_ref, required_ref], [optional_ref], "unsupported"),
            ([], [required_ref, optional], "unsupported"),
            ([], [optional, required_ref], "unsupported"),
        ):
            with self.subTest(path_params=path_params, op_params=op_params):
                route["parameters"] = path_params
                route["get"]["parameters"] = op_params
                pkg = generate(self.spec, self.profile, ROOT)
                report = build(pkg["coverage-manifest.json"], pkg["security.collection.json"])
                self.assertEqual({"GET /tenant-orders": expected, "GET /invoices": "generated"},
                                 {b["operation"]: b["status"] for b in report["bindings"]})

    def test_external_response_reference_is_unsupported(self):
        content = self.spec["paths"]["/tenant-orders"]["get"]["responses"]["200"]["content"]
        content["application/json"]["schema"] = {"$ref": "./schemas.yaml#/Orders"}
        manifest = generate(self.spec, self.profile, ROOT)["coverage-manifest.json"]
        self.assertIn("unsupported", [r["status"] for r in manifest["outcomes"]])

    def test_legacy_denial_is_manual(self):
        self.binding.update(decision="deny", allowed_statuses=[403])
        self.profile["authorization"][0]["decision"] = "deny"
        self.profile["actors"]["owner"] = dict(self.profile["actors"]["tenant_user"],
                                                fixture="owner", tenant="tenant_b")
        self.profile["resources"]["multi_tenant_records"].update(owner_actor="owner", tenant="tenant_b")
        row = matrix(self.spec, self.profile)["rows"][0]["current"]
        self.assertEqual("manual check required", row["gap"])
        pkg = generate(self.spec, self.profile, ROOT)
        report = build(pkg["coverage-manifest.json"], pkg["security.collection.json"])
        self.assertEqual(0, report["generated_requests"])
        self.assertEqual("manual", report["rule_evidence"]["rules"][0]["checks"][0]["leg"])

    def add_invoice_list(self):
        route = deepcopy(self.spec["paths"]["/tenant-orders"])
        route["get"]["operationId"] = "listInvoices"
        self.spec["paths"]["/invoices"] = route
        other = deepcopy(self.binding)
        other["operation"]["path"] = "/invoices"
        self.profile["bindings"].append(other)
        self.profile["authorization"].append(dict(self.profile["authorization"][0], operation="GET /invoices"))

    def test_invalid_responses_only_block_the_affected_list(self):
        self.add_invoice_list()
        for responses in (None, [], "invalid", {}, {"200": {"$ref": "./responses.yaml#/Orders"}}):
            with self.subTest(responses=responses):
                self.spec["paths"]["/tenant-orders"]["get"]["responses"] = responses
                pkg = generate(self.spec, self.profile, ROOT)
                report = build(pkg["coverage-manifest.json"], pkg["security.collection.json"])
                self.assertEqual(1, report["generated_requests"])
                self.assertEqual({"GET /tenant-orders": "unsupported", "GET /invoices": "generated"},
                                 {b["operation"]: b["status"] for b in report["bindings"]})

    def test_multiple_lists_use_separate_expectations(self):
        self.add_invoice_list()
        pkg = generate(self.spec, self.profile, ROOT)
        keys = {v["key"] for v in pkg["security.environment.json"]["values"]}
        self.assertEqual(2, sum(k.endswith("_ids") for k in keys))
        self.assertEqual(2, sum(k.endswith("_tenant") for k in keys))

    def test_rule_results(self):
        pkg = generate(self.spec, self.profile, ROOT)
        m, c = pkg["coverage-manifest.json"], pkg["security.collection.json"]
        self.assertEqual(1, m["generated_requests"])
        self.assertTrue(all(v["value"] == "" for v in pkg["security.environment.json"]["values"]))
        self.assertEqual("{{base_url}}/tenant-orders", c["item"][0]["item"][0]["request"]["url"])
        for failed in (0, 1):
            run = summary(m, failed, dict(total=3, passed=3-failed, failed=failed, errors=0, skipped=0))
            run["generation_sha256"] = artifact_digest(m, c)
            self.assertEqual(0, build(m, c, run)["rule_evidence"]["fully_observed"])
            run["assertion_outcomes"] = ["passed", "passed", "failed" if failed else "passed"]
            data = build(m, c, run)["rule_evidence"]
            self.assertEqual(1, data["fully_observed"])
            self.assertEqual("failed" if failed else "passed", data["rules"][0]["result"])
        run["assertion_outcomes"] = ["failed", "passed", "passed"]
        report = build(m, c, run)
        self.assertEqual("failed", report["execution"]["status"])
        self.assertEqual("unknown", report["rule_evidence"]["rules"][0]["result"])
        self.assertEqual(0, report["rule_evidence"]["fully_observed"])
        m["rule_plans"][0]["checks"].clear()
        with self.assertRaises(ValueError):
            build(m, c)

    def test_runtime_inputs_and_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "package"
            profile = Path(tmp) / "profile.yaml"
            profile.write_text(json.dumps(self.profile))
            pkg = generate(self.spec, self.profile, ROOT)
            env = pkg["security.environment.json"]
            values = {v["key"]: v for v in env["values"]}
            values["base_url"]["value"] = self.profile["target"]["base_url"]
            values["actor_tenant_user_token"]["value"] = "synthetic"
            values["list_orders_tenant"]["value"] = "tenant_a"
            values["list_orders_ids"]["value"] = '["a", "b"]'
            write_package(pkg, package)
            inspect_package(package)
            request = build_request(package, profile, self.spec_path)
            self.assertIn("tenant list", request["authorized_fixture_scope"])
            review = request["review_summary"]
            self.assertEqual(1, len(review["requests"]))
            self.assertEqual(3, review["declared_assertion_count"])
            for invalid in ("broken", "[]", '["a","a"]', "[1]", '[" "]'):
                values["list_orders_ids"]["value"] = invalid
                (package / "security.environment.json").write_text(json.dumps(env))
                with self.assertRaises(ExecutionError):
                    inspect_package(package)
            item = pkg["security.collection.json"]["item"][0]["item"][0]
            item["request"]["url"] += "/other"
            (package / "security.collection.json").write_text(json.dumps(pkg["security.collection.json"]))
            with self.assertRaisesRegex(ApprovalError, "differs from the reviewed profile"):
                build_request(package, profile, self.spec_path)
