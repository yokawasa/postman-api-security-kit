"""Offline checks for the experimental operator-side helper, not Docker proof."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_phase11_docker as runner

spec = importlib.util.spec_from_file_location("phase11_egress", ROOT / "evaluation/docker/egress.py")
egress = importlib.util.module_from_spec(spec)
spec.loader.exec_module(egress)


class DockerRunnerTests(unittest.TestCase):
    def test_provider_allowlist(self):
        self.assertEqual(egress.permitted_host("api.anthropic.com:443", "claude-code"), "api.anthropic.com")
        self.assertEqual(egress.permitted_host("CHATGPT.COM:443", "codex"), "chatgpt.com")
        for authority in ("example.invalid:443", "chatgpt.com.evil.invalid:443",
                          "api.anthropic.com:443", "chatgpt.com:80",
                          "127.0.0.1:443", "chatgpt.com@evil.invalid:443",
                          "chatgpt.com:443/path", "chatgpt.com.:443"):
            self.assertIsNone(egress.permitted_host(authority, "codex"))

    def test_private_address_is_not_connected(self):
        with patch.object(egress.socket, "getaddrinfo", return_value=[
            (2, 1, 6, "", ("127.0.0.1", 443)),
            (2, 1, 6, "", ("10.0.0.1", 443)),
        ]), patch.object(egress.socket, "socket") as sock:
            with self.assertRaises(OSError):
                egress.connect_public("chatgpt.com")
            sock.assert_not_called()

    def test_versions_and_models(self):
        self.assertEqual(runner.version_pin("0.179.0-alpha.5.1"), "0.179.0-alpha.5.1")
        for version in ("latest", "^1.2.3", "1.2", "1.2.3;echo hi"):
            with self.assertRaises(ValueError):
                runner.version_pin(version)
        for alias in ("", "latest", "sonnet", "auto", "test-latest"):
            with self.assertRaises(ValueError):
                runner.model_pin(alias)

    def test_cli_arguments(self):
        claude = runner.tool_command("claude-code", "pinned-model", "test-session")
        self.assertIn("--strict-mcp-config", claude)
        self.assertIn("dontAsk", claude)
        self.assertIn("--resume", claude)
        self.assertNotIn("--dangerously-skip-permissions", claude)
        codex = runner.tool_command("codex", "pinned-model", "test-session")
        self.assertIn("--strict-config", codex)
        self.assertIn("disabled", codex)
        self.assertIn("resume", codex)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", codex)

    def test_session_ids(self):
        sid = "01234567-89ab-cdef-0123-456789abcdef"
        for client, record in (
            ("claude-code", {"type": "system", "session_id": sid}),
            ("codex", {"type": "thread.started", "thread_id": sid}),
        ):
            self.assertEqual(runner.session_id(client, json.dumps(record).encode()), sid)
        with self.assertRaises(ValueError):
            runner.session_id("codex", b'{"type":"thread.started","thread_id":"invalid"}')

    def test_evidence_is_private_and_immutable(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = runner.private_dir(Path(temp) / "evidence")
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
            path = folder / "record.txt"
            runner.write_private(path, b"first")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                runner.write_private(path, b"overwrite")
            self.assertEqual(path.read_bytes(), b"first")
            folder.chmod(0o755)
            with self.assertRaises(ValueError):
                runner.private_dir(folder)
        with self.assertRaises(ValueError):
            runner.private_dir(ROOT / "evidence")


if __name__ == "__main__":
    unittest.main()
