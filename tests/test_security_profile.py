"""Security Profile schema, scaffolding, policy binding and safety tests."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import security_profile
from plan_applicability import parse_yaml
from security_profile import scaffold, validate_profile, refine, main, ProfileError, schema_validator

class SecurityProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = parse_yaml(ROOT / "examples/openapi/orders.yaml")
        cls.example = parse_yaml(ROOT / "examples/security-profile.example.yaml")

    def test_schema_and_example(self):
        self.assertEqual([], validate_profile(self.example, self.spec, ROOT))
        self.assertEqual([], list(schema_validator(ROOT).iter_errors(self.example)))

    def test_scaffold_is_deterministic_and_unapproved(self):
        a = scaffold(self.spec, ROOT)
        self.assertEqual(a, scaffold(self.spec, ROOT))
        self.assertFalse(a["target"]["authorization_confirmed"])
        self.assertFalse(a["target"]["isolated_environment"])
        self.assertTrue(a["bindings"])
        self.assertTrue(all(b["review_state"] == "proposed" for b in a["bindings"]))
        self.assertTrue(all(x["fixture_status"] == "missing" for x in a["actors"].values()))
        self.assertEqual([], validate_profile(a, self.spec, ROOT))

    def test_example_is_blocked_by_default(self):
        result=refine(self.spec, self.example, ROOT)
        rows={x["test_id"]:x for x in result["results"]}
        assessment=rows["AUTHZ-OBJ-001"]["profile_assessments"][0]
        self.assertEqual("blocked",assessment["status"])
        self.assertIn("target_authorization",assessment["unmet_requirements"])
        self.assertIn("isolated_environment",assessment["unmet_requirements"])
        self.assertEqual(54,result["total_tests"])

    def test_ready_requires_verified_fixtures_and_target_approval(self):
        p=deepcopy(self.example)
        p["target"]["authorization_confirmed"]=True
        p["target"]["isolated_environment"]=True
        p["actors"]["owner"]["fixture_status"]="verified"
        p["actors"]["non_owner"]["fixture_status"]="verified"
        p["resources"]["owner_resource"]["fixture_status"]="verified"
        result=refine(self.spec,p,ROOT)
        assessment=next(x for x in result["results"] if x["test_id"]=="AUTHZ-OBJ-001")["profile_assessments"][0]
        self.assertEqual("ready",assessment["status"])
        self.assertEqual([],assessment["unmet_requirements"])
        self.assertEqual(1,result["profile_assessment_counts"]["ready"])

    def test_no_implicit_permission_from_path_name(self):
        p=deepcopy(self.example)
        p["authorization"]=[]
        self.assertTrue(any("authorization rule missing" in x for x in validate_profile(p,self.spec,ROOT)))

    def test_confirmed_object_binding_requires_other_owner(self):
        p = deepcopy(self.example)
        p["resources"]["owner_resource"]["owner_actor"] = "non_owner"
        errors = validate_profile(p, self.spec, ROOT)
        self.assertTrue(any("cannot be the protected resource owner" in x for x in errors))
        p["resources"]["owner_resource"]["owner_actor"] = None
        errors = validate_profile(p, self.spec, ROOT)
        self.assertTrue(any("resource owner must be declared" in x for x in errors))

    def test_denial_binding_rejects_success_status(self):
        p = deepcopy(self.example)
        p["bindings"][0]["allowed_statuses"] = [200]
        errors = validate_profile(p, self.spec, ROOT)
        self.assertTrue(any("denial must use documented 4xx" in x for x in errors))

    def test_owner_tenant_consistency(self):
        p = deepcopy(self.example)
        p["resources"]["owner_resource"]["tenant"] = "tenant_b"
        errors = validate_profile(p, self.spec, ROOT)
        self.assertTrue(any("tenant conflicts" in x for x in errors))

    def test_unknown_operation_and_actor_rejected(self):
        p=deepcopy(self.example)
        p["bindings"][0]["operation"]["path"]="/not-a-path"
        self.assertTrue(any("does not exist" in x for x in validate_profile(p,self.spec,ROOT)))
        p=deepcopy(self.example)
        p["bindings"][0]["actor"]="intruder"
        self.assertTrue(any("attack actor" in x for x in validate_profile(p,self.spec,ROOT)))

    def test_unapproved_not_applicable_requires_reason(self):
        p=deepcopy(self.example)
        p["bindings"][0]["review_state"]="not_applicable"
        p["bindings"][0].pop("reason")
        self.assertTrue(validate_profile(p,self.spec,ROOT))

    def test_skeleton_cli_and_profile_cli(self):
        with tempfile.TemporaryDirectory() as folder:
            dest=Path(folder)/"profile.yaml"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(0,main(["init","--spec",str(ROOT/"examples/openapi/orders.yaml"),
                                         "--output",str(dest)]))
            self.assertTrue(dest.is_file())
            self.assertEqual([],validate_profile(parse_yaml(dest),self.spec,ROOT))
            output=Path(folder)/"report.json"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(0,main(["refine","--spec",str(ROOT/"examples/openapi/orders.yaml"),
                                         "--profile",str(dest),"--output",str(output)]))
            self.assertTrue(output.is_file())

    def test_invalid_input_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as folder:
            dest=Path(folder)/"report.json"
            p=Path(folder)/"invalid.yaml"
            p.write_text("bindings: []\n",encoding="utf-8")
            with redirect_stderr(io.StringIO()):
                self.assertEqual(1,main(["refine","--spec",str(ROOT/"examples/openapi/orders.yaml"),
                                         "--profile",str(p),"--output",str(dest)]))
            self.assertFalse(dest.exists())

    def test_no_network_targets_are_contacted(self):
        # Both init and refine only inspect documents. No request client is used.
        profile=scaffold(self.spec,ROOT)
        self.assertEqual("https://example.invalid",profile["target"]["base_url"])
        self.assertEqual(0,refine(self.spec,profile,ROOT)["profile_assessment_counts"]["ready"])

    def test_init_preserves_existing_output_unless_forced(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "profile.yaml"
            original = "Human-reviewed intent must survive.\n"
            dest.write_text(original, encoding="utf-8")
            args = ["init", "--spec", str(ROOT / "examples/openapi/orders.yaml"), "--output", str(dest)]
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                self.assertEqual(1, main(args))
            self.assertEqual(original, dest.read_text())
            self.assertIn("--force", stderr.getvalue())
            self.assertEqual(0, main(args + ["--force"]))
            self.assertEqual([], validate_profile(parse_yaml(dest), self.spec, ROOT))

    def test_base_url_validation_and_scaffold_fallback(self):
        invalid = ["https://user:pw@api.example.com", "/v1", 42, None,
                   "ftp://example.com", "https://", "https://{host}/v1",
                   "https://example.com?token=secret", "https://example.com/#secret",
                   "https://example.com:bad", "https://example.com/\npath"]
        for value in invalid:
            with self.subTest(value=value):
                spec = deepcopy(self.spec)
                spec["servers"] = [{"url": value}]
                profile = scaffold(spec, ROOT)
                self.assertEqual("https://example.invalid", profile["target"]["base_url"])
                self.assertEqual([], validate_profile(profile, spec, ROOT))
                profile["target"]["base_url"] = value
                self.assertTrue(validate_profile(profile, spec, ROOT))
        for value in ("https://api.example.com/v1", "http://localhost:8080", "https://[::1]:8443/v1"):
            profile = deepcopy(self.example)
            profile["target"]["base_url"] = value
            self.assertEqual([], validate_profile(profile, self.spec, ROOT))

    def test_structural_override_requires_reason_and_preserves_gates(self):
        spec = deepcopy(self.spec)
        item = spec["paths"].pop("/orders/{orderId}")
        item["parameters"][0]["name"] = "uid"
        spec["paths"]["/orders/{uid}"] = item
        profile = deepcopy(self.example)
        profile["bindings"][0]["operation"]["path"] = "/orders/{uid}"
        profile["authorization"][0]["operation"] = "GET /orders/{uid}"
        self.assertTrue(any("structural candidate" in e for e in validate_profile(profile, spec, ROOT)))
        binding = profile["bindings"][0]
        binding["structural_override"] = True
        self.assertTrue(validate_profile(profile, spec, ROOT))
        binding["structural_override_reason"] = " " * 25
        self.assertTrue(validate_profile(profile, spec, ROOT))
        binding["structural_override_reason"] = "Reviewed uid as the resource identifier using the target contract."
        self.assertEqual([], validate_profile(profile, spec, ROOT))
        result = refine(spec, profile, ROOT)
        row = next(r for r in result["results"] if r["test_id"] == "AUTHZ-OBJ-001")
        self.assertEqual("no_structural_match", row["status"])
        assessment = row["profile_assessments"][0]
        self.assertEqual("blocked", assessment["status"])
        self.assertTrue(assessment["structural_override"])
        self.assertEqual(binding["structural_override_reason"], assessment["structural_override_reason"])
        profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for fixture in profile[group].values():
                fixture["fixture_status"] = "verified"
        self.assertEqual(1, refine(spec, profile, ROOT)["profile_assessment_counts"]["ready"])
        binding["operation"]["path"] = "/missing"
        self.assertTrue(any("does not exist" in e for e in validate_profile(profile, spec, ROOT)))

    def test_token_binding_can_override_oauth_heuristic(self):
        profile = scaffold(self.spec, ROOT)
        profile["bindings"] = [b for b in profile["bindings"] if b["test_id"] == "AUTHN-TOKEN-001"]
        self.assertEqual(1, len(profile["bindings"]))
        for scheme in ({"type": "oauth2", "flows": {}},
                       {"type": "openIdConnect", "openIdConnectUrl": "https://example.invalid/discovery"}):
            spec = deepcopy(self.spec)
            spec["components"]["securitySchemes"]["bearerAuth"] = scheme
            binding = profile["bindings"][0]
            binding["structural_override"] = False
            self.assertTrue(validate_profile(profile, spec, ROOT))
            binding.update(structural_override=True,
                           structural_override_reason="Target documentation and operator review confirm token-based authentication.")
            self.assertEqual([], validate_profile(profile, spec, ROOT))
            self.assertEqual(0, refine(spec, profile, ROOT)["profile_assessment_counts"]["ready"])

    def test_authorization_operations_checked_without_bindings(self):
        profile = deepcopy(self.example)
        profile["bindings"] = []
        for operation in ("GET /typo", "get /orders/{orderId}", "POST /orders/{orderId}"):
            profile["authorization"][0]["operation"] = operation
            self.assertTrue(any("authorization: operation" in e for e in validate_profile(profile, self.spec, ROOT)))

    def test_fixture_status_and_alias_uniqueness(self):
        profile = deepcopy(self.example)
        del profile["actors"]["owner"]["fixture_status"]
        self.assertTrue(list(schema_validator(ROOT).iter_errors(profile)))
        for group, name in (("actors", "non_owner"), ("resources", "owner_resource")):
            profile = deepcopy(self.example)
            profile[group][name]["fixture"] = profile["actors"]["owner"]["fixture"]
            self.assertTrue(any("duplicate fixture alias" in e for e in validate_profile(profile, self.spec, ROOT)))

    def test_refine_cli_validates_once(self):
        with patch.object(security_profile, "_validate_profile", wraps=security_profile._validate_profile) as check:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(0, main(["refine", "--spec", str(ROOT / "examples/openapi/orders.yaml"),
                                          "--profile", str(ROOT / "examples/security-profile.example.yaml")]))
            self.assertEqual(1, check.call_count)

if __name__=="__main__":
    unittest.main()
