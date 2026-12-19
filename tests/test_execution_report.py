"""Execution reporting: deterministic fake CLI and JUnit fixture tests."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import subprocess

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from run_security_tests import summarize_junit, summary, execute, ExecutionError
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
                status,report=execute(package,folder/"passed")
            self.assertEqual(0,status)
            self.assertEqual("passed",report["execution_status"])
            content=(folder/"passed/security-execution.json").read_text()
            self.assertNotIn("token-not-to-save",content)
            def failing_cli(cmd,**kwargs):
                output=Path(cmd[cmd.index("--reporter-junit-export")+1])
                output.write_text('<testsuite><testcase name="a"><failure message="secret"/></testcase></testsuite>')
                return subprocess.CompletedProcess(cmd,1,stdout=b"",stderr=b"")
            with patch("run_security_tests.subprocess.run",side_effect=failing_cli):
                status,report=execute(package,folder/"failed")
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
                    execute(package,Path(folder)/"report")
                call.assert_not_called()

    def test_failed_cli_missing_report_cannot_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            package=base/"package"
            write_package(self.demo_package("http://127.0.0.1:8765"),package)
            with patch("run_security_tests.subprocess.run",return_value=subprocess.CompletedProcess([],1,b"",b"")):
                status,report=execute(package,base/"failed")
            self.assertEqual(1,status)
            self.assertEqual("incomplete",report["execution_status"])
            self.assertIsNone(report["executed_assertions"])

    def test_missing_runtime_vars_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            package=Path(folder)/"package"
            write_package(self.package,package)
            with self.assertRaisesRegex(ExecutionError,"Required runtime"):
                execute(package,Path(folder)/"report")


if __name__=="__main__":
    unittest.main()
