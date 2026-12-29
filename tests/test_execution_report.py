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
from run_security_tests import summarize_junit, summary, execute, main, ExecutionError, inspect_package, format_execution_summary
from generate_postman import generate, write_package
from coverage_report import build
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

    def generated_package(self, variant, *, custom_aliases=False):
        suffix = "-" + variant if variant else ""
        profile = parse_yaml(ROOT / f"examples/security-profile{suffix}.example.yaml")
        spec = parse_yaml(ROOT / f"examples/openapi/orders{suffix}.yaml")
        profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for label, fixture in profile[group].items():
                fixture["fixture_status"] = "verified"
                if custom_aliases:
                    fixture["fixture"] = "custom_" + label
        return generate(spec, profile, ROOT)

    def populate(self, package):
        # Populate only the actual generated keys, including custom aliases.
        for entry in package["security.environment.json"]["values"]:
            entry["value"] = "http://127.0.0.1:8765" if entry["key"] == "base_url" else "fixture-1"
        return package

    def test_preflight_accepts_custom_aliases_for_each_template(self):
        for variant in ("", "query", "tenant"):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "package"
                package = self.populate(self.generated_package(variant, custom_aliases=True))
                self.assertEqual(1, package["coverage-manifest.json"]["generated_scenarios"])
                write_package(package, path)
                inspect_package(path)
                # Removing a custom required key must fail, rather than silently
                # accepting the union of entries present in the environment.
                env = package["security.environment.json"]
                key = next(v["key"] for v in env["values"] if v["key"].startswith("fixture_custom_"))
                env["values"] = [v for v in env["values"] if v["key"] != key]
                (path / "security.environment.json").write_text(json.dumps(env))
                with self.assertRaisesRegex(ExecutionError, key):
                    inspect_package(path)

    def test_preflight_requires_union_for_mixed_scenarios(self):
        package = self.populate(self.generated_package(""))
        tenant = self.populate(self.generated_package("tenant", custom_aliases=True))
        package["security.collection.json"]["item"].extend(tenant["security.collection.json"]["item"])
        manifest = package["coverage-manifest.json"]
        manifest["generated_scenarios"] = 2
        manifest["generated_requests"] = 4
        manifest["outcomes"].extend(r for r in tenant["coverage-manifest.json"]["outcomes"]
                                    if r["status"] == "generated")
        env = package["security.environment.json"]
        env["values"].extend(v for v in tenant["security.environment.json"]["values"] if v["key"] != "base_url")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "package"
            write_package(package, path)
            inspect_package(path)
            key = "actor_custom_foreign_tenant_user_token"
            next(v for v in env["values"] if v["key"] == key)["value"] = ""
            (path / "security.environment.json").write_text(json.dumps(env))
            with self.assertRaisesRegex(ExecutionError, key):
                inspect_package(path)

    def test_preflight_rejects_disabled_and_duplicate_required_keys(self):
        for case in ("disabled", "duplicate"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                package = self.demo_package("http://127.0.0.1:8765")
                values = package["security.environment.json"]["values"]
                actor = next(v for v in values if v["key"] == "actor_non_owner_token")
                if case == "disabled":
                    actor["enabled"] = False
                else:
                    values.append(dict(actor))
                path = Path(tmp) / "package"
                write_package(package, path)
                with self.assertRaises(ExecutionError):
                    inspect_package(path)

    def test_demo_checks_used_tokens_even_with_extra_variant_keys(self):
        for variant, used, unused, extra_value in (
            ("", "actor_non_owner_token", "actor_foreign_tenant_user_token", "demo-foreign-token"),
            ("query", "actor_non_owner_token", "actor_foreign_tenant_user_token", "demo-foreign-token"),
            ("tenant", "actor_foreign_tenant_user_token", "actor_non_owner_token", "demo-peer-token"),
        ):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as tmp:
                package = self.populate(self.generated_package(variant))
                values = package["security.environment.json"]["values"]
                next(v for v in values if v["key"] == "actor_owner_token")["value"] = "demo-owner-token"
                next(v for v in values if v["key"] == used)["value"] = "not-a-demo-token"
                values.append({"key": unused, "value": extra_value, "enabled": True})
                path = Path(tmp) / "package"
                write_package(package, path)
                with patch("run_security_tests.subprocess.run") as call:
                    with self.assertRaisesRegex(ExecutionError, "synthetic token"):
                        execute(path, Path(tmp) / "report", demo_local=True)
                    call.assert_not_called()

    def test_fixture_delimiters_are_rejected_before_launch(self):
        for variant in ("", "query", "tenant"):
            for invalid in ("id&other=1", "id#fragment", "id%26", "id/other", "id?other", ".", "..", "id\n"):
                with self.subTest(variant=variant, invalid=invalid), tempfile.TemporaryDirectory() as tmp:
                    package = self.populate(self.generated_package(variant))
                    values = package["security.environment.json"]["values"]
                    next(v for v in values if v["key"].startswith("fixture_"))["value"] = invalid
                    path = Path(tmp) / "package"
                    write_package(package, path)
                    with patch("run_security_tests.subprocess.run") as call:
                        with self.assertRaisesRegex(ExecutionError, "Unsafe runtime fixture identifier"):
                            execute(path, Path(tmp) / "report", demo_local=True)
                        call.assert_not_called()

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
            self.assertNotIn("assertion_outcomes", report)
            self.assertIn("could not be matched", report["attribution_note"])
            self.assertIn(report["attribution_note"], format_execution_summary(report))
            content=(folder/"passed/security-execution.json").read_text()
            self.assertNotIn("token-not-to-save",content)
            coverage = build(self.package["coverage-manifest.json"], self.package["security.collection.json"],
                             json.loads(content))
            self.assertEqual("passed", coverage["execution"]["status"])
            self.assertEqual(2, coverage["execution"]["assertions"]["passed"])
            self.assertIsNone(coverage["scenario_results"]["executed"])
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
