"""Checks that catalog indexing and test-to-control mappings stay consistent."""
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile
import unittest
import yaml

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from validate_test_mappings import validate

class MappingTests(unittest.TestCase):
    def make_root(self, temp):
        root = Path(temp)
        for directory in ("catalog", "frameworks", "mappings"):
            shutil.copytree(ROOT / directory, root / directory)
        return root

    def change_yaml(self, root, filename, mutate):
        path = root / filename
        doc = yaml.safe_load(path.read_text())
        mutate(doc)
        path.write_text(yaml.safe_dump(doc), encoding="utf-8")

    def test_family_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.make_root(temp)
            self.change_yaml(root, "mappings/tests/mitre-cwe-5-1.yaml",
                             lambda doc: doc["mappings"][2]["test_ids"].append("AUTHZ-TENANT-001"))
            self.assertTrue(any("AUTHZ-TENANT-001" in e and "Phase 1" in e for e in validate(root)))

    def test_missing_family_mapping_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.make_root(temp)
            (root / "mappings/mitre-cwe-5-1.yaml").unlink()
            self.assertTrue(any("Phase 1" in e for e in validate(root)))

    def test_family_mapping_version_must_match(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self.make_root(temp)
            self.change_yaml(root, "mappings/mitre-cwe-5-1.yaml",
                             lambda doc: doc.update(version="other"))
            errors = validate(root)
            self.assertTrue(any("unknown framework/version" in e for e in errors))
            self.assertTrue(any("Phase 1" in e for e in errors))

    def test_malformed_documents_report_errors_without_traceback(self):
        registry = "frameworks/registry.yaml"
        controls = "frameworks/mitre/cwe-5.1.yaml"
        mappings = "mappings/tests/mitre-cwe-5-1.yaml"
        families = "mappings/mitre-cwe-5-1.yaml"
        cases = [
            (registry, lambda d: d["frameworks"][0].pop("controls_file")),
            (registry, lambda d: d.update(frameworks=None)),
            (registry, lambda d: d["frameworks"].append(None)),
            (registry, lambda d: d["frameworks"][0].update(version=[])),
            (controls, lambda d: d.update(controls=None)),
            (controls, lambda d: d["controls"].append("invalid")),
            (controls, lambda d: d["controls"][0].update(id={})),
            (mappings, lambda d: d.update(mappings=None)),
            (mappings, lambda d: d["mappings"].append(None)),
            (mappings, lambda d: d.update(framework=[])),
            (mappings, lambda d: d["mappings"][0].update(control_id=[])),
            (mappings, lambda d: d["mappings"][0].update(test_ids=[{}])),
            (mappings, lambda d: d["mappings"][0].update(rationale={"invalid": "not text"})),
            (families, lambda d: d.update(mappings="invalid")),
            (families, lambda d: d["mappings"].append(42)),
            (families, lambda d: d["mappings"][0].update(family_ids=[{}])),
            ("catalog/catalog.yaml", lambda d: d.update(tests=None)),
        ]
        for number, (filename, mutate) in enumerate(cases):
            with self.subTest(case=number, filename=filename), tempfile.TemporaryDirectory() as temp:
                root = self.make_root(temp)
                self.change_yaml(root, filename, mutate)
                self.assertTrue(validate(root))
                result = subprocess.run(
                    [sys.executable, str(ROOT / "scripts/validate_test_mappings.py"), "--root", str(root)],
                    capture_output=True, text=True,
                )
                self.assertEqual(1, result.returncode)
                self.assertIn("ERROR:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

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
