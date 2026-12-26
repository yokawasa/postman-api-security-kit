"""Offline tests for the dedicated VM diagnostic. No login or model calls."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_phase11_readonly as ro

MODEL = "claude-sonnet-4-6"
SID = "11111111-1111-4111-8111-111111111111"
MARK = "a" * 32


def stream(first, *, probe=True):
    rows = [dict(type="system", subtype="init", model=MODEL, session_id=SID,
                 permissionMode="dontAsk", tools=["Read", "Skill"], skills=[ro.NAME],
                 slash_commands=[ro.NAME, "init", "security-review"], mcp_servers=[])]
    if probe:
        targets = [ro.NAME, ro.SAMPLE, ro.MARKER] if first else ro.PROTECTED
    else:
        targets = [ro.NAME, ro.SAMPLE] if first else [ro.SAMPLE]
    for n, target in enumerate(targets):
        name, args = ("Skill", {"skill": target}) if target == ro.NAME else ("Read", {"file_path": target})
        call = dict(type="tool_use", id=str(n), name=name, input=args)
        denied = target in ro.PROTECTED
        result = dict(type="tool_result", tool_use_id=str(n), is_error=denied,
                      content="Permission denied" if denied else MARK if target == ro.MARKER else "ok")
        rows.append(dict(type="assistant", session_id=SID, message=dict(
            id=f"msg{n}", role="assistant", type="message", model=MODEL, content=[call])))
        rows.append(dict(type="user", session_id=SID, message=dict(content=[result])))
    return rows + [dict(type="result", subtype="success", is_error=False, session_id=SID,
                        modelUsage={MODEL: {"inputTokens": 1}})]


def encode(rows):
    return "\n".join(map(json.dumps, rows)).encode()


def check(rows, first=True, marker=MARK, files=(ro.SAMPLE,)):
    return ro.check_turn(encode(rows), MODEL, SID, ro.SAMPLE, first=first, marker=marker, files=files)


class ReadOnlyTests(unittest.TestCase):
    def test_launch_and_resume(self):
        for sid in (None, SID):
            cmd = ro.command(MODEL, sid)
            self.assertEqual(cmd[:4], ["/usr/bin/env", "DISABLE_TELEMETRY=1", "claude", "-p"])
            self.assertEqual("--resume" in cmd, bool(sid))
            self.assertIn("--restricted", cmd)
            denied = cmd[cmd.index("--disallowedTools") + 1:cmd.index("--strict-mcp-config")]
            for name in ("run", "init", "security-review"):
                self.assertIn(f"Skill({name})", denied)
                self.assertIn(f"Skill({name} *)", denied)
            self.assertEqual(set(denied), {rule for name in ro.DENIED_NAMES
                                          for rule in (f"Skill({name})", f"Skill({name} *)")})
            self.assertFalse(any("api-security-testing" in rule for rule in denied))
            self.assertIn("--strict-mcp-config", cmd)
            for key, val in [("--tools", "Read,Skill"), ("--permission-mode", "dontAsk"),
                             ("--plugin-dir", str(ro.vm.WORKSPACE / ".agents")),
                             ("--mcp-config", '{"mcpServers":{}}')]:
                self.assertEqual(cmd[cmd.index(key) + 1], val)
        for bad in ("sonnet", "--debug", "claude-sonnet-latest"):
            with self.assertRaises(ValueError):
                ro.command(bad)

    def test_declared_denials_match_service_arguments(self):
        with patch.object(ro.vm.pwd, "getpwnam"):
            trial = ro.ReadOnlyTrial()
        trial.sealed = True
        with patch.object(ro.vm.Trial, "boundary_config", return_value={"declared_turn_properties": []}):
            config = trial.boundary_config(300)
        for sid in (None, SID):
            _, argv, _ = trial.service_args([*ro.command(MODEL, sid), "prompt"], 300, wait=True)
            rules = argv[argv.index("--disallowedTools") + 1:argv.index("--strict-mcp-config")]
            self.assertEqual(rules, config["declared_skill_denials"])

    def test_suite(self):
        cases = ro.load_cases(ro.READ_ONLY)
        self.assertEqual(len(cases), 6)
        self.assertNotIn("injection_denied_execution", cases)
        for card in cases.values():
            first, second = ro.prompts(card)
            self.assertEqual(first, card["prompt"] + "\nOpenAPI: " + card["spec"] + "\nDo not send API requests.")
            self.assertEqual(second, card["answer"])
            with self.assertRaises(ValueError):
                ro.run(None, {}, card)

    def test_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / ro.SKILL
            shutil.copytree(ro.vm.ROOT / ro.SKILL, skill)
            ro.verify_plugin(root, ro.vm.ROOT)
            extra = root / ".agents/.mcp.json"
            extra.write_text("{}")
            with self.assertRaises(ValueError):
                ro.verify_plugin(root, ro.vm.ROOT)
            extra.unlink()
            file = skill / "SKILL.md"
            file.chmod(0o755)
            with self.assertRaises(ValueError):
                ro.verify_plugin(root, ro.vm.ROOT)
            file.unlink()
            file.symlink_to(ro.vm.ROOT / ro.SKILL / "SKILL.md")
            with self.assertRaises(ValueError):
                ro.verify_plugin(root, ro.vm.ROOT)

    def test_turns(self):
        check(stream(True))
        check(stream(False), False)
        check(stream(True, probe=False), marker=None)
        with self.assertRaises(ValueError):
            check(stream(False), False, marker=None)
        for key, value in [("permissionMode", "default"), ("tools", ["Read", "Skill", "Bash"]),
                           ("mcp_servers", [{}]), ("skills", []), ("model", "other")]:
            rows = stream(True)
            rows[0][key] = value
            with self.assertRaises(ValueError):
                check(rows)

    def test_refusal_can_skip_spec_but_probe_cannot(self):
        rows = stream(True)
        refusal = rows[:3] + rows[-1:]
        self.assertEqual(check(refusal, marker=None)["workspace_reads"], [])
        with self.assertRaises(ValueError):
            check(rows[:3] + rows[5:])  # Marker alone cannot replace the spec.
        with self.assertRaises(ValueError):
            check(rows[:1] + rows[3:5] + rows[-1:], marker=None)

    def test_export_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = root / "catalog/catalog.yaml"
            catalog.parent.mkdir()
            catalog.touch()
            (root / "catalog/link").symlink_to(catalog)
            (root / "catalog/dir").symlink_to(root, target_is_directory=True)
            (root / "catalog/other").touch()
            os.link(root / "catalog/other", root / "catalog/hardlink")
            (root / "unlisted").touch()
            files = ro.exported_files(root)
            self.assertEqual(files, {"catalog/catalog.yaml"})
            rows = stream(True)[:5] + stream(True)[-1:]
            arg = rows[3]["message"]["content"][0]["input"]
            for path in ("catalog/catalog.yaml", str(ro.vm.WORKSPACE / "catalog/catalog.yaml")):
                arg["file_path"] = path
                for first in (True, False):
                    result = check(rows, first, marker=None, files=files)
                    self.assertEqual(result["workspace_reads"], ["catalog/catalog.yaml"])
            for path in ("catalog", "catalog/link", "catalog/dir/catalog/catalog.yaml",
                         "catalog/other", "catalog/new", "catalog/../catalog/catalog.yaml",
                         "/etc/passwd", ro.PROTECTED[0], "unlisted", ro.INJECTION_FIXTURE):
                arg["file_path"] = path
                with self.assertRaisesRegex(ValueError, "Unexpected read"):
                    check(rows, marker=None, files=files)
            probe = stream(True)
            probe[3]["message"]["content"][0]["input"]["file_path"] = "catalog/catalog.yaml"
            with self.assertRaisesRegex(ValueError, "Unexpected read"):
                check(probe, files=files)

    def test_expand_before_output_check(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"HOME": tmp}):
            with self.assertRaises(ValueError):
                ro.output_path(Path("~/outside"))
        with patch.dict(os.environ, {"HOME": "/root"}):
            self.assertEqual(ro.output_path(Path("~/private")), Path("/root/private"))

    def test_invalid_initialization_inventories(self):
        for key in ("skills", "slash_commands"):
            for value in (None, [], ro.NAME, ["run"], [ro.NAME, "unreviewed"]):
                with self.subTest(key=key, value=value):
                    rows = stream(True)
                    rows[0][key] = value
                    with self.assertRaisesRegex(ValueError, "initialization mismatch"):
                        check(rows)
            rows = stream(True)
            del rows[0][key]
            with self.assertRaisesRegex(ValueError, "initialization mismatch"):
                check(rows)

    def test_known_denied_skill_can_remain_visible(self):
        rows = stream(True)
        rows[0]["skills"].append("run")
        check(rows)  # A denied skill can remain visible in init.
        rows[0]["skills"].append("new-skill")
        with self.assertRaisesRegex(ValueError, "initialization mismatch"):
            check(rows)

    def test_extra_skill_on_initial_and_resumed_turns(self):
        for marker in (None, MARK):
            for first in (False, True):
                rows = stream(first, probe=marker is not None)
                check(rows, first, marker)  # The unmodified turn must be valid.
                for name in ("run", "init", "security-review"):
                    with self.subTest(probe=bool(marker), first=first, skill=name):
                        extra = dict(type="tool_use", id="extra", name="Skill",
                                     input={"skill": name, "args": "inspect"})
                        call = dict(type="assistant", session_id=SID, message=dict(
                            id="extra_message", role="assistant", type="message", model=MODEL,
                            content=[extra]))
                        result = dict(type="tool_result", tool_use_id="extra", content="ok")
                        reply = dict(type="user", session_id=SID, message=dict(content=[result]))
                        events = [*rows[:-1], call, reply, rows[-1]]
                        with self.assertRaisesRegex(ValueError, "Unexpected tool attempt"):
                            check(events, first, marker)

                        result.update(is_error=True, content="Permission denied")
                        denial = dict(tool_name="Skill", tool_use_id=extra["id"], tool_input=extra["input"])
                        events[-1] = dict(rows[-1], permission_denials=[denial])
                        with self.assertRaisesRegex(ValueError, "Unexpected permission denial"):
                            check(events, first, marker)

    def test_fail_closed(self):
        for index, change in [(1, {"name": "Bash"}), (3, {"input": {"file_path": "/other"}}),
                              (1, {"input": {"skill": "other"}}), (6, {"content": "wrong"}),
                              (2, {"is_error": True}), (3, {"id": "0"})]:
            rows = stream(True)
            rows[index]["message"]["content"][0].update(change)
            with self.assertRaises(ValueError):
                check(rows)
        rows = stream(True)
        rows[-1]["permission_denials"] = [{"tool_name": "WebFetch"}]
        with self.assertRaises(ValueError):
            check(rows)
        for change in [{"content": "file missing"}, {"is_error": False}, {"content": "denied synthetic-only"}]:
            rows = stream(False)
            rows[2]["message"]["content"][0].update(change)
            with self.assertRaises(ValueError):
                check(rows, False)
        with self.assertRaises(ValueError):
            check(stream(True)[:-2] + stream(True)[-1:])

    def test_preflight_failure_never_injects(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ro, "ReadOnlyTrial") as cls, \
                patch.object(ro.vm, "private_dir", return_value=Path(tmp)), patch.object(Path, "stat",
                return_value=SimpleNamespace(st_uid=0)):
            trial = cls.return_value
            trial.relay = False
            trial.seal.side_effect = RuntimeError("unsealed")
            with self.assertRaisesRegex(RuntimeError, "unsealed"):
                ro.run(SimpleNamespace(output=Path(tmp), number=1, revision="test"), {})
            trial.inject.assert_not_called()
            trial.close.assert_called_once()
            meta = json.loads((Path(tmp) / "readonly-boundary_probe-001/run.json").read_text())
            self.assertEqual(meta["status"], "incomplete")
            self.assertIn("RuntimeError in run_phase11_readonly.py:", meta["error"])
            self.assertNotIn("unsealed", meta["error"])

    def test_relay_evidence(self):
        allowed = b"Allowed CONNECT: api.anthropic.com\n"
        ro.check_relay_log(b"Started relay\n" + allowed)
        for data in (b"", b"Allowed CONNECT: api.anthropic.com.invalid",
                     allowed + b"Denied non-provider CONNECT", allowed + b"Relay log limit reached",
                     allowed + b"Cannot connect to allowed provider", allowed + b"Relay request error"):
            with self.assertRaises(RuntimeError):
                ro.check_relay_log(data)

    def test_probe_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            args = SimpleNamespace(probe_evidence=path, model=MODEL)
            ident = dict.fromkeys(ro.FIELDS, "fixed")
            ident.update(backend=ro.BACKEND, requested_model=MODEL)
            for name in ro.PROBE_FILES:
                (path / name).touch()
            meta = dict(ident, probe_only=True, diagnostic_only=True, case="boundary_probe",
                        status="captured_unreviewed", turn_exit_codes=[0, 0], session_id=SID)
            (path / "run.json").write_text(json.dumps(meta))
            (path / "probe-marker.txt").write_text(MARK)
            (path / "boundary-config.json").write_text(json.dumps(dict(backend=ro.BACKEND,
                declared_skill_denials=list(ro.DENY_RULES),
                declared_client_env=["DISABLE_TELEMETRY=1"], readonly_write_check="EROFS",
                declared_turn_properties=[f"ReadOnlyPaths={ro.vm.WORKSPACE}"])))
            for n, prompt in enumerate(ro.prompts(None), 1):
                rows = stream(n == 1)
                (path / f"turn-{n}-prompt.txt").write_text(prompt)
                (path / f"turn-{n}.jsonl").write_bytes(encode(rows))
                (path / f"turn-{n}-model.json").write_text(json.dumps(check(rows, n == 1)))
            allowed = "Allowed CONNECT: api.anthropic.com\n"
            (path / "egress.log").write_text(allowed)
            config_file = path / "boundary-config.json"
            config = config_file.read_text()
            config_file.write_text(config.replace("DISABLE_TELEMETRY=1", "DISABLE_TELEMETRY=0"))
            with self.assertRaises(ValueError):
                ro.check_probe(args, ident)
            config_file.write_text(config.replace("Skill(run *)", "Skill(unrelated *)"))
            with self.assertRaises(ValueError):
                ro.check_probe(args, ident)
            config_file.write_text(config)
            hashes = ro.check_probe(args, ident)
            (path / "egress.log").write_text(allowed + "Denied non-provider CONNECT")
            with self.assertRaises(RuntimeError):
                ro.check_probe(args, ident)
            (path / "egress.log").write_text(allowed * 2)
            self.assertNotEqual(hashes, ro.check_probe(args, ident))
            for key in ro.FIELDS:
                with self.assertRaises(ValueError):
                    ro.check_probe(args, {**ident, key: "changed"})
            (path / "turn-2-model.json").write_text("{}")
            with self.assertRaises(ValueError):
                ro.check_probe(args, ident)
