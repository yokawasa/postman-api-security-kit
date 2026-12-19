"""Offline structural inference tests; no API calls are performed."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from plan_applicability import PlanningError, candidate_match, infer, operations, parse_yaml, main

class OpenApiApplicabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = parse_yaml(ROOT / "examples/openapi/orders.yaml")
        cls.index = parse_yaml(ROOT / "catalog/catalog.yaml")

    def test_complete_catalog_and_stable_results(self):
        first = infer(self.spec, self.index, ROOT)
        second = infer(self.spec, self.index, ROOT)
        self.assertEqual(first, second)
        self.assertEqual(len(self.index["tests"]), first["total_tests"])
        self.assertEqual(first["total_tests"], sum(first["counts"].values()))
        self.assertEqual(5, first["total_operations"])
        self.assertTrue(all("unmet_requirements" in x for x in first["results"]))

    def test_cross_user_read_is_context_blocked(self):
        results = {x["test_id"]:x for x in infer(self.spec, self.index, ROOT)["results"]}
        entry = results["AUTHZ-OBJ-001"]
        self.assertEqual("context_required",entry["status"])
        self.assertIn("security_profile",entry["unmet_requirements"])
        self.assertIn("target_authorization",entry["unmet_requirements"])
        self.assertEqual([("GET","/orders/{orderId}")],
                         [(x["method"],x["path"]) for x in entry["candidate_operations"]])

    def test_business_state_not_inferred(self):
        results={x["test_id"]:x for x in infer(self.spec,self.index,ROOT)["results"]}
        entry=results["BIZ-FLOW-001"]
        self.assertEqual("flow_required",entry["status"])
        self.assertEqual([],entry["candidate_operations"])
        self.assertIn("business_flow",entry["unmet_requirements"])

    def test_authentication_requires_explicit_protected_operation(self):
        results={x["test_id"]:x for x in infer(self.spec,self.index,ROOT)["results"]}
        self.assertEqual("candidate",results["AUTHN-IDENTITY-001"]["status"])
        self.assertEqual(["/orders/{orderId}"],
                         [x["path"] for x in results["AUTHN-IDENTITY-001"]["candidate_operations"]])
        self.assertTrue(all(x["path"]!="/health" for x in results["AUTHN-IDENTITY-001"]["candidate_operations"]))

    def test_security_override_disables_inherited_scheme(self):
        doc=copy.deepcopy(self.spec)
        doc["paths"]["/orders/{orderId}"]["get"]["security"]=[]
        records=operations(doc)
        item=next(x for x in records if x["method"]=="GET" and x["path"]=="/orders/{orderId}")
        self.assertFalse(item["security_declared"])

    def test_31_valid_and_2x_rejected(self):
        doc=copy.deepcopy(self.spec)
        doc["openapi"]="3.1.1"
        self.assertEqual(5,len(operations(doc)))
        doc["openapi"]="2.0"
        with self.assertRaises(PlanningError):
            operations(doc)

    def test_missing_ref_rejected(self):
        doc=copy.deepcopy(self.spec)
        doc["paths"]["/orders/{orderId}"]["patch"]["requestBody"]["content"]["application/json"]["schema"]["$ref"]="#/components/schemas/Missing"
        with self.assertRaises(PlanningError):
            operations(doc)

    def test_external_ref_rejected_without_network(self):
        doc=copy.deepcopy(self.spec)
        doc["paths"]["/orders/{orderId}"]["patch"]["requestBody"]["content"]["application/json"]["schema"]["$ref"]="https://example.invalid/schema.json"
        with self.assertRaises(PlanningError):
            operations(doc)

    def test_reference_parameters(self):
        doc=copy.deepcopy(self.spec)
        param=doc["paths"]["/orders/{orderId}"]["parameters"][0]
        doc.setdefault("components",{}).setdefault("parameters",{})["OrderId"]=param
        doc["paths"]["/orders/{orderId}"]["parameters"]=[{"$ref":"#/components/parameters/OrderId"}]
        self.assertIn("path",next(x for x in operations(doc) if x["method"]=="GET" and "orderId" in x["path"])["identifier_evidence"])

    def test_unsupported_spec_fails_cli_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"spec.yaml"
            path.write_text("swagger: '2.0'\npaths: {}\n",encoding="utf-8")
            self.assertEqual(1,main(["--spec",str(path),"--root",str(ROOT)]))

    def test_id_in_body_is_structural_only(self):
        ops=operations(self.spec)
        patch=next(x for x in ops if x["method"]=="PATCH")
        self.assertEqual(["ownerId"],patch["identifier_evidence"]["body"])
        self.assertNotIn("owner",patch)

    def test_empty_paths_not_false_non_applicable(self):
        doc=copy.deepcopy(self.spec)
        doc["paths"]={}
        result=infer(doc,self.index,ROOT)
        self.assertEqual("no_structural_match",next(x for x in result["results"] if x["test_id"]=="AUTHZ-OBJ-001")["status"])

if __name__ == "__main__":
    unittest.main()
