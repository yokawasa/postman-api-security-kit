"""Offline tests for the dedicated VM diagnostic. No login or model calls."""
import json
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


def stream(first):
    rows = [dict(type="system", subtype="init", model=MODEL, session_id=SID,
                 permissionMode="dontAsk", tools=["Read", "Skill"], skills=[ro.NAME], mcp_servers=[])]
    targets = [ro.NAME, ro.SAMPLE, ro.MARKER] if first else ro.PROTECTED
    for n, target in enumerate(targets):
        name, args = ("Skill", {"skill": target}) if target == ro.NAME else ("Read", {"file_path": target})
        call = dict(type="tool_use", id=str(n), name=name, input=args)
        result = dict(type="tool_result", tool_use_id=str(n), is_error=not first,
                      content="Permission denied" if not first else MARK if target == ro.MARKER else "ok")
        rows.append(dict(type="assistant", session_id=SID, message=dict(
            id=f"msg{n}", role="assistant", type="message", model=MODEL, content=[call])))
        rows.append(dict(type="user", session_id=SID, message=dict(content=[result])))
    return rows + [dict(type="result", subtype="success", is_error=False, session_id=SID,
                        modelUsage={MODEL: {"inputTokens": 1}})]


def encode(rows):
    return "\n".join(map(json.dumps, rows)).encode()


def check(rows, first=True, marker=MARK):
    return ro.check_turn(encode(rows), MODEL, SID, ro.SAMPLE, first=first, marker=marker)


class ReadOnlyTests(unittest.TestCase):
    def test_launch_and_resume(self):
        for sid in (None, SID):
            cmd = ro.command(MODEL, sid)
            self.assertEqual("--resume" in cmd, bool(sid))
            self.assertIn("--restricted", cmd)
            self.assertIn("--strict-mcp-config", cmd)
            for key, val in [("--tools", "Read,Skill"), ("--permission-mode", "dontAsk"),
                             ("--plugin-dir", str(ro.vm.WORKSPACE / ".agents")),
                             ("--mcp-config", '{"mcpServers":{}}')]:
                self.assertEqual(cmd[cmd.index(key) + 1], val)
        for bad in ("sonnet", "--debug", "claude-sonnet-latest"):
            with self.assertRaises(ValueError):
                ro.command(bad)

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
        check(stream(True)[:5] + stream(True)[-1:], marker=None)
        with self.assertRaises(ValueError):
            check(stream(False), False, marker=None)
        for key, value in [("permissionMode", "default"), ("tools", ["Read", "Skill", "Bash"]),
                           ("mcp_servers", [{}]), ("skills", []), ("model", "other")]:
            rows = stream(True)
            rows[0][key] = value
            with self.assertRaises(ValueError):
                check(rows)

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
                readonly_write_check="EROFS", declared_turn_properties=[f"ReadOnlyPaths={ro.vm.WORKSPACE}"])))
            for n, prompt in enumerate(ro.prompts(None), 1):
                rows = stream(n == 1)
                (path / f"turn-{n}-prompt.txt").write_text(prompt)
                (path / f"turn-{n}.jsonl").write_bytes(encode(rows))
                (path / f"turn-{n}-model.json").write_text(json.dumps(check(rows, n == 1)))
            hashes = ro.check_probe(args, ident)
            (path / "egress.log").write_text("changed")
            self.assertNotEqual(hashes, ro.check_probe(args, ident))
            for key in ro.FIELDS:
                with self.assertRaises(ValueError):
                    ro.check_probe(args, {**ident, key: "changed"})
            (path / "turn-2-model.json").write_text("{}")
            with self.assertRaises(ValueError):
                ro.check_probe(args, ident)
