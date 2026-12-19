"""Security Profile schema, scaffolding, policy binding and safety tests."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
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

if __name__=="__main__":
    unittest.main()
