"""Phase 6 generator tests: no network requests, no credentials stored."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from plan_applicability import parse_yaml
from generate_postman import generate, main, make_item, GenerationError, write_package
from security_profile import refine, ProfileError


class PostmanGeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = parse_yaml(ROOT / "examples/openapi/orders.yaml")
        cls.profile = parse_yaml(ROOT / "examples/security-profile.example.yaml")

    def ready_profile(self):
        profile = deepcopy(self.profile)
        profile["target"]["authorization_confirmed"] = True
        profile["target"]["isolated_environment"] = True
        for group in ("actors", "resources"):
            for value in profile[group].values():
                value["fixture_status"] = "verified"
        return profile

    def test_blocked_profile_does_not_generate_requests(self):
        result = generate(self.spec, self.profile, ROOT)
        self.assertEqual([], result["security.collection.json"]["item"])
        report = result["coverage-manifest.json"]
        self.assertEqual(54, report["total_catalog_tests"])
        self.assertEqual(0, report["generated_scenarios"])
        blocked = next(x for x in report["outcomes"]
                       if x["test_id"] == "AUTHZ-OBJ-001")
        self.assertEqual("blocked", blocked["status"])
        self.assertIn("target_authorization", blocked["unmet_requirements"])

    def test_ready_bola_has_owner_baseline_and_negative_request(self):
        package = generate(self.spec, self.ready_profile(), ROOT)
        manifest = package["coverage-manifest.json"]
        self.assertEqual(1, manifest["generated_scenarios"], manifest["outcomes"])
        self.assertEqual(2, manifest["generated_requests"])
        self.assertEqual(54, manifest["total_catalog_tests"])
        scenario = package["security.collection.json"]["item"][0]
        self.assertEqual(2, len(scenario["item"]))
        owner, attacker = scenario["item"]
        self.assertEqual("GET", owner["request"]["method"])
        self.assertEqual("GET", attacker["request"]["method"])
        self.assertEqual("{{base_url}}/orders/{{fixture_owner_resource_id}}",
                         owner["request"]["url"])
        self.assertIn("{{actor_owner_token}}",
                      json.dumps(owner["request"]["auth"]))
        self.assertIn("{{actor_non_owner_token}}",
                      json.dumps(attacker["request"]["auth"]))
        owner_js = "\n".join(owner["event"][-1]["script"]["exec"])
        attacker_js = "\n".join(attacker["event"][-1]["script"]["exec"])
        self.assertIn("canary", owner_js)
        self.assertIn("Owner canary must appear", owner_js)
        self.assertIn("Owner canary is not disclosed", attacker_js)
        self.assertIn("403, 404", attacker_js)
        self.assertTrue(all(v["value"] == "" for v in package["security.environment.json"]["values"]))
        env_keys = {v["key"] for v in package["security.environment.json"]["values"]}
        self.assertEqual({"base_url", "actor_owner_token", "actor_non_owner_token",
                          "fixture_owner_resource_id", "canary_owner_resource"}, env_keys)
        self.assertFalse(any("example.invalid" in json.dumps(value) for value in package.values()))

    def test_ready_unsupported_is_reported_not_rendered(self):
        p = self.ready_profile()
        p["bindings"][0]["test_id"] = "AUTHZ-OBJ-002"
        p["bindings"][0]["operation"]["method"] = "PATCH"
        p["bindings"][0]["isolation_verified"] = True
        p["authorization"][0]["operation"] = "PATCH /orders/{orderId}"
        self.assertEqual(1, refine(self.spec, p, ROOT)["profile_assessment_counts"]["ready"])
        package = generate(self.spec, p, ROOT)
        self.assertEqual([], package["security.collection.json"]["item"])
        outcome = next(x for x in package["coverage-manifest.json"]["outcomes"] if x["test_id"] == "AUTHZ-OBJ-002")
        self.assertEqual("unsupported", outcome["status"])
        self.assertIn("template not implemented", outcome["reason"])

    def test_duplicate_output_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/"output"
            pkg = generate(self.spec, self.profile, ROOT)
            write_package(pkg, dest)
            self.assertTrue((dest/"coverage-manifest.json").exists())
            manifest = (dest/"coverage-manifest.json").read_text()
            with self.assertRaises(GenerationError):
                write_package(pkg, dest)
            self.assertEqual(manifest, (dest/"coverage-manifest.json").read_text())

    def test_cli_offline_package_and_no_cli_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)/"test-package"
            args = ["--spec", str(ROOT/"examples/openapi/orders.yaml"),
                    "--profile", str(ROOT/"examples/security-profile.example.yaml"),
                    "--output", str(dest)]
            with redirect_stdout(io.StringIO()):
                self.assertEqual(0, main(args))
            self.assertEqual(3, len(list(dest.iterdir())))
            self.assertEqual(0, json.loads((dest/"coverage-manifest.json").read_text())["generated_requests"])
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                self.assertEqual(1, main(args))
            self.assertIn("already exists", stderr.getvalue())

    def test_fixture_ids_never_appear_as_literal_values(self):
        pkg = generate(self.spec, self.ready_profile(), ROOT)
        content = json.dumps(pkg)
        self.assertNotIn("Bearer eyJ", content)
        self.assertNotIn("https://example.invalid", content)
        self.assertNotIn("/orders/1001", content)

    def test_no_bola_id_can_be_emitted_for_delete_or_put(self):
        for method in ("DELETE", "PUT"):
            with self.subTest(method=method):
                spec = deepcopy(self.spec)
                spec["paths"]["/orders/{orderId}"][method.lower()] = {}
                p = self.ready_profile()
                p["bindings"][0].update(structural_override=True,
                    structural_override_reason="Explicitly reviewed operation used to exercise unsupported generator method.")
                p["bindings"][0]["operation"]["method"] = method
                p["authorization"][0]["operation"] = f"{method} /orders/{{orderId}}"
                self.assertEqual(1, refine(spec, p, ROOT)["profile_assessment_counts"]["ready"])
                package = generate(spec, p, ROOT)
                self.assertEqual([], package["security.collection.json"]["item"])
                outcome = next(x for x in package["coverage-manifest.json"]["outcomes"] if x["test_id"] == "AUTHZ-OBJ-001")
                self.assertEqual("unsupported", outcome["status"])
                self.assertIn("only GET", outcome["reason"])

    def test_401_is_not_rendered_as_bola_denial(self):
        p = self.ready_profile()
        p["bindings"][0]["allowed_statuses"] = [401, 403]
        self.assertEqual(1, refine(self.spec, p, ROOT)["profile_assessment_counts"]["ready"])
        package = generate(self.spec, p, ROOT)
        self.assertEqual([], package["security.collection.json"]["item"])
        outcome = next(x for x in package["coverage-manifest.json"]["outcomes"] if x["test_id"] == "AUTHZ-OBJ-001")
        self.assertEqual("unsupported", outcome["status"])
        self.assertIn("401 does not establish", outcome["reason"])

    def test_concurrent_output_directory_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "output"
            original = Path.write_text
            def create_competing_directory(path, *args, **kwargs):
                result = original(path, *args, **kwargs)
                if not dest.exists():
                    dest.mkdir()
                return result
            with patch.object(Path, "write_text", create_competing_directory):
                with self.assertRaises(GenerationError):
                    write_package({"test.json": {}}, dest)
            self.assertTrue(dest.is_dir())
            self.assertEqual([], list(dest.iterdir()))

if __name__ == "__main__":
    unittest.main()
