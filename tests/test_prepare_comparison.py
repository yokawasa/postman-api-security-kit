"""Check the comparison inputs without contacting a model."""
import csv
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.prepare_comparison import prepare, ROOT


class ComparisonTests(unittest.TestCase):
    def test_arguments_do_not_generate_inputs(self):
        script = str(ROOT / "scripts/prepare_comparison.py")
        for argument, code in (("--help", 0), ("--unknown", 2)):
            with self.subTest(argument=argument), tempfile.TemporaryDirectory() as tmp:
                result = subprocess.run([sys.executable, script, argument], capture_output=True,
                                        env={**os.environ, "TMPDIR": tmp})
                self.assertEqual(code, result.returncode)
                self.assertEqual([], list(Path(tmp).iterdir()))

    def test_inputs_and_empty_log(self):
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prepare(root, revision)
            with (root / "review.csv").open(encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(36, len(rows))
            self.assertEqual(36, len({(r["case"], r["group"], r["stage"]) for r in rows}))
            expected_hash = hashlib.sha256((ROOT / "scripts/prepare_comparison.py").read_bytes()).hexdigest()
            for row in rows:
                self.assertEqual(expected_hash, row["script_sha256"])
                self.assertEqual("", row["settings"])
                self.assertEqual(revision, row["revision"])
                self.assertFalse(any(v for k, v in row.items()
                                     if k not in {"revision", "case", "stage", "group", "attempt", "script_sha256"}))
                path = Path(row["case"]) / (row["stage"] + ".txt")
                plain = (root / "without-kit" / path).read_text(encoding="utf-8")
                guided = (root / "with-kit" / path).read_text(encoding="utf-8")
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
