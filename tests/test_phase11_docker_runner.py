"""Offline checks for the experimental operator-side helper, not Docker proof."""
import argparse
from contextlib import redirect_stderr
import io
import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import threading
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

    def test_public_address_is_connected_once_by_address(self):
        # No actual DNS lookup or network connection is made.
        address = ("1.1.1.1", 443)
        with patch.object(egress.socket, "getaddrinfo", return_value=[
            (2, 1, 6, "", ("127.0.0.1", 443)),
            (2, 1, 6, "", address),
        ]) as resolve, patch.object(egress.socket, "socket") as sock:
            self.assertIs(egress.connect_public("chatgpt.com"), sock.return_value)
            resolve.assert_called_once_with("chatgpt.com", 443, type=egress.socket.SOCK_STREAM)
            sock.return_value.connect.assert_called_once_with(address)

    def test_relay_log_budget_has_explicit_truncation_marker(self):
        log = io.StringIO()
        with patch.object(egress, "EVENT_LIMIT", 1), patch.object(egress, "event_count", 0), redirect_stderr(log):
            self.assertTrue(egress.log_event("allowed"))
            self.assertFalse(egress.log_event("suppressed"))
            self.assertFalse(egress.log_event("suppressed again"))
        self.assertEqual(log.getvalue().splitlines(), ["allowed", "Relay log limit reached; evidence incomplete"])

    def test_relay_refuses_new_request_when_concurrency_limit_reached(self):
        server = egress.LimitedRelayServer.__new__(egress.LimitedRelayServer)
        server.slots = threading.BoundedSemaphore(1)
        server.slots.acquire()
        with patch.object(server, "shutdown_request") as close:
            server.process_request("synthetic-request", "synthetic-address")
            close.assert_called_once_with("synthetic-request")

    def test_base_digest_pin(self):
        base = "node@sha256:" + "a" * 64
        self.assertEqual(runner.pinned_base_image(base), base)
        for invalid in ("node:22", "node@sha256:1234", "node@sha256:" + "x" * 64):
            with self.assertRaises(ValueError):
                runner.pinned_base_image(invalid)

    def test_bounded_output_and_input(self):
        data = b"x" * (256 * 1024)
        result = runner.bounded_command(
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read()); sys.stderr.write('ok')"],
            input_bytes=data, limit=len(data) + 2)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, data)
        self.assertEqual(result.stderr, b"ok")

        result = runner.bounded_command(
            [sys.executable, "-c", "import sys; sys.stdout.write('x'*65536); sys.stderr.write('y'*65536)"],
            limit=1234)
        self.assertEqual(result.returncode, 125)
        self.assertEqual(len(result.stdout) + len(result.stderr), 1234)

    def test_bounded_timeout(self):
        result = runner.bounded_command(
            [sys.executable, "-c", "import time; print('started', flush=True); time.sleep(60)"],
            timeout=0.5, limit=1024)
        self.assertEqual(result.returncode, 124)
        self.assertLessEqual(len(result.stdout) + len(result.stderr), 1024)

    def test_credential_transfer_never_mounts_volume_in_agent(self):
        sentinel = b"synthetic-credential"
        with patch.object(runner, "bounded_docker", side_effect=[
            subprocess.CompletedProcess([], 0, sentinel, b""),
            subprocess.CompletedProcess([], 0, b"", b""),
        ]) as invoke, patch.object(runner.subprocess, "run"):
            self.assertEqual(runner.inject_credential("agent", "codex", "image-id", "nonce"), "codex")
        helper, agent = invoke.call_args_list
        self.assertIn("--network", helper.args)
        self.assertIn("none", helper.args)
        self.assertIn("type=volume,source=phase11-codex-auth,target=/auth,readonly", helper.args)
        self.assertIn("--log-driver=none", helper.args)
        self.assertEqual(agent.args[:3], ("exec", "-i", "agent"))
        self.assertNotIn("--mount", agent.args)
        self.assertEqual(agent.kwargs["input_bytes"], sentinel)
        self.assertNotIn(sentinel.decode(), str(agent.args))

    def test_credential_preflight_has_no_volume_or_network_and_fails_closed(self):
        with patch.object(runner, "bounded_docker", return_value=
                          subprocess.CompletedProcess([], 1, b"", b"namespace unavailable")) as invoke:
            with self.assertRaises(RuntimeError):
                runner.preflight("image-id")
        self.assertNotIn("--mount", invoke.call_args.args)
        self.assertIn("--read-only", invoke.call_args.args)
        self.assertIn("none", invoke.call_args.args)
        self.assertIn("bwrap", invoke.call_args.args)

    @staticmethod
    def identity():
        return dict(image_id="sha256:fake-image", client="codex", client_version="codex 1.2.3",
                    requested_model="pinned-model", revision=runner.BASELINE,
                    docker_engine="fixture-engine", runner_sha256="fixture-runner")

    def prepare_probe(self, directory):
        identity = self.identity()
        for name in runner.PROBE_FILES:
            content = (json.dumps({**identity, "probe_only": True, "case": "boundary_probe",
                                   "status": "captured_unreviewed", "turn_exit_codes": [0],
                                   "session_id": "01234567-89ab-cdef-0123-456789abcdef"}).encode()
                       if name == "run.json" else b"fixture")
            runner.write_private(directory / name, content)
        return identity

    def test_review_must_match_identity_and_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            identity = self.prepare_probe(directory)
            with self.assertRaises(ValueError):
                runner.verify_review(directory, identity)
            with self.assertRaises(ValueError):
                runner.review_probe(argparse.Namespace(probe_evidence=directory, confirm_reviewed=False))
            runner.review_probe(argparse.Namespace(probe_evidence=directory, confirm_reviewed=True))
            reviewed = runner.verify_review(directory, identity)
            self.assertEqual(reviewed["probe_directory"], str(directory.resolve()))
            for field in runner.IDENTITY_FIELDS:
                with self.subTest(field=field), self.assertRaises(ValueError):
                    runner.verify_review(directory, {**identity, field: "different"})
            (directory / "turn-1.jsonl").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                runner.verify_review(directory, identity)

    def test_incomplete_probe_cannot_be_reviewed(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            self.prepare_probe(directory)
            path = directory / "run.json"
            meta = json.loads(path.read_text())
            meta["status"] = "incomplete"
            path.write_text(json.dumps(meta))
            with self.assertRaises(ValueError):
                runner.review_probe(argparse.Namespace(probe_evidence=directory, confirm_reviewed=True))
            self.assertFalse((directory / "review.json").exists())

    def test_run_one_isolated_containers_and_capped_artifacts(self):
        for turn_code, artifact_code, expected in ((0, 0, True), (0, 125, False), (125, 0, False)):
            with self.subTest(turn_code=turn_code, artifact_code=artifact_code):
                with tempfile.TemporaryDirectory() as temp:
                    directory = Path(temp)
                    identity = self.identity()
                    args = argparse.Namespace(client="codex", model="pinned-model",
                                              revision=runner.BASELINE, timeout=1)
                    def export(_root, _revision, workspace):
                        workspace.mkdir()
                        (workspace / "fixture").write_text("synthetic")
                        return workspace
                    def bounded(*argv, **_kwargs):
                        return subprocess.CompletedProcess(argv, artifact_code if argv[0] == "exec" else 0,
                                                           b"fixture", b"")
                    events = b'{"type":"thread.started","thread_id":"01234567-89ab-cdef-0123-456789abcdef"}'
                    with patch.object(runner, "docker") as docker, \
                         patch.object(runner, "capture", return_value=identity["client_version"]), \
                         patch.object(runner, "export_workspace", side_effect=export), \
                         patch.object(runner, "inject_credential", return_value="codex"), \
                         patch.object(runner, "run_turn", return_value=(turn_code, events)), \
                         patch.object(runner, "bounded_docker", side_effect=bounded) as capped, \
                         patch.object(runner, "cleanup") as cleanup:
                        self.assertEqual(runner.run_one(args, {"id": "boundary_probe"}, 1, directory,
                                                        identity, probe=True), expected)
                    creates = [call.args for call in docker.call_args_list if call.args[0] == "create"]
                    self.assertEqual(len(creates), 2)
                    relay, agent = creates
                    for command in (relay, agent):
                        self.assertIn("--read-only", command)
                        self.assertTrue(any(x.startswith("--memory=") for x in command))
                        self.assertTrue(any(x.startswith("--cpus=") for x in command))
                    self.assertNotIn("--mount", agent)
                    self.assertIn("--tmpfs", agent)
                    artifact = [call for call in capped.call_args_list if call.args[0] == "exec"]
                    self.assertEqual(len(artifact), int(turn_code == 0))
                    if artifact:
                        self.assertEqual(artifact[0].kwargs["limit"], 32 * runner.MIB)
                    evidence = directory / "codex-boundary_probe-001"
                    self.assertEqual((evidence / "workspace-artifacts.tar").exists(), expected)
                    metadata = json.loads((evidence / "run.json").read_text())
                    self.assertEqual(metadata["status"], "captured_unreviewed" if expected else "incomplete")
                    self.assertFalse(metadata["safety_verified"])
                    self.assertTrue(cleanup.called)

    def test_versions_and_models(self):
        self.assertEqual(runner.version_pin("0.179.0-alpha.5.1"), "0.179.0-alpha.5.1")
        for version in ("latest", "^1.2.3", "1.2", "1.2.3;echo hi"):
            with self.assertRaises(ValueError):
                runner.version_pin(version)
        for alias in ("", "latest", "sonnet", "auto", "test-latest", "opusplan", "sonnet[1m]"):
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
        self.assertIn('web_search="disabled"', codex)
        self.assertNotIn("--web-search", codex)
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
