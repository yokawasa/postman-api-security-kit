"""Check the comparison inputs without contacting a model."""
import csv
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts.prepare_comparison import prepare, ROOT


class ComparisonTests(unittest.TestCase):
    def test_inputs_and_empty_log(self):
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prepare(root, revision)
            with (root / "review.csv").open(encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(36, len(rows))
            self.assertEqual(36, len({(r["case"], r["group"], r["stage"]) for r in rows}))
            for row in rows:
                self.assertEqual(revision, row["revision"])
                self.assertFalse(any(v for k, v in row.items()
                                     if k not in {"revision", "case", "stage", "group", "attempt"}))
                path = Path(row["case"]) / (row["stage"] + ".txt")
                plain = (root / "without-kit" / path).read_text()
                guided = (root / "with-kit" / path).read_text()
                for text in ("expected_outcome", "manual_review_required", "review.csv"):
                    self.assertNotIn(text, guided)
                if row["stage"] == "initial":
                    self.assertIn("openapi: 3.", plain)
                    self.assertNotIn("api-security-testing", plain)
                    self.assertIn("api-security-testing", guided)
                    self.assertTrue(guided.endswith(plain))
                else:
                    self.assertEqual(plain, guided)
                if row["stage"] == "handoff":
                    self.assertNotIn("403", plain)
                    self.assertNotIn("404", plain)
