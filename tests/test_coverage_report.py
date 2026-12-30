"""Offline reporting with synthetic profiles and execution evidence."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import base64
import hashlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from coverage_report import build, check_answers, html_report, main, markdown
from generate_postman import generate, write_package
from plan_applicability import parse_yaml
from run_security_tests import artifact_digest, summary, summarize_junit
from authorization_matrix import matrix
from skill_workflow import propose


class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = parse_yaml(ROOT / "examples/openapi/orders.yaml")
        cls.profile = parse_yaml(ROOT / "examples/security-profile.example.yaml")
        ready = deepcopy(cls.profile)
        ready["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for fixture in ready[group].values():
                fixture["fixture_status"] = "verified"
        cls.ready = ready
        cls.package = generate(cls.spec, ready, ROOT)
        cls.manifest = cls.package["coverage-manifest.json"]
        cls.collection = cls.package["security.collection.json"]

    def run_data(self, code=0, counts=None):
        data = summary(self.manifest, code, counts)
        data["generation_sha256"] = artifact_digest(self.manifest, self.collection)
        return data

    def test_named_junit_requires_exact_suites_and_assertions(self):
        import xml.etree.ElementTree as ET

        root = ET.Element("testsuites")
        trace = self.manifest["generation_traceability"][0]
        for i, req in enumerate(trace["requests"]):
            suite = ET.SubElement(root, "testsuite", name=trace["collection_folder"] + " / " + req["name"],
                                  tests=str(len(req["assertions"])), failures=str(i), errors="0")
            for title in reversed(req["assertions"]):
                case = ET.SubElement(suite, "testcase", name=title)
            if i:
                ET.SubElement(case, "failure", type="AssertionFailure", message="PRIVATE")
        with tempfile.TemporaryDirectory() as tmp:
            def read(xml):
                path = Path(tmp) / "report.xml"
                ET.ElementTree(xml).write(path, encoding="utf-8")
                outcomes = []
                counts = summarize_junit(path, self.manifest, outcomes)
                return counts, outcomes

            counts, outcomes = read(root)
            self.assertEqual(["passed", "failed", "passed"], outcomes)
            run = dict(self.run_data(1, counts), assertion_outcomes=outcomes)
            report = build(self.manifest, self.collection, run)
            self.assertEqual("failed", report["rule_evidence"]["rules"][0]["result"])
            self.assertNotIn("PRIVATE", json.dumps(report))
            for change in (lambda x: x[1].set("name", x[0].get("name")),
                           lambda x: x[1][0].set("name", x[1][1].get("name")),
                           lambda x: x[1].remove(x[1][0]),
                           lambda x: ET.SubElement(x[0][0], "skipped"),
                           lambda x: ET.SubElement(x[0][0], "error"),
                           lambda x: x[1].set("failures", "0")):
                edited = deepcopy(root)
                change(edited)
                self.assertEqual([], read(edited)[1])

    def test_partial_failure_is_visible_but_not_fully_observed(self):
        profile = deepcopy(self.ready)
        profile["bindings"].append(dict(profile["bindings"][0], test_id="AUTHZ-OBJ-004",
                                        structural_override=True,
                                        structural_override_reason="Review query check alongside path ID"))
        pkg = generate(self.spec, profile, ROOT)
        m, c = pkg["coverage-manifest.json"], pkg["security.collection.json"]
        for failed, expected in ((1, "failed"), (0, "unknown")):
            run = self.run_data(failed, dict(total=3, passed=3-failed, failed=failed, errors=0, skipped=0))
            run["generation_sha256"] = artifact_digest(m, c)
            run["assertion_outcomes"] = ["passed", "failed" if failed else "passed", "passed"]
            report = build(m, c, run)
            data = report["rule_evidence"]
            self.assertEqual(0, data["fully_observed"])
            self.assertEqual(expected, data["rules"][0]["result"])
            for render in (html_report, markdown):
                self.assertIn(f"deny (confirmed) - {expected}", render(report))
            run["cli_exit_code"] = 1 - failed
            run["execution_status"] = "failed"
            with self.assertRaises(ValueError):
                build(m, c, run)

    def test_tenant_evidence_requires_owner_and_distinguishes_untested_peer(self):
        spec = parse_yaml(ROOT / "examples/openapi/orders-tenant.yaml")
        profile = parse_yaml(ROOT / "examples/security-profile-tenant.example.yaml")
        ids = {r["actor"]: r["current"]["rule_id"] for r in matrix(spec, profile)["rows"]}
        profile["authorization"].reverse()
        profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for fixture in profile[group].values():
                fixture["fixture_status"] = "verified"
        pkg = generate(spec, profile, ROOT)
        m, c = pkg["coverage-manifest.json"], pkg["security.collection.json"]
        for results, expected in ((["passed"] * 3, "passed"),
                                  (["failed", "passed", "passed"], "unknown"),
                                  (["passed", "passed", "failed"], "failed")):
            failed = results.count("failed")
            run = summary(m, failed, dict(total=3, passed=3-failed, failed=failed, errors=0, skipped=0))
            run["generation_sha256"] = artifact_digest(m, c)
            self.assertEqual(0, build(m, c, run)["rule_evidence"]["fully_observed"])
            run["assertion_outcomes"] = results
            data = build(m, c, run)["rule_evidence"]
            self.assertEqual(2, data["confirmed"])
            self.assertEqual(1 if expected == "unknown" else 2, data["fully_observed"])
            self.assertEqual({ids["owner"]: results[0], ids["foreign_tenant_user"]: expected,
                              ids["same_tenant_peer"]: "unknown"},
                             {r["rule_id"]: r["result"] for r in data["rules"]})
            run["assertion_outcomes"] = results[:2]
            with self.assertRaises(ValueError):
                build(m, c, run)

    def test_same_template_on_two_operations_gets_distinct_suites(self):
        spec, profile = deepcopy(self.spec), deepcopy(self.ready)
        other = "/invoices/{orderId}"
        spec["paths"][other] = deepcopy(spec["paths"]["/orders/{orderId}"])
        binding = deepcopy(profile["bindings"][0])
        binding["operation"]["path"] = other
        profile["bindings"].append(binding)
        profile["authorization"] += [dict(r, operation="GET " + other) for r in profile["authorization"]
                                     if r["operation"] == "GET /orders/{orderId}"]
        pkg = generate(spec, profile, ROOT)
        manifest, collection = pkg["coverage-manifest.json"], pkg["security.collection.json"]
        names = [folder["name"] for folder in collection["item"]]
        self.assertEqual(2, len(set(names)))
        self.assertEqual(names, [t["collection_folder"] for t in manifest["generation_traceability"]])
        self.assertNotIn("[binding", self.collection["item"][0]["name"])
        self.assertEqual(2, len(build(manifest, collection)["bindings"]))

    def test_user_guide_samples(self):
        samples = ROOT / "examples/coverage"
        blocked = generate(self.spec, self.profile, ROOT)
        # Replay the aggregate counts recorded in the synthetic demo examples.
        for name, package, run in (
            ("blocked", blocked, None),
            ("passed", self.package, self.run_data(0, dict(total=3, passed=3, failed=0, errors=0, skipped=0))),
            ("failed", self.package, self.run_data(1, dict(total=3, passed=1, failed=2, errors=0, skipped=0))),
        ):
            with self.subTest(sample=name):
                report = build(package["coverage-manifest.json"], package["security.collection.json"], run)
                self.assertEqual(report, json.loads((samples / f"{name}.json").read_text(encoding="utf-8")))
                self.assertEqual(markdown(report) + "\n", (samples / f"{name}.md").read_text(encoding="utf-8"))
                page = html_report(report)
                self.assertEqual(page + "\n", (samples / f"{name}.html").read_text(encoding="utf-8"))
                self.assertIn(f">{report['execution']['status']}</span>", page)
                self.assertEqual(0 if name == "blocked" else 1, page.count("<svg "))
                self.assertIn("Missing prerequisites" if name == "blocked" else "Owner baseline", page)

    def test_html_handles_absent_and_incomplete_results(self):
        for run, verdict in ((None, "unknown"), (self.run_data(1), "incomplete")):
            page = html_report(build(self.manifest, self.collection, run))
            self.assertIn(f">{verdict}</span>", page)
            self.assertIn("Assertion results unavailable", page)
            self.assertNotIn("<svg", page)
        counts = dict(total=4, passed=1, failed=1, errors=1, skipped=1)
        page = html_report(build(self.manifest, self.collection, self.run_data(1, counts)))
        self.assertEqual(4, page.count('stroke-dasharray="25.0 100"'))
        self.assertIn("scenarios remain <strong>unknown", page)
        self.assertIn("4 reported assertions", page)

    def test_html_explains_cli_failure_with_passing_assertions(self):
        counts = dict(total=3, passed=3, failed=0, errors=0, skipped=0)
        note = "the Postman CLI exited with an error"
        self.assertIn(note, html_report(build(self.manifest, self.collection, self.run_data(1, counts))))
        self.assertNotIn(note, html_report(build(self.manifest, self.collection, self.run_data(0, counts))))

    def test_html_without_unbound_candidates(self):
        report = build(self.manifest, self.collection)
        report["catalog"]["unbound"] = []
        page = html_report(report)
        self.assertIn("Unbound structural candidates - none", page)
        self.assertNotIn("Review these with the API owner", page)

    def test_html_empty_profile_and_invalid_totals(self):
        package = generate(self.spec, {**self.profile, "bindings": []}, ROOT)
        page = html_report(build(package["coverage-manifest.json"], package["security.collection.json"]))
        self.assertIn("No profile bindings supplied", page)
        self.assertNotIn("<details", page)
        self.assertNotIn("Expand or collapse", page)
        for total in (0, 2):
            counts = dict(total=total, passed=1, failed=0, errors=0, skipped=0)
            with self.assertRaises(ValueError):
                build(self.manifest, self.collection, self.run_data(0, counts))

    def test_html_is_inert_and_preserves_text(self):
        report = build(self.manifest, self.collection)
        hostile = '</bdi><script>alert(1)</script><img src="x" onerror="x">& 注文'
        binding = report["bindings"][0]
        binding.update(operation=hostile, next=hostile, missing=[hostile])
        report["matched_answer_policy"] = hostile
        report["catalog"]["templates"] = [hostile]
        binding["requests"][0].update(name=hostile, assertions=[hostile])
        page = html_report(report)
        tags, text = [], []

        class Reader(HTMLParser):
            def handle_starttag(self, tag, attrs):
                tags.append((tag, dict(attrs)))

            def handle_data(self, data):
                text.append(data)

        parser = Reader()
        parser.feed(page)
        parser.close()
        self.assertEqual(7, "".join(text).count(hostile))
        for tag, attrs in tags:
            self.assertNotIn(tag, {"script", "link", "img", "iframe", "object", "form", "base"})
            self.assertFalse({"href", "src", "style"} & attrs.keys())
            self.assertFalse(any(k.startswith("on") for k in attrs))
        css = page.split("<style>")[1].split("</style>")[0]
        digest = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
        self.assertIn(f"default-src 'none'; style-src 'sha256-{digest}'", page)

    def test_blocked_and_exact_answer_match(self):
        answers = dict(operation=self.profile["bindings"][0]["operation"], policy="owner_only",
                       owner=dict(role="user", tenant="a"), peer=dict(role="user", tenant="a"),
                       denial_statuses=[404])
        draft = propose(self.spec, answers, ROOT)
        package = generate(self.spec, draft, ROOT)
        pair = package["coverage-manifest.json"], package["security.collection.json"]
        self.assertEqual("owner_only", check_answers(self.spec, draft, answers, *pair))
        with self.assertRaises(ValueError):
            check_answers(self.spec, draft, {**answers, "denial_statuses": [403]}, *pair)
        report = build(*pair)
        self.assertEqual(1, report["binding_counts"]["blocked"])
        self.assertIn("binding_review", report["bindings"][0]["missing"])
        self.assertEqual(0, report["generated_requests"])
        self.assertIsNone(report["execution"]["assertions"])
        self.assertIn("AUTHZ-TENANT-001", report["catalog"]["structural_candidates"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_package(package, root / "pkg")
            (root / "answers.json").write_text(json.dumps(answers))
            profile = root / "profile.yaml"
            profile.write_text(json.dumps(draft))
            args = ["--package", str(root / "pkg"), "--answers", str(root / "answers.json"),
                    "--spec", str(ROOT / "examples/openapi/orders.yaml"), "--profile", str(profile)]
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(0, main(args))
            self.assertIn("Matched answer policy owner_only", out.getvalue())
            for argv, content in ((args[:-2], json.dumps(draft)),
                                  (args, json.dumps({**draft, "extra": "PRIVATE"})),
                                  (args, "PRIVATE: [")):
                profile.write_text(content)
                with redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(1, main(argv))
                self.assertFalse(out.getvalue())
                self.assertNotIn("PRIVATE", err.getvalue())

    def test_incomplete_report_and_markdown(self):
        run = dict(self.run_data(1), report_error="PRIVATE")
        report = build(self.manifest, self.collection, run)
        self.assertEqual("incomplete", report["execution"]["status"])
        row = report["bindings"][0]
        row["operation"] = "GET /orders/{id}:cancel"
        row["requests"][0]["name"] = "one/two: ok, `<tag>\n# heading"
        text = markdown(report)
        self.assertIn("/orders/{id}:cancel", text)
        self.assertIn("one/two: ok, %60%3Ctag%3E%0A%23 heading", text)
        self.assertNotIn("PRIVATE", text)

    def test_aggregate_execution_never_becomes_a_scenario_pass(self):
        for code, counts, status in (
            (0, dict(total=3, passed=3, failed=0, errors=0, skipped=0), "passed"),
            (1, dict(total=3, passed=1, failed=1, errors=1, skipped=0), "failed"),
            (0, dict(total=3, passed=2, failed=0, errors=0, skipped=1), "failed"),
            (1, None, "incomplete"),
        ):
            with self.subTest(status=status):
                report = build(self.manifest, self.collection, self.run_data(code, counts))
                self.assertEqual(status, report["execution"]["status"])
                self.assertEqual(counts, report["execution"]["assertions"])
                self.assertTrue(all(v is None for v in report["scenario_results"].values()))
                self.assertIn("Owner can read", markdown(report))
                self.assertEqual(2, len(report["bindings"][0]["requests"]))
                self.assertIn("unknown", markdown(report))

    def test_profile_order_and_collection_order_are_independent(self):
        profile = deepcopy(self.ready)
        extra = deepcopy(profile["bindings"][0])
        extra.update(test_id="AUTHZ-OBJ-002", isolation_verified=True)
        extra["operation"]["method"] = "PATCH"
        profile["bindings"].insert(0, extra)
        profile["authorization"].append({**profile["authorization"][0], "operation": "PATCH /orders/{orderId}"})
        for review, expected in (("confirmed", "unsupported"), ("not_applicable", "not_applicable")):
            extra["review_state"] = review
            pkg = generate(self.spec, profile, ROOT)
            report = build(pkg["coverage-manifest.json"], pkg["security.collection.json"])
            first, second = report["bindings"]
            self.assertEqual(expected, first["status"])
            self.assertEqual("AUTHZ-OBJ-002", first["test_id"])
            self.assertEqual(0, second["requests"][0]["folder_index"])
            self.assertEqual(1, second["rule"]["binding_index"])
            self.assertEqual(1, report["binding_counts"][expected])
            self.assertTrue(markdown(report).isascii())
            for index in (0, 2):
                bad = deepcopy(pkg["coverage-manifest.json"])
                for outcome in bad["outcomes"]:
                    if outcome.get("rule", {}).get("binding_index") == 1:
                        outcome["rule"]["binding_index"] = index
                with self.assertRaises(ValueError):
                    build(bad, pkg["security.collection.json"])

    def test_mismatched_or_inconsistent_inputs(self):
        run = self.run_data(0, dict(total=3, passed=3, failed=0, errors=0, skipped=0))
        for change in ({"generation_sha256": None}, {"execution_status": "failed"},
                       {"generated_requests": 4}, {"cli_exit_code": 1},
                       {"executed_assertions": {**run["executed_assertions"], "total": 2}}):
            with self.assertRaises(ValueError):
                build(self.manifest, self.collection, {**run, **change})
        for field, value in (("profile_review_state", "proposed"), ("expected_decision", "allow")):
            changed = deepcopy(self.manifest)
            changed["generation_traceability"][0][field] = value
            with self.assertRaises(ValueError):
                build(changed, self.collection)
        changed = deepcopy(self.collection)
        changed["info"]["name"] = "other"
        with self.assertRaises(ValueError):
            build(self.manifest, changed, run)
        changed = deepcopy(self.manifest)
        changed["generation_traceability"][0]["requests"][0]["assertions"] = ["stale"]
        with self.assertRaises(ValueError):
            build(changed, self.collection)

    def test_cli_without_environment_or_free_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "package"
            data = deepcopy(self.package)
            data["coverage-manifest.json"]["outcomes"][0]["reason"] = "PRIVATE"
            write_package(data, package)
            (package / "security.environment.json").unlink()
            for fmt in ("json", "markdown", "html"):
                stdout = io.StringIO()
                with redirect_stdout(stdout), patch("subprocess.run", side_effect=AssertionError):
                    self.assertEqual(0, main(["--package", str(package), "--format", fmt]))
                self.assertNotIn("PRIVATE", stdout.getvalue())
                if fmt == "html":
                    self.assertTrue(stdout.getvalue().startswith("<!doctype html>"))
                if fmt == "json":
                    self.assertEqual(1, json.loads(stdout.getvalue())["binding_counts"]["generated"])
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(1, main(["--package", str(package), "--execution", "missing"]))
            self.assertFalse(output.getvalue())
            mismatch = Path(tmp) / "wrong.json"
            mismatch.write_text(json.dumps(dict(self.run_data(), generation_sha256="wrong")))
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(1, main(["--package", str(package), "--format", "html",
                                          "--execution", str(mismatch)]))
            self.assertFalse(output.getvalue())
            for fmt, renderer in (("markdown", "markdown"), ("html", "html_report")):
                with patch("coverage_report." + renderer, side_effect=ValueError("PRIVATE")):
                    with redirect_stderr(io.StringIO()) as errors, redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(1, main(["--package", str(package), "--format", fmt]))
                    self.assertFalse(out.getvalue())
                    self.assertNotIn("PRIVATE", errors.getvalue())
