"""Execution reporting: deterministic fake CLI and JUnit fixture tests."""
from copy import deepcopy
import io
from contextlib import redirect_stdout, redirect_stderr
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import subprocess

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from run_security_tests import summarize_junit, summary, execute, main, ExecutionError, inspect_package
from generate_postman import generate, write_package
from plan_applicability import parse_yaml


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        profile=parse_yaml(ROOT/"examples/security-profile.example.yaml")
        profile["target"].update(authorization_confirmed=True,isolated_environment=True)
        for group in ("actors","resources"):
            for fixture in profile[group].values():
                fixture["fixture_status"]="verified"
        cls.package=generate(parse_yaml(ROOT/"examples/openapi/orders.yaml"),profile,ROOT)

    def demo_package(self, base):
        package=deepcopy(self.package)
        values={"base_url":base,"actor_owner_token":"fake-owner",
                "actor_non_owner_token":"fake-peer","fixture_owner_resource_id":"fixture-1",
                "canary_owner_resource":"fixture-canary"}
        for entry in package["security.environment.json"]["values"]:
            entry["value"]=values[entry["key"]]
        return package

    def test_junit_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"run.xml"
            file.write_text('<testsuite><testcase name="a"/><testcase name="b">'
                            '<failure message="sensitive value"/></testcase>'
                            '<testcase name="c"><skipped/></testcase></testsuite>')
            counts=summarize_junit(file)
            self.assertEqual(dict(total=3,passed=1,failed=1,errors=0,skipped=1),counts)
            file.write_text('<testsuite/>')
            with self.assertRaises(ExecutionError):
                summarize_junit(file)

    def test_report_does_not_repeat_failure_message(self):
        m=self.package["coverage-manifest.json"]
        data=summary(m,1,dict(total=2,passed=1,failed=1,errors=0,skipped=0))
        self.assertEqual("failed",data["execution_status"])
        self.assertIsNone(data["coverage"]["executed_scenarios"])
        self.assertNotIn("sensitive",json.dumps(data))

    def test_runner_pass_and_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            package=folder/"package"
            write_package(self.demo_package("http://127.0.0.1:8765"),package)
            def fake_cli(cmd,**kwargs):
                output=Path(cmd[cmd.index("--reporter-junit-export")+1])
                output.write_text('<testsuite><testcase name="a"/><testcase name="b"/></testsuite>')
                return subprocess.CompletedProcess(cmd,0,stdout=b"token-not-to-save",stderr=b"")
            with patch("run_security_tests.subprocess.run",side_effect=fake_cli):
                status,report=execute(package,folder/"passed", demo_local=True)
            self.assertEqual(0,status)
            self.assertEqual("passed",report["execution_status"])
            content=(folder/"passed/security-execution.json").read_text()
            self.assertNotIn("token-not-to-save",content)
            def failing_cli(cmd,**kwargs):
                output=Path(cmd[cmd.index("--reporter-junit-export")+1])
                output.write_text('<testsuite><testcase name="a"><failure message="secret"/></testcase></testsuite>')
                return subprocess.CompletedProcess(cmd,1,stdout=b"",stderr=b"")
            with patch("run_security_tests.subprocess.run",side_effect=failing_cli):
                status,report=execute(package,folder/"failed", demo_local=True)
            self.assertEqual(1,status)
            self.assertEqual("failed",report["execution_status"])
            self.assertNotIn("secret",json.dumps(report))

    def test_empty_collection_fails_closed_without_launching_cli(self):
        with tempfile.TemporaryDirectory() as folder:
            package=Path(folder)/"package"
            blocked_profile=parse_yaml(ROOT/"examples/security-profile.example.yaml")
            blocked=generate(parse_yaml(ROOT/"examples/openapi/orders.yaml"),blocked_profile,ROOT)
            write_package(blocked,package)
            with patch("run_security_tests.subprocess.run") as call:
                with self.assertRaises(ExecutionError):
                    execute(package,Path(folder)/"report", demo_local=True)
                call.assert_not_called()

    def test_failed_cli_missing_report_cannot_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            package=base/"package"
            write_package(self.demo_package("http://127.0.0.1:8765"),package)
            with patch("run_security_tests.subprocess.run",return_value=subprocess.CompletedProcess([],1,b"",b"")):
                status,report=execute(package,base/"failed", demo_local=True)
            self.assertEqual(1,status)
            self.assertEqual("incomplete",report["execution_status"])
            self.assertIsNone(report["executed_assertions"])

    def test_missing_runtime_vars_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            package=Path(folder)/"package"
            write_package(self.package,package)
            with self.assertRaisesRegex(ExecutionError,"Required runtime"):
                execute(package,Path(folder)/"report", demo_local=True)



    def test_cli_launch_and_timeout_diagnostics(self):
        for error in (FileNotFoundError("private-detail"),
                      subprocess.TimeoutExpired("postman", 1, output=b"secret")):
            with self.subTest(error=type(error).__name__), tempfile.TemporaryDirectory() as folder:
                base = Path(folder)
                write_package(self.demo_package("http://127.0.0.1:8765"), base / "package")
                with patch("run_security_tests.subprocess.run", side_effect=error):
                    status, report = execute(base / "package", base / "report", demo_local=True)
                self.assertEqual(1, status)
                self.assertEqual("incomplete", report["execution_status"])
                self.assertIn(type(error).__name__, report["report_error"])
                self.assertNotIn("secret", json.dumps(report))
                self.assertNotIn("private-detail", json.dumps(report))

    def test_exit_code_and_assertions_must_both_pass(self):
        for cli_code, child in ((0, '<failure/>'), (1, '')):
            with self.subTest(code=cli_code), tempfile.TemporaryDirectory() as folder:
                base = Path(folder)
                write_package(self.demo_package("http://127.0.0.1:8765"), base / "package")
                def fake_cli(cmd, **kwargs):
                    Path(cmd[-1]).write_text('<testsuite><testcase>' + child + '</testcase></testsuite>')
                    return subprocess.CompletedProcess(cmd, cli_code)
                with patch("run_security_tests.subprocess.run", side_effect=fake_cli):
                    status, report = execute(base / "package", base / "report", demo_local=True)
                self.assertEqual(1, status)
                self.assertEqual("failed", report["execution_status"])

    def test_existing_output_and_scenario_mismatch_refuse_launch(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            package = self.demo_package("http://127.0.0.1:8765")
            write_package(package, base / "package")
            with patch("run_security_tests.subprocess.run") as call:
                with self.assertRaisesRegex(ExecutionError, "Output exists"):
                    execute(base / "package", base, demo_local=True)
                manifest = package["coverage-manifest.json"]
                manifest["generated_scenarios"] += 1
                (base / "package/coverage-manifest.json").write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ExecutionError, "scenario count"):
                    execute(base / "package", base / "report", demo_local=True)
                call.assert_not_called()

    def test_invalid_and_oversized_junit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.xml"
            for content in ('<unexpected/>', '<testsuite>', '<testsuite>' + ' ' * 100 + '</testsuite>'):
                path.write_text(content)
                with patch("run_security_tests.MAX_JUNIT_BYTES", 80):
                    with self.assertRaises(ExecutionError):
                        summarize_junit(path)

    def test_main_exit_codes_and_safe_diagnostics(self):
        for code in (0, 1):
            report = summary(self.package["coverage-manifest.json"], code,
                             dict(total=1, passed=1, failed=0, errors=0, skipped=0),
                             "Safe diagnostic" if code else None)
            out, err = io.StringIO(), io.StringIO()
            with patch("run_security_tests.execute", return_value=(code, report)), redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(code, main(["--package", "unused", "--output", "unused"]))
            self.assertIn(f"CLI exit code: {code}", out.getvalue())
            if code:
                self.assertIn("Safe diagnostic", err.getvalue())
        for error in (PermissionError("unwritable"), FileExistsError("race"), OSError("disk full"), ExecutionError("invalid")):
            err = io.StringIO()
            with patch("run_security_tests.execute", side_effect=error), redirect_stderr(err):
                self.assertEqual(2, main(["--package", "unused", "--output", "unused"]))
            self.assertIn("ERROR:", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())

    def test_invalid_target_rejected_before_launch(self):
        for target in ("http://[", "http://", "file:///tmp/example"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as folder:
                base = Path(folder)
                write_package(self.demo_package(target), base / "package")
                with patch("run_security_tests.subprocess.run") as call:
                    with self.assertRaisesRegex(ExecutionError, "HTTP"):
                        execute(base / "package", base / "report", demo_local=True)
                    call.assert_not_called()

    def test_target_warning_does_not_print_environment_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            write_package(self.demo_package("https://example.test"), base / "package")
            err = io.StringIO()
            with redirect_stderr(err):
                inspect_package(base / "package")
            self.assertIn("authorized environment", err.getvalue())
            self.assertNotIn("fake-owner", err.getvalue())


if __name__=="__main__":
    unittest.main()
