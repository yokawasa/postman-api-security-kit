"""Positive and negative tests for Phase 2 catalog contracts."""
import copy
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_catalog import validate


class CatalogSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads((ROOT / "schema/catalog.schema.json").read_text())
        cls.item = yaml.safe_load((ROOT / "examples/catalog/AUTHZ-OBJ-001.yaml").read_text())
        cls.checker = Draft202012Validator(cls.schema)

    def test_valid_example(self):
        self.assertEqual([], validate(ROOT))

    def test_required_field(self):
        item = copy.deepcopy(self.item)
        del item["expected"]
        self.assertTrue(list(self.checker.iter_errors(item)))

    def test_unknown_field(self):
        item = copy.deepcopy(self.item)
        item["secret_token"] = "never-store-me"
        self.assertTrue(list(self.checker.iter_errors(item)))

    def test_deny_cannot_expect_200(self):
        item = copy.deepcopy(self.item)
        item["expected"]["allowed_statuses"] = [200]
        self.assertTrue(list(self.checker.iter_errors(item)))

    def test_target_specific_deny_statuses(self):
        for status in (400, 401, 403, 404, 405, 422, 429, 499):
            with self.subTest(status=status):
                item = copy.deepcopy(self.item)
                item["expected"]["allowed_statuses"] = [status]
                self.assertEqual([], list(self.checker.iter_errors(item)))
        for status in (100, 200, 302, 399, 500, 599):
            with self.subTest(status=status):
                item = copy.deepcopy(self.item)
                item["expected"]["allowed_statuses"] = [403, status]
                self.assertTrue(list(self.checker.iter_errors(item)))

    def test_deny_requires_nonempty_forbidden_effects_in_schema(self):
        for effects in (None, []):
            with self.subTest(effects=effects):
                item = copy.deepcopy(self.item)
                if effects is None:
                    del item["expected"]["forbidden_effects"]
                else:
                    item["expected"]["forbidden_effects"] = effects
                self.assertTrue(list(self.checker.iter_errors(item)))

    def test_allow_and_invariant_are_not_restricted_to_deny_contract(self):
        for decision in ("allow", "invariant"):
            with self.subTest(decision=decision):
                item = copy.deepcopy(self.item)
                item["expected"].update(decision=decision, allowed_statuses=[200])
                del item["expected"]["forbidden_effects"]
                self.assertEqual([], list(self.checker.iter_errors(item)))

    def test_state_changing_steps_require_mutation_and_cleanup(self):
        for action in ("mutate", "cleanup"):
            with self.subTest(action=action):
                item = copy.deepcopy(self.item)
                item["attack"]["steps"][0]["action"] = action
                self.assertTrue(list(self.checker.iter_errors(item)))
                item["safety"]["mutates_state"] = True
                self.assertTrue(list(self.checker.iter_errors(item)))
                item["safety"]["cleanup"] = "Restore the isolated test fixture."
                self.assertEqual([], list(self.checker.iter_errors(item)))

    def test_destructive_safety_contract(self):
        item = copy.deepcopy(self.item)
        item["safety"]["destructive"] = True
        self.assertTrue(list(self.checker.iter_errors(item)))
        item["safety"]["mutates_state"] = True
        self.assertTrue(list(self.checker.iter_errors(item)))
        item["safety"]["cleanup"] = "Recreate the disposable fixture."
        self.assertEqual([], list(self.checker.iter_errors(item)))
        item["safety"]["production_safe"] = True
        self.assertTrue(list(self.checker.iter_errors(item)))

    def test_blank_cleanup_is_rejected(self):
        item = copy.deepcopy(self.item)
        item["safety"].update(mutates_state=True, cleanup=" \n\t")
        self.assertTrue(list(self.checker.iter_errors(item)))

    def test_high_risk_cannot_be_production_safe(self):
        item = copy.deepcopy(self.item)
        item["safety"].update(risk="high", production_safe=True)
        self.assertTrue(list(self.checker.iter_errors(item)))
        item["safety"]["production_safe"] = False
        self.assertEqual([], list(self.checker.iter_errors(item)))

    def test_profile_requirement_consistency(self):
        item = copy.deepcopy(self.item)
        item["generation"]["security_profile"] = "not_required"
        self.assertTrue(list(self.checker.iter_errors(item)))

    def _mutate(self, modifier):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(ROOT / "catalog", root / "catalog")
            shutil.copytree(ROOT / "schema", root / "schema")
            shutil.copytree(ROOT / "examples/catalog", root / "examples/catalog")
            p = root / "examples/catalog/AUTHZ-OBJ-001.yaml"
            item = copy.deepcopy(self.item)
            modifier(item)
            p.write_text(yaml.safe_dump(item), encoding="utf-8")
            return validate(root)

    def test_unknown_family(self):
        errors = self._mutate(lambda item: item.update(family="AUTHZ-OTHER"))
        self.assertTrue(any("unknown family" in x for x in errors))

    def test_wrong_actor(self):
        errors = self._mutate(lambda item: item["attack"].update(actor="intruder"))
        self.assertTrue(any("required actors" in x for x in errors))

    def test_cleanup_required_for_mutation(self):
        errors = self._mutate(lambda item: item["safety"].update(mutates_state=True))
        self.assertTrue(any("'cleanup' is a required property" in x for x in errors))

    def test_example_promotion_and_duplicate_production_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(ROOT / "catalog", root / "catalog")
            shutil.copytree(ROOT / "schema", root / "schema")
            shutil.copytree(ROOT / "examples/catalog", root / "examples/catalog")
            dst = root / "catalog/tests/authorization"
            dst.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / "examples/catalog/AUTHZ-OBJ-001.yaml", dst / "AUTHZ-OBJ-001.yaml")
            self.assertEqual([], validate(root))
            other = root / "catalog/tests/other"
            other.mkdir()
            shutil.copyfile(dst / "AUTHZ-OBJ-001.yaml", other / "AUTHZ-OBJ-001.yaml")
            self.assertTrue(any("duplicate ID" in x for x in validate(root)))

    def test_invalid_schema_reports_error(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "schema").mkdir()
            (root / "schema/catalog.schema.json").write_text('{"type": "invalid"}')
            errors = validate(root)
            self.assertTrue(any("schema or taxonomy error" in x for x in errors))

    def test_invalid_field_types_report_errors(self):
        errors = self._mutate(lambda item: item.update(family=[]))
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
