"""Smoke and negative-path tests for Phase 1 registry validation."""
from pathlib import Path
import sys
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_knowledge import validate


class KnowledgeValidationTests(unittest.TestCase):
    def test_repository_knowledge_is_valid(self):
        self.assertEqual([], validate(ROOT))

    def test_missing_registry_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            errors = validate(Path(tmp))
        self.assertTrue(errors)

    def test_missing_mapping_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            temporary = Path(tmp)
            for directory in ("catalog", "frameworks", "mappings"):
                shutil.copytree(ROOT / directory, temporary / directory)
            mappings = sorted((temporary / "mappings").glob("*.yaml"))
            mappings[0].unlink()
            errors = validate(temporary)
        self.assertTrue(any("missing mapping file" in error for error in errors))

    def test_unreadable_controls_report_errors_without_traceback(self):
        for contents in (None, "controls: [", "", "- not-a-document"):
            with self.subTest(contents=contents), tempfile.TemporaryDirectory() as tmp:
                temporary = Path(tmp)
                for directory in ("catalog", "frameworks", "mappings"):
                    shutil.copytree(ROOT / directory, temporary / directory)
                controls = temporary / "frameworks/owasp/asvs-5.0.0.yaml"
                if contents is None:
                    controls.unlink()
                else:
                    controls.write_text(contents, encoding="utf-8")
                errors = validate(temporary)
                self.assertTrue(any("missing controls document" in error for error in errors))
                self.assertFalse(any("unknown control" in error for error in errors))
                result = subprocess.run(
                    [sys.executable, str(ROOT / "scripts/validate_knowledge.py"),
                     "--root", str(temporary)],
                    capture_output=True, text=True,
                )
                self.assertEqual(1, result.returncode)
                self.assertIn("ERROR:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
