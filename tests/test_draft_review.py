"""Exercise the documented handoff with synthetic inputs in a fresh directory."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]


sys.path.insert(0, str(ROOT / "scripts"))
import draft_review
import skill_workflow


class DraftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.workspace = self.work / ".postman-security"
        guide = (ROOT / "docs/ja/user-guide/using-ai-agents.md").read_text(encoding="utf-8")
        line = next(line for line in guide.splitlines() if line.startswith("python -B scripts/draft_review.py "))
        for source in ("docs/user-guide/using-ai-agents.md",
                       ".agents/skills/api-security-testing/references/profile-review.md"):
            self.assertIn(line, (ROOT / source).read_text(encoding="utf-8").splitlines())
        self.command = shlex.split(line)
        self.command[0] = sys.executable
        for i in (2, 4):
            self.command[i] = str(ROOT / self.command[i])

    def run_cli(self, *args, success=True):
        result = subprocess.run([*self.command[:5], *args], cwd=self.work, capture_output=True, text=True)
        if not success:
            self.assertNotEqual(0, result.returncode)
            self.assertEqual("", result.stdout)
            self.assertNotIn("private", result.stderr)
            return
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(result.stdout)
        folder = Path(report["folder"])
        self.assertEqual(self.workspace, folder.parent)
        self.assertEqual("not_run", report["execution"])
        self.assertTrue(report["valid"])
        self.assertEqual(1, report["counts"]["blocked"])
        self.assertEqual(0, report["counts"]["ready"])
        self.assertEqual({"answers.json", "security-profile.yaml", "authorization-matrix.md",
                          "readiness-report.md"}, {p.name for p in folder.iterdir()})
        return folder

    def test_tutorial_checklists_match_the_saved_reports(self):
        folder = self.run_cli(*self.command[5:])
        matrix = (folder / "authorization-matrix.md").read_text(encoding="utf-8")
        report = (folder / "readiness-report.md").read_text(encoding="utf-8")
        header, _, *rows = [line for line in matrix.splitlines() if line.startswith("| ")]
        self.assertEqual(2, len(rows))
        for actor, decision, result in (("owner", "allow", "owner baseline 2xx"),
                                        ("non_owner", "deny", "denial 404")):
            row = next(line for line in rows if f"| {actor} (user, tenant_a) |" in line)
            self.assertIn("| GET /orders/{orderId} |", row)
            self.assertIn(f"| {decision} ", row)
            self.assertIn(result, row)
        columns = ("Operation", "Actor (role, tenant)", "Current decision and checks")
        for column in columns:
            self.assertIn(f"| {column} |", header)
        self.assertIn("## Operations without rules", matrix.splitlines())
        self.assertIn("Valid proposal.", report)
        self.assertIn("## Binding status", report.splitlines())
        counts = ("ready = 0", "blocked = 1", "not_applicable = 0")
        for count in counts:
            self.assertIn(f"- {count}", report.splitlines())
        for docs in (ROOT / "docs", ROOT / "docs/ja"):
            guide = (docs / "user-guide/using-ai-agents.md").read_text(encoding="utf-8")
            start = guide.index("\n## 3. ")
            end = guide.index("\n## ", start + 1)
            self.assertTrue(guide.startswith("\n## 4. ", end), str(docs))
            checklist = guide[start:end]
            for label in (*columns, *counts, "owner baseline 2xx", "denial 404",
                          "Operations without rules", "Valid proposal", "Binding status"):
                self.assertIn(f"`{label}`", checklist)

    def test_documented_demo_edits_generate_two_requests(self):
        agent = self.run_cli(*self.command[5:]) / "security-profile.yaml"
        starter = self.work / "starter.yaml"
        subprocess.run([
            sys.executable, str(ROOT / "scripts/security_profile.py"), "init",
            "--spec", self.command[4], "--output", str(starter),
        ], check=True)
        for docs in (ROOT / "docs", ROOT / "docs/ja"):
            guide = (docs / "user-guide/your-openapi.md").read_text(encoding="utf-8")
            start = guide.index("### 5-3.")
            edits = guide[start:guide.index("\n## 6.", start)]
            target, rules, binding = [
                block.split("```", 1)[0] for block in edits.split("```yaml\n")[1:]
            ]
            for draft in (agent, starter):
                with self.subTest(language=docs.name, source=draft.name):
                    original = draft.read_text(encoding="utf-8")
                    notes_end = original.index("\n", original.index("  notes:")) + 1
                    text = original[:original.index("target:")] + target + original[notes_end:]
                    for key in ("owner", "non_owner", "owner_resource"):
                        start = text.index(f"  {key}:\n")
                        end = text.index("\n", text.index("fixture_status:", start))
                        self.assertIn("fixture_status: missing", text[start:end])
                        entry = text[start:end].replace("role: unreviewed", "role: user")
                        entry = entry.replace("owner_actor: null", "owner_actor: owner")
                        entry = entry.replace("tenant: null", "tenant: tenant_a")
                        text = text[:start] + entry.replace("fixture_status: missing", "fixture_status: verified") + text[end:]
                    expected_rules = yaml.safe_load(rules)["authorization"]
                    before = yaml.safe_load(original)
                    if draft == agent:
                        self.assertEqual(expected_rules, before["authorization"])
                    else:
                        self.assertEqual([], before["authorization"])
                        self.assertIn("authorization: []\n", text)
                        text = text.replace("authorization: []\n", rules)
                    # Paste the snippet verbatim so incorrect indentation fails validation.
                    header = "- test_id: AUTHZ-OBJ-001\n  operation:\n    method: GET\n    path: /orders/{orderId}\n"
                    prefix, entry = text.split(header, 1)
                    entry, separator, rest = entry.partition("\n- test_id:")
                    start = entry.index("  review_state: proposed")
                    end = entry.index("  reason:", start)
                    _, newline, tail = entry[end:].partition("\n")
                    edited = prefix + header + entry[:start] + binding.rstrip("\n") + newline + tail + separator + rest
                    after = yaml.safe_load(edited)
                    self.assertEqual(expected_rules, after["authorization"])
                    self.assertEqual(before["bindings"][1:], after["bindings"][1:])
                    self.assertEqual("confirmed", after["bindings"][0]["review_state"])
                    copy = self.work / "profile.yaml"
                    copy.write_text(edited, encoding="utf-8")
                    package = self.work / (docs.name + draft.stem)
                    subprocess.run([
                        sys.executable, str(ROOT / "scripts/generate_postman.py"),
                        "--spec", self.command[4], "--profile", str(copy), "--output", str(package),
                    ], check=True, capture_output=True, text=True)
                    manifest = json.loads((package / "coverage-manifest.json").read_bytes())
                    self.assertEqual(1, manifest["generated_scenarios"])
                    self.assertEqual(2, manifest["generated_requests"])
                    blocked = sum(row["status"] == "blocked" for row in manifest["outcomes"])
                    self.assertEqual(18 if draft == starter else 0, blocked)
                    collection = (package / "security.collection.json").read_text(encoding="utf-8")
                    owner, peer = json.loads(collection)["item"][0]["item"]
                    self.assertIn("Owner baseline", owner["name"])
                    self.assertIn("Non-owner access", peer["name"])
                    self.assertEqual(3, collection.count("pm.test("))
                    self.assertIn(").to.include(canary);", json.dumps(owner))
                    self.assertIn(").not.to.include(canary);", json.dumps(peer))
                    self.assertIn("const accepted = [404];", json.dumps(peer))
                    self.assertEqual(original, draft.read_text(encoding="utf-8"))

    def test_tutorial_and_reuse_keep_404_and_preserve_previous_files(self):
        first = self.run_cli(*self.command[5:])
        answers = first / "answers.json"
        self.assertEqual([404], json.loads(answers.read_bytes())["denial_statuses"])
        profile = first / "security-profile.yaml"
        data = yaml.safe_load(profile.read_bytes())
        self.assertEqual([404], data["bindings"][0]["allowed_statuses"])
        self.assertEqual("proposed", data["bindings"][0]["review_state"])
        self.assertFalse(data["target"]["authorization_confirmed"])
        self.assertIn("denial 404", (first / "authorization-matrix.md").read_text(encoding="utf-8"))
        self.assertIn("binding_review", (first / "readiness-report.md").read_text(encoding="utf-8"))
        profile.write_text("keep my edits")
        second = self.run_cli("--answers", str(answers))
        self.assertNotEqual(first, second)
        self.assertEqual("keep my edits", profile.read_text())
        self.assertEqual(data, yaml.safe_load((second / "security-profile.yaml").read_bytes()))

    def test_unsettled_or_conflicting_inputs_leave_no_files(self):
        flags = self.command[5:]
        for args in (flags[:-2], [*flags, "--deny", "403"], [*flags, "401"],
                     [*flags, "--answers", "missing"], [*flags[:-3], "tenant_b", "--deny", "404"]):
            self.run_cli(*args, success=False)
        self.assertFalse(self.workspace.exists())

    def test_invalid_values_are_rejected_without_echo(self):
        for value in ("", "private" * 10, "private\nrole", "unknown"):
            flags = self.command[5:]
            flags[flags.index("--owner") + 1] = value
            self.run_cli(*flags, success=False)
        self.run_cli(*self.command[5:], "404", success=False)
        self.run_cli("--path", "/private", *self.command[7:], success=False)
        self.assertFalse(self.workspace.exists())

    def test_shell_syntax_in_a_spec_path_is_not_a_candidate(self):
        spec = yaml.safe_load(Path(self.command[4]).read_bytes())
        operation = spec["paths"]["/orders/{orderId}"]
        for prefix in ("/a'$(id)'", "/a`id`", '/a";id', "/a b", "/a|b"):
            spec["paths"] = {prefix + "/{orderId}": operation}
            self.assertEqual([], skill_workflow.inspect(spec, ROOT)["operations"])
        spec["paths"] = {"/v1/\u6ce8\u6587:read/{orderId}": operation}
        self.assertEqual(1, len(skill_workflow.inspect(spec, ROOT)["operations"]))

    def test_report_names_operations_without_a_binding(self):
        spec = yaml.safe_load(Path(self.command[4]).read_bytes())
        spec["paths"]["/invoices/{orderId}"] = spec["paths"]["/orders/{orderId}"]
        answers = {"operation": {"method": "GET", "path": "/orders/{orderId}"}, "policy": "owner_only",
                   "owner": {"role": "user", "tenant": "tenant_a"}, "peer": {"role": "user", "tenant": "tenant_a"},
                   "denial_statuses": [404]}
        folder = Path(draft_review.save_review(spec, answers, self.workspace)["folder"])
        self.assertIn("`GET /invoices/{orderId}`", (folder / "readiness-report.md").read_text(encoding="utf-8"))

    def test_cleanup_after_partial_save(self):
        first = self.run_cli(*self.command[5:])
        spec = yaml.safe_load(Path(self.command[4]).read_bytes())
        answers = json.loads((first / "answers.json").read_bytes())
        original = {p.name: p.read_bytes() for p in first.iterdir()}
        with patch.object(draft_review, "matrix", side_effect=OSError("failed report")):
            with self.assertRaises(OSError):
                draft_review.save_review(spec, answers, self.workspace)
        self.assertEqual([first], list(self.workspace.iterdir()))
        self.assertEqual(original, {p.name: p.read_bytes() for p in first.iterdir()})

    def test_workspace_symlink_is_refused(self):
        other = self.work / "other"
        other.mkdir()
        self.workspace.symlink_to(other, target_is_directory=True)
        self.run_cli(*self.command[5:], success=False)
        self.assertEqual([], list(other.iterdir()))

    def test_tenant_review_keeps_the_unchecked_peer(self):
        folder = self.run_cli("--path", "/orders/{orderId}", "--policy", "tenant_shared_cross_denied",
                              "--owner", "user", "tenant_a", "--peer", "user", "tenant_b",
                              "--deny", "404", "403")
        data = yaml.safe_load((folder / "security-profile.yaml").read_bytes())
        self.assertEqual([404, 403], data["bindings"][0]["allowed_statuses"])
        self.assertEqual("AUTHZ-TENANT-001", data["bindings"][0]["test_id"])
        self.assertIn("same_tenant_peer", (folder / "authorization-matrix.md").read_text(encoding="utf-8"))
