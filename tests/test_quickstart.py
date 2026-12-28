"""Exercise the onboarding path without installing packages."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_samples
import quickstart


class QuickstartTests(unittest.TestCase):
    def test_missing_environment_requires_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(quickstart, "ROOT", Path(tmp)):
            with patch("subprocess.run") as run, self.assertRaisesRegex(ValueError, "--install"):
                quickstart.environment(False)
            run.assert_not_called()
            self.assertFalse((Path(tmp) / ".venv").exists())

    def test_refuse_broken_or_linked_environment(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(quickstart, "ROOT", Path(tmp)):
            folder = Path(tmp) / ".venv"
            with patch("subprocess.run") as run:
                folder.symlink_to(Path(tmp))
                with self.assertRaises(ValueError):
                    quickstart.environment(True)
                folder.unlink()
                folder.mkdir()
                with self.assertRaises(ValueError):
                    quickstart.environment(True)
                run.assert_not_called()

    def test_check_only_never_installs(self):
        with patch.object(quickstart, "environment", return_value=sys.executable) as env, \
                patch("subprocess.run") as run, redirect_stdout(StringIO()):
            self.assertEqual(0, quickstart.main([]))
        env.assert_called_once_with(False)
        for call in run.call_args_list:
            args = call.args[0]
            if "install" in args:
                self.assertIn("--dry-run", args)
                self.assertIn("--no-index", args)
            self.assertTrue(call.kwargs["check"])

    def test_missing_suite_is_not_success(self):
        with patch.object(check_samples, "GROUPS", {"Absent": "no_such_test.py"}), \
                patch.object(sys, "path", sys.path.copy()), redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                check_samples.quality()
