"""Smoke and negative-path tests for Phase 1 registry validation."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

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
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            temporary = Path(tmp)
            for directory in ("catalog", "frameworks", "mappings"):
                shutil.copytree(ROOT / directory, temporary / directory)
            mappings = sorted((temporary / "mappings").glob("*.yaml"))
            mappings[0].unlink()
            errors = validate(temporary)
        self.assertTrue(any("missing mapping file" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
