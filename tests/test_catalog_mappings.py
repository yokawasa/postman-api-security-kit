"""Checks that catalog indexing and test-to-control mappings stay consistent."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import yaml

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from validate_test_mappings import validate

class MappingTests(unittest.TestCase):
    def test_all_published_tests_have_index_and_references(self):
        self.assertEqual([],validate(ROOT))

    def test_unknown_test_reference_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for d in ("catalog","frameworks","mappings"):
                shutil.copytree(ROOT/d,root/d)
            path=root/"mappings/tests/owasp-api-2023.yaml"
            doc=yaml.safe_load(path.read_text())
            doc["mappings"][0]["test_ids"].append("AUTHZ-OBJ-999")
            path.write_text(yaml.safe_dump(doc),encoding="utf-8")
            self.assertTrue(any("unknown test ID" in x for x in validate(root)))

    def test_missing_index_entry_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for d in ("catalog","frameworks","mappings"):
                shutil.copytree(ROOT/d,root/d)
            path=root/"catalog/catalog.yaml"
            doc=yaml.safe_load(path.read_text())
            doc["tests"].pop()
            path.write_text(yaml.safe_dump(doc),encoding="utf-8")
            self.assertTrue(any("missing/unindexed" in x for x in validate(root)))

    def test_missing_control_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for d in ("catalog","frameworks","mappings"):
                shutil.copytree(ROOT/d,root/d)
            path=root/"mappings/tests/owasp-api-2023.yaml"
            doc=yaml.safe_load(path.read_text())
            doc["mappings"][0]["control_id"]="API99:2023"
            path.write_text(yaml.safe_dump(doc),encoding="utf-8")
            self.assertTrue(any("unknown control" in x for x in validate(root)))

if __name__=="__main__":
    unittest.main()
