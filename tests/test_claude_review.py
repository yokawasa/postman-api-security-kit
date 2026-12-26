import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/claude-review.sh"
PATCH = b"diff --git a/file b/file\n+example\n"


@unittest.skipUnless(os.name == "posix", "POSIX shell required")
class ClaudeReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.patch = self.root / "change.diff"
        self.patch.write_bytes(PATCH)
        self.trace = self.root / "input"
        stub = self.root / "claude"
        stub.write_text("""#!/bin/sh
cat > "$TRACE"
printf '%s\\n' "$@" > "$TRACE.args"
pwd > "$TRACE.cwd"
printf '%s' "$RESPONSE"
exit "$STATUS"
""")
        stub.chmod(0o700)

    def invoke(self, *args, response='{"subtype":"success","is_error":false,"result":"Reviewed"}', status=0):
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ["PATH"],
                   TRACE=str(self.trace), RESPONSE=response, STATUS=str(status))
        return subprocess.run([str(SCRIPT), str(self.patch), *args], env=env,
                              capture_output=True, text=True)

    def test_preview_and_changed_patch(self):
        preview = self.invoke()
        self.assertEqual(preview.returncode, 0)
        self.assertIn(PATCH.decode(), preview.stdout)
        digest = hashlib.sha256(PATCH).hexdigest()
        self.assertIn(digest, preview.stdout)
        self.patch.write_bytes(PATCH + b"+changed")
        self.assertNotEqual(self.invoke("--send", digest).returncode, 0)
        self.assertFalse(self.trace.exists())

    def test_restricted_request(self):
        result = self.invoke("--send", hashlib.sha256(PATCH).hexdigest())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "Reviewed\n")
        self.assertEqual(self.trace.read_bytes(), PATCH)
        flags = (self.root / "input.args").read_text().splitlines()
        for flag in ("-p", "--system-prompt", "--restricted", "--disable-slash-commands", "--strict-mcp-config",
                     "--no-session-persistence"):
            self.assertIn(flag, flags)
        self.assertEqual(flags[flags.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(flags[flags.index("--output-format") + 1], "json")
        self.assertEqual(flags[flags.index("--tools") + 1], "")
        self.assertEqual(flags[flags.index("--mcp-config") + 1], '{"mcpServers":{}}')
        self.assertFalse(Path((self.root / "input.cwd").read_text().strip()).exists())

    def test_refuse_before_dispatch(self):
        for data in (b"", PATCH + b"x" * 100000, PATCH + b"\x00", PATCH + b"Binary files differ",
                     PATCH.replace(b"a/file", b"a/.env"), PATCH + b"Bearer " + b"x" * 20):
            self.patch.write_bytes(data)
            self.assertNotEqual(self.invoke("--send", hashlib.sha256(data).hexdigest()).returncode, 0)
            self.assertFalse(self.trace.exists())

    def test_hidden_content_and_sensitive_headers(self):
        for data in [PATCH + c.encode() for c in ("\rhidden", "\x7f", "\x85", "\u202e")] + [
            b"diff --git " + path + b" other\n+value\n"
            for path in (b".env", b"config/prod.env", b"auth.json", b"credentials", b"a/.claude/file",
                         b"b/.codex/file", b'"a/.env.local"')
        ] + [PATCH + b"-----BEGIN PGP " + b"PRIVATE KEY BLOCK-----",
             PATCH + b"-----BEGIN " + b"PRIVATE KEY-----", PATCH + b"ghp_" + b"x" * 20]:
            with self.subTest(data=data):
                self.patch.write_bytes(data)
                digest = hashlib.sha256(data).hexdigest()
                self.assertNotEqual(self.invoke("--send", digest).returncode, 0)
                self.assertFalse(self.trace.exists())

    def test_utf8_and_size_boundary(self):
        data = PATCH + "+\u65e5\u672c\u8a9e\u3000text\u00a0\r\n".encode()
        self.patch.write_bytes(data.ljust(100000, b"x"))
        self.assertEqual(self.invoke().returncode, 0)
        self.patch.write_bytes(self.patch.read_bytes() + "\u3042".encode())
        self.assertIn("exceeds", self.invoke().stderr)
        self.patch.write_bytes(PATCH + b"\xff")
        self.assertIn("UTF-8", self.invoke().stderr)
        self.patch.unlink()
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertFalse(self.trace.exists())

    def test_escape_untrusted_output(self):
        reply = dict(subtype="success", is_error=False, result="\x1b]52;\r\u202e\ud800")
        result = self.invoke("--send", hashlib.sha256(PATCH).hexdigest(), response=json.dumps(reply))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), r"\x1b]52;\r\u202e\ud800")

    def test_failed_review_is_not_success(self):
        for status, response in [(1, "private"), (0, "private"), (0, "[]"),
                                 (0, '{"subtype":"error","is_error":false,"result":"private"}'), (0, '{"subtype":"success","is_error":true,"result":"private"}'),
                                 (0, '{"subtype":"success","is_error":false,"permission_denials":[1],"result":"private"}'),
                                 (0, '{"subtype":"success","is_error":false,"result":""}')]:
            result = self.invoke("--send", hashlib.sha256(PATCH).hexdigest(),
                                 response=response, status=status)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("private", result.stdout + result.stderr)
