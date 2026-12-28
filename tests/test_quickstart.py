"""Exercise the onboarding path without installing packages."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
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

    def test_creation_retry_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(quickstart, "ROOT", Path(tmp)):
            folder = Path(tmp) / ".venv"

            def create(args, **kwargs):
                if "venv" in args:
                    (folder / "bin").mkdir()
                    (folder / "bin/python").touch()
                    (folder / "pyvenv.cfg").touch()

            with patch.object(quickstart, "supported", return_value=False), self.assertRaises(ValueError):
                quickstart.environment(True)
            self.assertFalse(folder.exists())
            with patch.object(quickstart, "supported", return_value=True), patch("subprocess.run") as run:
                run.side_effect = subprocess.CalledProcessError(1, "venv")
                with self.assertRaises(subprocess.CalledProcessError):
                    quickstart.environment(True)
                self.assertFalse(folder.exists())
                run.side_effect = create
                self.assertEqual(folder / "bin/python", quickstart.environment(True))
                self.assertIn("--require-virtualenv", run.call_args.args[0])
                self.assertIn("install", run.call_args.args[0])
                run.reset_mock()
                with redirect_stdout(StringIO()):
                    self.assertEqual(0, quickstart.main([]))
                for call in run.call_args_list:
                    self.assertNotIn("install", call.args[0])
                    self.assertTrue(call.kwargs["check"])
                run.side_effect = subprocess.CalledProcessError(1, "probe")
                with redirect_stderr(StringIO()), redirect_stdout(StringIO()) as out:
                    self.assertEqual(1, quickstart.main([]))
                self.assertFalse(out.getvalue())
                self.assertTrue(folder.exists())

                run.side_effect = [None, subprocess.CalledProcessError(1, "import pip")]
                with self.assertRaisesRegex(ValueError, "needs pip"):
                    quickstart.environment(True)
                self.assertTrue(folder.exists())

    def test_local_dependency_versions(self):
        check_samples.dependencies()
        for error in (None, check_samples.PackageNotFoundError):
            with self.subTest(error=error), patch.object(check_samples, "version", return_value="0.0",
                                                        side_effect=error) as lookup:
                with self.assertRaisesRegex(ValueError, "^Need "):
                    check_samples.dependencies()
                lookup.assert_called_once()

    def test_missing_suite_is_not_success(self):
        with patch.object(check_samples, "GROUPS", {"Absent": "no_such_test.py"}), \
                patch.object(sys, "path", sys.path.copy()), redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                check_samples.quality()
