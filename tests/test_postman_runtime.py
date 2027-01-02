"""Opt-in Postman CLI smoke tests against a loopback-only disposable server."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from coverage_report import build
from run_security_tests import execute
from generate_postman import generate, write_package
from plan_applicability import parse_yaml


@unittest.skipUnless(os.environ.get("RUN_POSTMAN_SMOKE") == "1" and shutil.which("postman"),
                     "Set RUN_POSTMAN_SMOKE=1 with Postman CLI installed")
class PostmanRuntimeTests(unittest.TestCase):
    def test_order_draft_walkthrough(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = subprocess.run([
                sys.executable, str(ROOT / "scripts/draft_review.py"), "--spec",
                str(ROOT / "examples/openapi/orders.yaml"), "--path", "/orders/{orderId}",
                "--policy", "owner_only", "--owner", "user", "tenant_a",
                "--peer", "user", "tenant_a", "--deny", "404",
            ], cwd=tmp, capture_output=True, text=True, check=True)
            folder = Path(json.loads(draft.stdout)["folder"])
            original = {p.name: p.read_bytes() for p in folder.iterdir()}
            with subprocess.Popen([
                sys.executable, str(ROOT / "examples/demo/server.py"),
                "--mode", "secure-404", "--port", "0",
            ], cwd=tmp, stdout=subprocess.PIPE, text=True) as server:
                try:
                    port = server.stdout.readline().split("127.0.0.1:")[1].split()[0]
                    prepared = subprocess.run([
                        sys.executable, str(ROOT / "examples/demo/prepare.py"),
                        "--port", port, "--order-draft", str(folder), "--output", "package",
                    ], cwd=tmp, capture_output=True, text=True, timeout=60)
                    self.assertEqual(0, prepared.returncode, prepared.stderr)
                    self.assertIn("Prepared 1 scenario(s), 2 requests", prepared.stdout)
                    result = subprocess.run([
                        sys.executable, str(ROOT / "scripts/run_security_tests.py"),
                        "--demo-local", "--package", "package", "--output", "results",
                    ], cwd=tmp, capture_output=True, text=True, timeout=150)
                finally:
                    server.terminate()
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            for line in ("Execution: passed", "Generated scenarios: 1 (2 requests)",
                         "JUnit assertions: 3 reported, 3 passed, 0 failed, 0 errors, 0 skipped"):
                self.assertIn(line, result.stdout.splitlines())
                for docs in (ROOT / "docs", ROOT / "docs/ja"):
                    guide = (docs / "user-guide/using-ai-agents.md").read_text(encoding="utf-8")
                    self.assertIn(line, guide.splitlines())
            self.assertEqual(original, {p.name: p.read_bytes() for p in folder.iterdir()})

    def test_prepared_demo_secure_passes_and_vulnerable_fails(self):
        sys.path.insert(0, str(ROOT / "examples/demo"))
        from server import create_server
        from prepare import prepare

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo-package"
            port = 0
            original_files = None
            for mode, exit_code in (("secure", 0), ("vulnerable", 1)):
                with self.subTest(mode=mode):
                    server = create_server(mode, port=port)
                    port = server.server_port
                    worker = threading.Thread(target=server.serve_forever, daemon=True)
                    worker.start()
                    try:
                        if mode == "secure":
                            prepare(port, output)
                            original_files = {p.name: p.read_bytes() for p in output.iterdir()}
                        result = subprocess.run([
                            "postman", "collection", "run", str(output / "security.collection.json"),
                            "-e", str(output / "security.environment.json"),
                            "--no-report-events", "--ignore-redirects",
                        ], capture_output=True, text=True, timeout=60, cwd=tmp)
                        log = result.stdout + result.stderr
                        self.assertEqual(exit_code, result.returncode, log)
                        self.assertIn("Owner can read the fixture", log)
                        self.assertIn("Expected authorization denial status", log)
                        self.assertIn("Owner canary is not disclosed", log)
                        if mode == "vulnerable":
                            self.assertIn("expected [ 403, 404 ] to include 200", log)
                        self.assertEqual(original_files, {p.name: p.read_bytes() for p in output.iterdir()})
                    finally:
                        server.shutdown()
                        server.server_close()
                        worker.join(timeout=5)

    def test_tenant_rule_results_from_postman_junit(self):
        sys.path.insert(0, str(ROOT / "examples/demo"))
        from server import create_server
        from prepare import prepare

        for mode, shared, peer, foreign in (
            ("secure", False, "unknown", "passed"),
            ("vulnerable", False, "unknown", "failed"),
            ("secure", True, "passed", "passed"),
            ("overrestricted", True, "failed", "passed"),
            ("vulnerable", True, "passed", "failed"),
        ):
            with self.subTest(mode=mode, shared=shared), tempfile.TemporaryDirectory() as tmp:
                server = create_server(mode, port=0)
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    package = Path(tmp) / "package"
                    prepare(server.server_port, package, tenant_id=True, shared_read=shared)
                    code, run = execute(package, Path(tmp) / "results", demo_local=True)
                    self.assertEqual(int(mode != "secure"), code)
                    report = build(json.loads((package / "coverage-manifest.json").read_text()),
                                   json.loads((package / "security.collection.json").read_text()), run)
                    self.assertEqual(["passed", peer, foreign],
                                     [r["result"] for r in report["rule_evidence"]["rules"]])
                finally:
                    server.shutdown()
                    server.server_close()
                    worker.join(timeout=5)

    def test_role_report_access(self):
        sys.path.insert(0, str(ROOT / "examples/demo"))
        from server import create_server
        from prepare import prepare

        for mode, expected in (("secure", ["passed", "passed"]), ("vulnerable", ["passed", "failed"]),
                               ("overrestricted", ["failed", "unknown"])):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp, create_server(mode, port=0) as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    package = Path(tmp) / "package"
                    manifest = prepare(server.server_port, package, role_read=True)
                    code, run = execute(package, Path(tmp) / "results", demo_local=True)
                    self.assertEqual(int(mode != "secure"), code)
                    collection = json.loads((package / "security.collection.json").read_text(encoding="utf-8"))
                    evidence = build(manifest, collection, run)["rule_evidence"]
                    self.assertEqual(expected, [r["result"] for r in evidence["rules"]])
                    self.assertEqual({"secure": 0, "vulnerable": 2, "overrestricted": 1}[mode],
                                     run["executed_assertions"]["failed"])
                finally:
                    server.shutdown()
                    worker.join(timeout=5)

    def test_role_denial_requires_status_and_marker_absence(self):
        sys.path.insert(0, str(ROOT / "examples/demo"))
        from server import DemoHandler, MEMBER_TOKEN, REPORT_MARKER
        from prepare import prepare

        class MemberHandler(DemoHandler):
            def do_GET(self):
                if self.headers.get("Authorization") != f"Bearer {MEMBER_TOKEN}":
                    return super().do_GET()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

        with ThreadingHTTPServer(("127.0.0.1", 0), MemberHandler) as server, tempfile.TemporaryDirectory() as tmp:
            server.demo_mode = "secure"
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                package = Path(tmp) / "package"
                manifest = prepare(server.server_port, package, role_read=True)
                collection = json.loads((package / "security.collection.json").read_text(encoding="utf-8"))
                leak = json.dumps({"detail": REPORT_MARKER}).replace("-", r"\u002d").encode()
                for status, body, failure in ((403, leak, 2), (401, b"{}", 1)):
                    with self.subTest(status=status):
                        code, run = execute(package, Path(tmp) / str(status), demo_local=True)
                        self.assertEqual(1, code)
                        self.assertEqual("failed", run["assertion_outcomes"][failure])
                        rules = build(manifest, collection, run)["rule_evidence"]["rules"]
                        self.assertEqual(["passed", "failed"], [r["result"] for r in rules])
            finally:
                server.shutdown()
                worker.join(timeout=5)

    def test_field_visibility(self):
        sys.path.insert(0, str(ROOT / "examples/demo"))
        from server import create_server
        from prepare import prepare

        for mode, failed in (("secure", 0), ("vulnerable", 1), ("overrestricted", 1)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                server = create_server(mode, port=0)
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    for kind in ("detail", "list"):
                        package = Path(tmp) / kind
                        manifest = prepare(server.server_port, package, fields=kind)
                        code, run = execute(package, Path(tmp) / (kind + "-results"), demo_local=True)
                        self.assertEqual(int(bool(failed)), code)
                        self.assertEqual(failed, run["executed_assertions"]["failed"])
                        collection = json.loads((package / "security.collection.json").read_text(encoding="utf-8"))
                        evidence = build(manifest, collection, run)["rule_evidence"]
                        self.assertEqual(["passed", "failed" if failed else "passed"],
                                         [r["result"] for r in evidence["rules"]])
                finally:
                    server.shutdown()
                    server.server_close()
                    worker.join(timeout=5)

    def test_field_list_protection_with_mismatched_records(self):
        sys.path.insert(0, str(ROOT / "examples/demo"))
        from server import DemoHandler, PEER_TOKEN, DEMO_ORDER_ID
        from prepare import prepare

        class ReaderHandler(DemoHandler):
            def do_GET(self):
                if self.headers.get("Authorization") == f"Bearer {PEER_TOKEN}":
                    self.respond(status, rows)
                else:
                    super().do_GET()

        with ThreadingHTTPServer(("127.0.0.1", 0), ReaderHandler) as server, tempfile.TemporaryDirectory() as tmp:
            server.demo_mode = "secure"
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                package = Path(tmp) / "package"
                manifest = prepare(server.server_port, package, fields="list")
                collection = json.loads((package / "security.collection.json").read_text(encoding="utf-8"))
                row = {"id": DEMO_ORDER_ID, "description": "Synthetic order"}
                extra = dict(row, id="extra", unitCost=0)
                for name, status, rows, expected in (
                    ("extra", 200, [row, dict(row, id="order-1002"), extra], "failed"),
                    ("duplicate", 200, [row, row], "unknown"),
                    ("empty", 200, [], "unknown"),
                    ("unauthorized", 401, [extra], "unknown"),
                ):
                    with self.subTest(case=name):
                        code, run = execute(package, Path(tmp) / name, demo_local=True)
                        self.assertEqual(1, code)
                        report = build(manifest, collection, run)
                        self.assertEqual(expected, report["rule_evidence"]["rules"][1]["result"])
            finally:
                server.shutdown()
                worker.join(timeout=5)

    def test_unfiltered_list_scope(self):
        sys.path.insert(0, str(ROOT / "examples/demo"))
        from server import create_server
        from prepare import prepare

        for mode, failed in (("secure", 0), ("vulnerable", 2), ("overrestricted", 1)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                server = create_server(mode, port=0)
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    package = Path(tmp) / "package"
                    manifest = prepare(server.server_port, package, list_scope=True)
                    code, run = execute(package, Path(tmp) / "results", demo_local=True)
                    self.assertEqual(int(bool(failed)), code)
                    self.assertEqual(failed, run["executed_assertions"]["failed"])
                    collection = json.loads((package / "security.collection.json").read_text(encoding="utf-8"))
                    evidence = build(manifest, collection, run)["rule_evidence"]
                    self.assertEqual("failed" if failed else "passed", evidence["rules"][0]["result"])
                finally:
                    server.shutdown()
                    server.server_close()
                    worker.join(timeout=5)

    def test_list_response_failures_and_scope_mismatches(self):
        sys.path.insert(0, str(ROOT / "examples/demo"))
        from server import DemoHandler, DEMO_ORDER_ID
        from prepare import prepare

        class ListHandler(DemoHandler):
            def do_GET(self):
                if self.path != "/tenant-orders":
                    return super().do_GET()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

        with ThreadingHTTPServer(("127.0.0.1", 0), ListHandler) as server, tempfile.TemporaryDirectory() as tmp:
            server.demo_mode = "secure"
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                package = Path(tmp) / "package"
                manifest = prepare(server.server_port, package, list_scope=True)
                collection = json.loads((package / "security.collection.json").read_text(encoding="utf-8"))
                row = {"tenantId": "tenant_a", "id": DEMO_ORDER_ID}
                for name, status, body, expected in (
                    ("unauthorized", 401, b"[]", "unknown"),
                    ("unavailable", 500, b"{}", "unknown"),
                    ("invalid", 200, b"invalid", "unknown"),
                    ("empty", 200, b"[]", "failed"),
                    ("duplicate", 200, json.dumps([row, row]).encode(), "failed"),
                    ("substitute", 200, json.dumps([row, dict(row, id="other")]).encode(), "failed"),
                ):
                    with self.subTest(case=name):
                        code, run = execute(package, Path(tmp) / name, demo_local=True)
                        self.assertEqual(1, code)
                        report = build(manifest, collection, run)
                        self.assertEqual(expected, report["rule_evidence"]["rules"][0]["result"])
            finally:
                server.shutdown()
                worker.join(timeout=5)

    def test_baseline_denial_and_runtime_guard(self):
        profile = parse_yaml(ROOT / "examples/security-profile.example.yaml")
        profile["target"].update(authorization_confirmed=True, isolated_environment=True)
        for group in ("actors", "resources"):
            for fixture in profile[group].values():
                fixture["fixture_status"] = "verified"
        package = generate(parse_yaml(ROOT / "examples/openapi/orders.yaml"), profile, ROOT)
        state = {}
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                token = self.headers.get("Authorization")
                requests.append((self.path, token))
                if token == "Bearer fake-owner":
                    code, body = state["baseline_code"], state["baseline_body"]
                else:
                    code, body = state["denial_code"], state["denial_body"]
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"message": body}).encode())

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "package"
                write_package(package, output)
                cases = [
                    ("deny_403", 200, "fixture-canary", 403, "denied", False, True),
                    ("deny_404", 200, "fixture-canary", 404, "not found", False, True),
                    ("invalid_attacker", 200, "fixture-canary", 401, "unauthenticated", False, False),
                    ("disclosed_canary", 200, "fixture-canary", 403, "fixture-canary", False, False),
                    ("invalid_owner", 401, "unauthenticated", 403, "denied", False, False),
                    ("missing_baseline_canary", 200, "wrong fixture", 403, "denied", False, False),
                    ("missing_variable", 200, "fixture-canary", 403, "denied", True, False),
                ]
                for name, bc, bb, dc, db, missing, success in cases:
                    with self.subTest(case=name):
                        state.update(baseline_code=bc, baseline_body=bb, denial_code=dc, denial_body=db)
                        requests.clear()
                        values = {"base_url": f"http://127.0.0.1:{server.server_port}",
                                  "actor_owner_token": "fake-owner", "actor_non_owner_token": "fake-non-owner",
                                  "fixture_owner_resource_id": "fixture-1", "canary_owner_resource": "fixture-canary"}
                        if missing:
                            values["canary_owner_resource"] = ""
                        env = deepcopy(package["security.environment.json"])
                        for entry in env["values"]:
                            entry["value"] = values[entry["key"]]
                        env_path = Path(tmp) / "runtime.environment.json"
                        env_path.write_text(json.dumps(env), encoding="utf-8")
                        result = subprocess.run([
                            "postman", "collection", "run", str(output / "security.collection.json"),
                            "-e", str(env_path), "--no-report-events", "--ignore-redirects",
                        ], capture_output=True, text=True, timeout=60, cwd=tmp)
                        log = result.stdout + result.stderr
                        self.assertEqual(success, result.returncode == 0, log)
                        if missing:
                            self.assertIn("Required runtime variable is missing", log)
                        else:
                            self.assertEqual([("/orders/fixture-1", "Bearer fake-owner"),
                                              ("/orders/fixture-1", "Bearer fake-non-owner")], requests, log)
                            self.assertIn("Owner can read the fixture", log)
                            self.assertIn("Owner canary is not disclosed", log)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
