"""End-to-end local example API and generated test package preparation."""
from contextlib import contextmanager
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples/demo"))
from server import create_server, DEMO_CANARY, OWNER_TOKEN, PEER_TOKEN, FOREIGN_TENANT_TOKEN
from prepare import assert_demo, prepare
from generate_postman import GenerationError
from draft_review import save_review
from plan_applicability import parse_yaml
from run_security_tests import _verify_demo_only, inspect_package


@contextmanager
def demo(mode):
    server = create_server(mode, port=0)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


def request(port, token):
    req = Request(f"http://127.0.0.1:{port}/orders/order-1001")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with build_opener(ProxyHandler({})).open(req, timeout=3) as response:
            return response.status, response.read().decode()
    except HTTPError as exc:
        return exc.code, exc.read().decode()


@contextmanager
def health_stub(payload, redirect=None):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302 if redirect else 200)
            if redirect:
                self.send_header("Location", redirect)
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


class DemoAPITests(unittest.TestCase):
    def test_secure_denies_peer_but_allows_owner(self):
        with demo("secure") as port:
            status, content = request(port, OWNER_TOKEN)
            self.assertEqual(200, status)
            self.assertIn(DEMO_CANARY, content)
            status, content = request(port, PEER_TOKEN)
            self.assertEqual(403, status)
            self.assertNotIn(DEMO_CANARY, content)
            self.assertEqual(401, request(port, "bad-token")[0])
            self.assertEqual(401, request(port, None)[0])

    def test_order_draft_requires_the_404_demo(self):
        with demo("secure") as port, tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "package"
            with self.assertRaisesRegex(ValueError, "secure-404"):
                prepare(port, output, order_draft=Path(tmp))
            self.assertFalse(output.exists())

    def test_tutorial_hides_order_and_rejects_unreviewed_changes(self):
        with demo("secure-404") as port, tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(200, request(port, OWNER_TOKEN)[0])
            status, body = request(port, PEER_TOKEN)
            self.assertEqual(404, status)
            self.assertNotIn(DEMO_CANARY, body)
            folder = Path(tmp)
            output = folder / "package"
            with self.assertRaises(ValueError):
                prepare(port, output, order_draft=folder)
            (folder / "security-profile.yaml").write_bytes(
                (ROOT / "examples/security-profile.example.yaml").read_bytes())
            with self.assertRaisesRegex(ValueError, "unchanged"):
                prepare(port, output, order_draft=folder)
            with self.assertRaisesRegex(ValueError, "one demo scenario"):
                prepare(port, output, order_draft=folder, query_id=True)
            self.assertFalse(output.exists())

    def test_tutorial_accepts_only_the_original_404_profile_without_postman(self):
        answers = {
            "operation": {"method": "GET", "path": "/orders/{orderId}"},
            "policy": "owner_only", "denial_statuses": [404],
            "owner": {"role": "user", "tenant": "tenant_a"},
            "peer": {"role": "user", "tenant": "tenant_a"},
        }
        with demo("secure-404") as port, tempfile.TemporaryDirectory() as tmp:
            spec = parse_yaml(ROOT / "examples/openapi/orders.yaml")
            folder = Path(save_review(spec, answers, Path(tmp))["folder"])
            path = folder / "security-profile.yaml"
            original = path.read_bytes()
            package = Path(tmp) / "package"
            prepare(port, package, order_draft=folder)
            _, collection = inspect_package(package)
            _verify_demo_only(package, collection)
            self.assertIn("const accepted = [404];", json.dumps(collection))
            self.assertEqual(original, path.read_bytes())

            output = Path(tmp) / "rejected"
            for edited in (original + b"# extra", original.replace(b"404", b"403")):
                path.write_bytes(edited)
                with self.assertRaisesRegex(ValueError, "unchanged"):
                    prepare(port, output, order_draft=folder)
                self.assertFalse(output.exists())
            if os.name != "nt":
                other = path.rename(Path(tmp) / "copy.yaml")
                other.write_bytes(original)
                path.symlink_to(other)
                with self.assertRaisesRegex(ValueError, "Select the draft folder"):
                    prepare(port, output, order_draft=folder)
                self.assertFalse(output.exists())

    def test_vulnerable_reveals_owner_record_to_peer(self):
        with demo("vulnerable") as port:
            status, content = request(port, PEER_TOKEN)
            self.assertEqual(200, status)
            self.assertIn(DEMO_CANARY, content)

    def test_prepare_generates_real_collection_for_local_demo_only(self):
        with demo("secure") as port, tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "generated"
            manifest = prepare(port, dest)
            self.assertEqual(1, manifest["generated_scenarios"])
            self.assertEqual(2, manifest["generated_requests"])
            collection = json.loads((dest/"security.collection.json").read_text())
            self.assertEqual(2, len(collection["item"][0]["item"]))
            environment = json.loads((dest/"security.environment.json").read_text())
            values = {entry["key"]: entry["value"] for entry in environment["values"]}
            self.assertEqual(f"http://127.0.0.1:{port}", values["base_url"])
            self.assertEqual(OWNER_TOKEN, values["actor_owner_token"])
            self.assertEqual(PEER_TOKEN, values["actor_non_owner_token"])
            self.assertEqual(DEMO_CANARY, values["canary_owner_resource"])
            self.assertFalse((dest/"security.collection.json").read_text().find(OWNER_TOKEN) >= 0)
            with self.assertRaises(GenerationError):
                prepare(port, dest)

    def test_query_identifier_demo_secure_and_vulnerable(self):
        for mode, expected in (("secure", 403), ("vulnerable", 200)):
            with self.subTest(mode=mode), demo(mode) as port, tempfile.TemporaryDirectory() as tmp:
                from urllib.request import Request
                from urllib.error import HTTPError
                from urllib.request import build_opener, ProxyHandler
                req = Request(f"http://127.0.0.1:{port}/orders/by-id?orderId=order-1001",
                              headers={"Authorization": f"Bearer {PEER_TOKEN}"})
                try:
                    with build_opener(ProxyHandler({})).open(req, timeout=3) as response:
                        status = response.status
                        content = response.read().decode()
                except HTTPError as exc:
                    status, content = exc.code, exc.read().decode()
                self.assertEqual(expected, status)
                self.assertEqual(mode == "vulnerable", DEMO_CANARY in content)
                package = Path(tmp) / "query-package"
                manifest = prepare(port, package, query_id=True)
                self.assertEqual(1, manifest["generated_scenarios"])
                self.assertEqual(2, manifest["generated_requests"])
                collection = json.loads((package / "security.collection.json").read_text())
                self.assertTrue(all(
                    item["request"]["url"].endswith("?orderId={{fixture_owner_resource_id}}")
                    for item in collection["item"][0]["item"]
                ))

    def test_cross_tenant_demo_denies_foreign_identity(self):
        from urllib.request import Request
        for mode, status_expected in (("secure", 403), ("vulnerable", 200)):
            with self.subTest(mode=mode), demo(mode) as port, tempfile.TemporaryDirectory() as tmp:
                url = f"http://127.0.0.1:{port}/tenant-orders/order-1001"
                req = Request(url, headers={"Authorization": f"Bearer {FOREIGN_TENANT_TOKEN}"})
                try:
                    with build_opener(ProxyHandler({})).open(req, timeout=3) as response:
                        code, body = response.status, response.read().decode()
                except HTTPError as exc:
                    code, body = exc.code, exc.read().decode()
                self.assertEqual(status_expected, code)
                self.assertEqual(mode == "vulnerable", DEMO_CANARY in body)
                dest = Path(tmp) / "tenant"
                manifest = prepare(port, dest, tenant_id=True)
                self.assertEqual(1, manifest["generated_scenarios"])
                self.assertEqual(2, manifest["generated_requests"])
                environment = json.loads((dest / "security.environment.json").read_text())
                values = {v["key"]: v["value"] for v in environment["values"]}
                self.assertEqual(FOREIGN_TENANT_TOKEN, values["actor_foreign_tenant_user_token"])

    def test_prepare_rejects_invalid_port(self):
        for port in (-1, 0, 65536):
            with self.assertRaises(ValueError):
                assert_demo(port)
        with demo("secure") as port:
            self.assertTrue(assert_demo(port).startswith("http://127.0.0.1:"))

    def test_prepare_rejects_non_demo_server(self):
        for payload in ({"service": "other", "mode": "secure"},
                        {"service": "postman-api-security-kit-demo", "mode": "unexpected"},
                        {}, [], None):
            with self.subTest(payload=payload), health_stub(payload) as port, tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / "package"
                with self.assertRaisesRegex(ValueError, "not the local demo API"):
                    prepare(port, dest)
                self.assertFalse(dest.exists())

    def test_health_check_does_not_follow_redirects(self):
        with demo("secure") as destination:
            with health_stub({}, redirect=f"http://127.0.0.1:{destination}/health") as port:
                with self.assertRaises(ValueError):
                    assert_demo(port)

    def test_proxy_environment_does_not_affect_loopback(self):
        proxy = "http://127.0.0.1:1"
        values = {key: proxy for key in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy")}
        values.update(NO_PROXY="", no_proxy="")
        with patch.dict(os.environ, values), demo("secure") as port, tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(f"http://127.0.0.1:{port}", assert_demo(port))
            self.assertEqual(200, request(port, OWNER_TOKEN)[0])
            self.assertEqual(1, prepare(port, Path(tmp) / "package")["generated_scenarios"])


if __name__ == "__main__":
    unittest.main()
