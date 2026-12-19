"""End-to-end local example API and generated test package preparation."""
from contextlib import contextmanager
from pathlib import Path
import json
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples/demo"))
from server import create_server, DEMO_CANARY, OWNER_TOKEN, PEER_TOKEN
from prepare import assert_demo, prepare
from generate_postman import GenerationError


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
        with urlopen(req, timeout=3) as response:
            return response.status, response.read().decode()
    except HTTPError as exc:
        return exc.code, exc.read().decode()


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

    def test_prepare_rejects_non_demo_server_and_invalid_port(self):
        for port in (-1, 0, 65536):
            with self.assertRaises(ValueError):
                assert_demo(port)
        with demo("secure") as port:
            self.assertTrue(assert_demo(port).startswith("http://127.0.0.1:"))


if __name__ == "__main__":
    unittest.main()
