"""Exercise the checkout CLI with synthetic local files."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import pask


class CheckoutCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="cli test ")
        self.addCleanup(folder.cleanup)
        self.spec = Path(folder.name, "my orders.yaml")
        self.profile = Path(folder.name, "my profile.yaml")
        self.spec.write_bytes((ROOT / "examples/openapi/orders.yaml").read_bytes())
        self.profile.write_bytes((ROOT / "examples/security-profile.example.yaml").read_bytes())

    def cli(self, *args, script="pask", code=0):
        result = subprocess.run([sys.executable, ROOT / f"scripts/{script}.py", *args],
                                cwd=self.spec.parent, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual("", result.stdout if code else result.stderr)
        return result.stderr if code else result.stdout

    def test_discovery_and_inspection(self):
        self.assertIn("inspect --spec examples/openapi/orders.yaml", self.cli("--help"))
        args = ("inspect", "--spec", self.spec)
        output = self.cli(*args)
        for part in ('GET "/orders/{orderId}"', "Who may read", "not_authorized"):
            self.assertIn(part, output)
        report = json.loads(self.cli(*args, "--json"))
        self.assertTrue(report.pop("next_steps"))
        self.assertEqual(report, json.loads(self.cli(*args, script="skill_workflow")))

    def test_readiness_parity_and_blockers(self):
        for extra in ([], ["--profile", self.profile]):
            args = ("readiness", "--spec", self.spec, "--json", *extra)
            report = json.loads(self.cli(*args))
            self.assertEqual(report, json.loads(self.cli(*args, script="skill_workflow")))
            self.assertEqual("not_authorized", report["execution"])
        self.assertEqual(1, report["profile"]["counts"]["blocked"])
        self.assertIn("target_authorization", report["profile"]["missing"])
        self.assertIn("Check disposable", self.cli("readiness", "--spec", self.spec, *extra))

    def test_input_diagnostics(self):
        self.profile.write_text("invalid: [private-marker")
        for args, reason in [
            (["inspect"], "usage"),
            (["inspect", "--spec", self.spec, "--private-marker"], "usage"),
            (["readiness", "--spec", self.spec, "--profile", "missing"], "unreadable_profile"),
            (["inspect", "--spec", "missing file"], "unreadable_spec"),
            (["inspect", "--spec", self.profile], "invalid_spec"),
            (["readiness", "--spec", self.spec, "--profile", self.profile], "invalid_profile"),
        ]:
            output = self.cli(*args, "--json", code=2)
            self.assertNotIn("private-marker", output)
            self.assertEqual(reason, json.loads(output)["error"])
            self.assertTrue(json.loads(output)["next_steps"])

        for content in ("invalid: [private-marker", "- private-marker"):
            self.spec.write_text(content)
            error = self.cli("inspect", "--spec", self.spec, code=2)
            self.assertIn("Invalid --spec", error)
            self.assertIn("Next:", error)
            self.assertNotIn("private-marker", error)
            self.assertNotIn("Traceback", error)

    def test_internal_errors(self):
        args = ["inspect", "--spec", str(self.spec), "--json"]
        for guard, reason in [
            (patch.dict(sys.modules, {"skill_workflow": None}), "dependencies"),
            (patch("skill_workflow.inspect", side_effect=KeyError("private-marker")), "analysis_failed"),
        ]:
            with guard, redirect_stderr(io.StringIO()) as stream:
                self.assertEqual(2, pask.main(args))
                self.assertEqual(reason, json.loads(stream.getvalue())["error"])
                self.assertNotIn("private-marker", stream.getvalue())

    def test_unsupported(self):
        self.spec.write_text("openapi: 3.1.0\npaths: {/orders: {post: {}}}")
        output = self.cli("inspect", "--spec", self.spec)
        self.assertIn("No guided read", output)
        self.assertIn("Review scope manually", output)

    def test_read_only(self):
        before = self.profile.read_bytes()
        with patch("socket.socket.connect", side_effect=AssertionError), \
                patch("subprocess.Popen", side_effect=AssertionError), redirect_stdout(io.StringIO()):
            for command in [["inspect"], ["readiness", "--profile", str(self.profile)]]:
                self.assertEqual(0, pask.main([*command, "--spec", str(self.spec)]))
        self.assertEqual(before, self.profile.read_bytes())
        self.assertEqual({self.profile, self.spec}, set(self.spec.parent.iterdir()))
