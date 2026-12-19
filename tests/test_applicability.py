"""Offline structural inference tests; no API calls are performed."""
import copy
from contextlib import redirect_stderr, redirect_stdout
import io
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

    def test_auth_filters_apply_to_every_identifier_location(self):
        for family in ("AUTHN-IDENTITY", "AUTHN-TOKEN"):
            for location in ("none", "multiple", "path", "query", "header", "body"):
                for protected in (False, True):
                    for bearer in (False, True):
                        with self.subTest(family=family, location=location, protected=protected, bearer=bearer):
                            test = {"family": family, "target": {"methods": ["GET"], "identifier_location": location}}
                            op = {"method": "GET", "security_declared": protected, "bearer_declared": bearer,
                                  "identifier_evidence": {p: ["objectId"] for p in ("path", "query", "header", "body")}}
                            self.assertEqual(protected and (family != "AUTHN-TOKEN" or bearer), candidate_match(test, op))
        test = {"family": "AUTHZ-FUNC", "target": {"methods": ["GET"], "identifier_location": "none"}}
        op = {"method": "GET", "security_declared": False, "bearer_declared": False, "identifier_evidence": {}}
        self.assertTrue(candidate_match(test, op))
        test["target"]["identifier_location"] = "multiple"
        self.assertFalse(candidate_match(test, op))

    def test_identifier_names_do_not_match_arbitrary_suffixes_or_credentials(self):
        positive = ["id", "ID", "uuid", "UUID", "orderId", "orderID", "orderUuid", "orderUUID", "order_id", "order-ID"]
        negative = ["paid", "valid", "android", "api_key", "apiKey", "key", "page", "width"]
        names = positive + negative
        doc = {"openapi": "3.0.3", "paths": {"/objects": {"post": {
            "parameters": [{"name": name, "in": "query"} for name in names],
            "requestBody": {"content": {"application/json": {"schema": {
                "type": "object", "properties": {name: {"type": "string"} for name in names}
            }}}}
        }}}}
        evidence = operations(doc)[0]["identifier_evidence"]
        self.assertEqual(set(positive), set(evidence["query"]))
        self.assertEqual(sorted(positive), evidence["body"])

    def test_oauth_and_oidc_remain_documented_token_limitations(self):
        for scheme in ({"type": "oauth2", "flows": {}},
                       {"type": "openIdConnect", "openIdConnectUrl": "https://example.invalid/discovery"}):
            doc = {"openapi": "3.0.3", "components": {"securitySchemes": {"auth": scheme}},
                   "security": [{"auth": []}], "paths": {"/objects": {"get": {}}}}
            op = operations(doc)[0]
            self.assertTrue(op["security_declared"])
            self.assertFalse(op["bearer_declared"])
            test = {"family": "AUTHN-TOKEN", "target": {"methods": ["GET"], "identifier_location": "none"}}
            self.assertFalse(candidate_match(test, op))

    def test_malformed_shapes_fail_cleanly_without_output(self):
        cases = [
            {"components": []},
            {"components": {"securitySchemes": []}},
            {"paths": {"/bad": {"$ref": "#/components/parameters"}}, "components": {"parameters": []}},
            {"paths": {"/bad": {"get": {"parameters": {}}}}},
            {"paths": {"/bad": {"get": {"parameters": [{"name": [], "in": "query"}]}}}},
            {"paths": {"/bad": {"get": {"security": [None]}}}},
            {"paths": {"/bad": {"get": {"requestBody": None}}}},
            {"paths": {"/bad": {"post": {"requestBody": {"content": []}}}}},
        ]
        for media in (None, [], "invalid", {"schema": []}, {"schema": {"properties": []}},
                      {"schema": {"allOf": {}}}, {"schema": {"$ref": []}}):
            cases.append({"paths": {"/bad": {"post": {"requestBody": {"content": {"application/json": media}}}}}})
        for override in cases:
            with self.subTest(override=override), tempfile.TemporaryDirectory() as temp:
                doc = {"openapi": "3.0.3", "paths": {}}
                doc.update(override)
                with self.assertRaises(PlanningError):
                    operations(doc)
                spec, output = Path(temp) / "spec.yaml", Path(temp) / "plan.json"
                spec.write_text(yaml.safe_dump(doc), encoding="utf-8")
                stderr, stdout = io.StringIO(), io.StringIO()
                with redirect_stderr(stderr), redirect_stdout(stdout):
                    result = main(["--spec", str(spec), "--output", str(output)])
                self.assertEqual(1, result)
                self.assertIn("ERROR:", stderr.getvalue())
                self.assertNotIn("Traceback", stderr.getvalue())
                self.assertEqual("", stdout.getvalue())
                self.assertFalse(output.exists())

    def test_all_security_alternatives_are_validated(self):
        doc = copy.deepcopy(self.spec)
        doc["paths"]["/orders/{orderId}"]["get"]["security"] = [{"bearerAuth": []}, None]
        with self.assertRaises(PlanningError):
            operations(doc)

    def test_boolean_schemas_are_supported_in_31(self):
        for schema in (True, False):
            doc = {"openapi": "3.1.0", "paths": {"/objects": {"post": {
                "requestBody": {"content": {"application/json": {"schema": schema}}}
            }}}}
            self.assertEqual([], operations(doc)[0]["request_fields"])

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
