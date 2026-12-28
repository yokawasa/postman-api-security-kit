"""Check the synthetic read examples and their comparison controls."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from examples.demo.read_patterns import EXAMPLES, OrderBook, check, main


class ReadPatternTests(unittest.TestCase):
    def test_each_omission_affects_only_its_own_example(self):
        controls = {"parent", "owner", "field", "role", "tenant", "approval"}
        self.assertEqual(controls, {item.control for item in EXAMPLES})
        self.assertEqual(len(controls), len(EXAMPLES))
        for item in EXAMPLES:
            for control in controls:
                with self.subTest(case=item.control, omitted=control):
                    result = check(item, OrderBook(), OrderBook(control))
                    self.assertEqual("OK" if control == item.control else "missing control went undetected",
                                     result)

    def test_broken_baselines_and_unrelated_changes_fail(self):
        item = EXAMPLES[0]
        broken = OrderBook()
        with patch.object(broken, "child", return_value=None):
            self.assertEqual("protected example differs from policy", check(item, broken, OrderBook(item.control)))
            self.assertEqual("comparison baseline changed", check(item, OrderBook(), broken))
        with patch.object(broken, "child", side_effect=["line-1", "unrelated"]):
            self.assertEqual("unexpected comparison result", check(item, OrderBook(), broken))

    def test_standalone_script(self):
        result = subprocess.run(
            [sys.executable, "-I", "-S", "examples/demo/read_patterns.py"],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(6, result.stdout.count(" OK - "))

    def test_command(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(0, main([]))
        self.assertEqual(6, out.getvalue().count(" OK - "))
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(0, main(["--case", "field"]))
        self.assertEqual(1, out.getvalue().count(" OK - "))
        self.assertIn("BOPLA", out.getvalue())
        self.assertIn("Inputs: staff, member", out.getvalue())
        self.assertIn("Comparison:", out.getvalue())
        with patch("examples.demo.read_patterns.check", return_value="unexpected"), redirect_stdout(StringIO()):
            self.assertEqual(1, main([]))
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
            main(["--case", "invalid"])
        self.assertEqual(2, error.exception.code)
