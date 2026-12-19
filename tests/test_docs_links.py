"""Verify documentation navigation and detect broken local links."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_docs_links import validate


class DocumentationLinksTests(unittest.TestCase):
    def test_repository_links(self):
        self.assertEqual([], validate(ROOT))

    def test_missing_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "README.md").write_text("[Broken](docs/missing.md)\n", encoding="utf-8")
            self.assertTrue(any("missing target" in msg for msg in validate(root)))


if __name__ == "__main__":
    unittest.main()
