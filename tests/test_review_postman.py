"""Offline review must never promote a request to execution evidence."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from authorization_matrix import matrix
from review_postman import apply_review, main, markdown, measure, report, worksheet

SPEC = ROOT / "examples/openapi/orders-tenant.yaml"
PROFILE = ROOT / "examples/security-profile-tenant.example.yaml"
COLLECTION = ROOT / "examples/postman/tenant-checks.json"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.spec = SPEC.read_bytes()
        self.profile = PROFILE.read_bytes()
        self.collection = json.loads(COLLECTION.read_bytes())
        self.folder = self.collection["item"][0]
        self.first, self.second = self.folder["item"]

    def draft(self):
        return worksheet(self.spec, self.profile, json.dumps(self.collection).encode())

    def test_mapping_is_per_rule_and_never_execution(self):
        original = self.draft()
        rows = matrix(yaml.safe_load(self.spec), yaml.safe_load(self.profile))["rows"]
        self.assertEqual({r["current"]["rule_id"] for r in rows}, {r["rule_id"] for r in original["rules"]})
        self.assertEqual(["root.1.2"], [item["request"] for item in original["unmatched"]])
        self.assertEqual(0, report(original)["mapped_rules"])
        edited = deepcopy(original)
        for row in edited["rules"]:
            self.assertEqual(1, len(row["candidates"]))
            row["candidates"][0]["review"] = "reuse" if row["actor"] == "owner" else "reject"
        apply_review(original, edited)
        data = report(original)
        self.assertEqual(1, data["mapped_rules"])
        self.assertEqual("not_run", data["execution"])
        self.assertFalse(data["approval_granted"])
        self.assertNotIn("passed", json.dumps(data))

    def test_events_and_private_collection_data(self):
        secret = "private-test-value"
        self.first["name"] = secret
        self.first["request"].update(url=f"https://example.invalid/tenant-orders/{secret}?value={secret}",
                                     header=[{"key": "test", "value": secret}])
        event = {"listen": "test", "script": {"exec": secret}}
        self.collection["event"] = [event]
        self.folder["event"] = [dict(event, disabled=True), event]
        self.first["event"] = [dict(event, listen="prerequest"), dict(event, script={"exec": [" "]})]
        self.second["request"] = {"method": "GET", "url": {"path": ["tenant-orders", ":id"]}}
        data = report(self.draft())
        self.assertNotIn(secret, markdown(data) + json.dumps(data))
        self.assertEqual(["root#1", "root.1#2"] * 2, [c["event"] for c in data["rules"][0]["candidates"]])
        self.assertEqual([], data["unmatched"])

    def test_static_route_wins_even_without_a_rule(self):
        spec = yaml.safe_load(self.spec)
        spec["paths"]["/tenant-orders/current"] = {"get": {}}
        self.spec = yaml.safe_dump(spec).encode()
        self.first["request"]["url"] = "/tenant-orders/current"
        self.assertFalse(self.draft()["rules"][0]["candidates"])
        self.first["request"].update(method="POST", url="/tenant-orders/123")
        self.assertFalse(self.draft()["rules"][0]["candidates"])
        self.first["request"].update(method="GET", url={"path": ["tenant-orders", "123"], "raw": "/other"})
        self.assertFalse(self.draft()["rules"][0]["candidates"])

    def test_unknown_policy_and_disabled_events(self):
        profile = yaml.safe_load(self.profile)
        profile["authorization"][1]["decision"] = "unknown"
        self.profile = yaml.safe_dump(profile).encode()
        self.assertFalse(self.draft()["rules"][1]["candidates"])
        self.first["event"][0]["disabled"] = True
        self.assertEqual(2, len(self.draft()["unmatched"]))

    def test_reject_changed_inputs_invalid_edits_and_duplicate_keys(self):
        saved = self.draft()
        for change in (lambda s: s["fixtures"][0].update(seconds=True),
                       lambda s: s["fixtures"][0].update(seconds=-1),
                       lambda s: s["fixtures"][0].update(status="verified"),
                       lambda s: s["rules"][0]["candidates"][0].update(review="passed"),
                       lambda s: s["rules"][0]["candidates"][0].update(request="root.1.2"),
                       lambda s: s["rules"].pop()):
            edited = deepcopy(saved)
            change(edited)
            with self.assertRaises(ValueError):
                apply_review(deepcopy(saved), edited)
        self.first["event"][0]["script"]["exec"] = ["changed"]
        with self.assertRaises(ValueError):
            apply_review(self.draft(), saved)
        with self.assertRaises(ValueError):
            worksheet(self.spec, self.profile, b'{"item":[], "item": []}')

    def test_time_shared_fixtures_once_and_resume(self):
        sheet = worksheet(self.spec, self.profile)
        self.assertEqual(4, len(sheet["fixtures"]))
        self.assertIsNone(report(sheet)["recorded_seconds"])
        sheet["fixtures"][0]["seconds"] = 0
        with patch("builtins.input", side_effect=["", "", "s", "s"]), patch(
                "review_postman.time.monotonic", side_effect=[10, 35]), redirect_stderr(io.StringIO()):
            measure(sheet)
        self.assertEqual(25, report(sheet)["recorded_seconds"])
        self.assertEqual(2, report(sheet)["untimed_fixtures"])
        self.assertEqual("configured", sheet["fixtures"][1]["status"])

    def test_cli_round_trip_and_safe_errors(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            path = Path(tmp) / "review.json"
            args = ["--spec", str(SPEC), "--profile", str(PROFILE), "--collection", str(COLLECTION)]
            self.assertEqual(0, main(args + ["--save", str(path)]))
            self.assertIn("root.1.1#1", out.getvalue())
            saved = path.read_bytes()
            self.assertEqual(1, main(args + ["--save", str(path)]))
            self.assertEqual(saved, path.read_bytes())
            data = json.loads(saved)
            data["fixtures"][0]["seconds"] = 10
            data["rules"][0]["candidates"][0]["review"] = "reuse"
            path.write_text(json.dumps(data))
            out.seek(0)
            out.truncate()
            self.assertEqual(0, main(args + ["--review", str(path), "--format", "json"]))
            result = json.loads(out.getvalue())
            self.assertEqual((10, 1), (result["recorded_seconds"], result["mapped_rules"]))
            path.write_text("private-broken-file")
            self.assertEqual(1, main(args + ["--review", str(path)]))
            self.assertNotIn("private-broken-file", err.getvalue())

    def test_host_forms_and_ambiguous_paths(self):
        for host in ("api.example.invalid", "127.0.0.1", "127.0.0.1:8765", "localhost:3000", "{{host}}:{{port}}", "https://example.invalid"):
            url = host + "/tenant-orders/1"
            for request in (url, {"method": "GET", "url": {"raw": url}},
                            {"method": "GET", "url": {"raw": url, "path": ["tenant-orders", "1"]}}):
                self.first["request"] = request
                self.assertEqual(1, len(self.draft()["rules"][0]["candidates"]))
        for url in ("foo/tenant-orders/1", "/tenant-orders/1/", "v2.1/tenant-orders/1", "report.json/tenant-orders/1",
                    "api.example.invalid//x/tenant-orders/1", "localhost//tenant-orders/1", "{{host}}//tenant-orders/1"):
            self.first["request"] = url
            self.assertEqual("no unique operation", self.draft()["unmatched"][0]["reason"])
        spec = yaml.safe_load(self.spec)
        spec["paths"]["/{group}/1"] = {"get": {}}
        self.spec = yaml.safe_dump(spec).encode()
        self.first["request"] = "/tenant-orders/1"
        self.assertEqual("no unique operation", self.draft()["unmatched"][0]["reason"])
        self.first["request"] = "/other/1"
        self.assertEqual("no reviewable rule", self.draft()["unmatched"][0]["reason"])

    def test_cli_preserves_completed_measurements_on_interrupt(self):
        args = ["--spec", str(SPEC), "--profile", str(PROFILE), "--time"]
        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()) as errors:
            with self.assertRaises(SystemExit):
                main(args)
            with patch("builtins.input") as prompt:
                for path in (Path(tmp) / "missing" / "file", PROFILE):
                    self.assertEqual(1, main(args + ["--save", str(path)]))
                prompt.assert_not_called()
            for error in (EOFError, KeyboardInterrupt, OSError, UnicodeError):
                path = Path(tmp) / error.__name__
                with patch("builtins.input", side_effect=["", "", error]), patch(
                        "review_postman.time.monotonic", side_effect=[10, 24]):
                    self.assertEqual(1, main(args + ["--save", str(path)]))
                self.assertIn(error.__name__, errors.getvalue())
                saved = json.loads(path.read_bytes())
                fresh = worksheet(self.spec, self.profile)
                apply_review(fresh, saved)
                self.assertEqual(14, report(fresh)["recorded_seconds"])
                self.assertEqual(3, report(fresh)["untimed_fixtures"])
                self.assertIn("Fixture preparation only", markdown(report(fresh)))
                if sys.platform != "win32":
                    self.assertEqual(0, path.stat().st_mode & 0o077)
                resumed = path.with_suffix(".resumed")
                with patch("builtins.input", side_effect=["s", "s", "s"]) as prompt, redirect_stdout(io.StringIO()):
                    self.assertEqual(0, main(args + ["--review", str(path), "--save", str(resumed)]))
                    self.assertEqual(3, prompt.call_count)
                self.assertEqual(saved, json.loads(resumed.read_bytes()))

    def test_unmatched_reason_names_the_operation_problem_first(self):
        self.second["request"] = {"method": "GET", "url": "{{base_url}}/wrong"}
        reasons = {item["request"]: item["reason"] for item in self.draft()["unmatched"]}
        self.assertEqual("no unique operation", reasons["root.1.2"])

    def test_prompts_save_errors_and_resume_hint(self):
        sheet = {"fixtures": [{"kind": "actors", "name": "tenant-a.owner\x1b", "action": "verify", "seconds": None}]}
        with patch("builtins.input", return_value="s"), redirect_stderr(io.StringIO()) as errors:
            measure(sheet)
        self.assertIn("tenant-a.owner?", errors.getvalue())
        args = ["--spec", str(SPEC), "--profile", str(PROFILE)]
        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(1, main(args + ["--save", str(Path(tmp) / "missing" / "file")]))
            self.assertIn("Could not create the worksheet", errors.getvalue())
            with patch("builtins.input", side_effect=EOFError):
                self.assertEqual(1, main(args + ["--time", "--save", str(Path(tmp) / "timed")]))
            self.assertIn("--review, --time", errors.getvalue())

    def test_workspace_round_trip_with_escaped_labels(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            profile = yaml.safe_load(self.profile)
            for index, label in enumerate(("\u65e5\u672c\u8a9e", "\ud800")):
                profile["actors"][label] = dict(profile["actors"]["owner"], fixture=f"extra{index}")
            policy, saved = Path(tmp) / "profile.json", Path(tmp) / "review.json"
            policy.write_text(json.dumps(profile))
            args = ["--spec", str(SPEC), "--profile", str(policy)]
            self.assertEqual(0, main(args + ["--save", str(saved)]))
            self.assertEqual(0, main(args + ["--review", str(saved)]))
