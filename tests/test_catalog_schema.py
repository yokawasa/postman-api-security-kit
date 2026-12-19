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
        self.assertTrue(any("requires cleanup" in x for x in errors))

    def test_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(ROOT / "catalog", root / "catalog")
            shutil.copytree(ROOT / "schema", root / "schema")
            shutil.copytree(ROOT / "examples/catalog", root / "examples/catalog")
            dst = root / "catalog/tests/authorization"
            dst.mkdir(parents=True)
            shutil.copyfile(root / "examples/catalog/AUTHZ-OBJ-001.yaml", dst / "AUTHZ-OBJ-001.yaml")
            self.assertTrue(any("duplicate ID" in x for x in validate(root)))


if __name__ == "__main__":
    unittest.main()
