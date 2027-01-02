"""Private synthetic projects and policy decisions."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import local_project as local
import pask


class Projects(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="private project ")
        self.addCleanup(folder.cleanup)
        self.enterContext(contextlib.chdir(folder.name))
        self.spec = Path("local spec.yaml")

    def call(self, *args, answers="", code=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output), \
                patch("builtins.input", side_effect=answers.splitlines()), \
                patch("socket.socket.connect", side_effect=AssertionError):
            self.assertEqual(code, pask.main(list(args)), output.getvalue())
        return output.getvalue()

    def init(self, name="orders"):
        shutil.copyfile(ROOT / f"examples/openapi/{name}.yaml", self.spec)
        self.call("init", "--spec", str(self.spec))

    def files(self):
        return {key: Path(ref["path"]) for key, ref in json.loads(local.STATE.read_text())["files"].items()}

    owner = "owner_only\nuser\nteam\nuser\nteam\n404"

    def test_resume_stale_and_isolation(self):
        self.init()
        self.call("draft", answers=self.owner)
        result = subprocess.check_output([sys.executable, ROOT / "scripts/pask.py", "status"], text=True)
        self.assertEqual("draft", json.loads(result)["step"])
        paths = self.files()
        self.spec.write_text("changed")
        self.assertEqual(["spec"], json.loads(self.call("status", code=1))["stale"])
        paths["draft"].unlink()
        self.assertIn("draft", json.loads(self.call("status", code=1))["stale"])
        self.call("init", "--spec", str(self.spec), code=2)
        Path("second").mkdir()
        with contextlib.chdir("second"):
            self.init("orders-query")
            self.assertEqual("init", json.loads(self.call("status"))["step"])

    def test_atomic_review(self):
        self.init()
        self.call("draft", answers=self.owner)
        draft = self.files()["draft"]
        original = draft.read_bytes()
        for action in ("skip", "unresolved", "cancel", "confirm\ncancel"):
            self.call("review", answers=action)
            self.assertNotIn("reviewed", self.files())
        previous = local.STATE.read_bytes()
        with patch("local_project.os.replace", side_effect=OSError):
            self.call("review", answers="confirm\nsave", code=2)
        self.assertEqual(previous, local.STATE.read_bytes())
        self.call("review", answers="edit\n401 404", code=2)
        self.call("review", answers="edit\n403\nsave")
        reviewed = self.files()["reviewed"]
        self.assertEqual([403], yaml.safe_load(reviewed.read_bytes())["bindings"][0]["allowed_statuses"])
        self.assertEqual(original, draft.read_bytes())
        reviewed.write_text("manual change")
        self.call("review", code=2)
        self.assertIn("reviewed", json.loads(self.call("status", code=1))["stale"])

    def test_agent_parity(self):
        self.init()
        self.assertIn("GET /health", self.call("draft", answers=self.owner))
        result = self.files()
        Path("agent").mkdir()
        with contextlib.chdir("agent"):
            self.init()
            Path("answers.json").write_text(json.dumps({
                "operation": {"method": "GET", "path": "/orders/{orderId}"}, "policy": "owner_only",
                "owner": {"role": "user", "tenant": "team"}, "peer": {"role": "user", "tenant": "team"},
                "denial_statuses": [404]}))
            self.call("draft", "--answers", "answers.json")
            for name in ("draft", "matrix", "readiness"):
                self.assertEqual((Path("..") / result[name]).read_bytes(), self.files()[name].read_bytes())

    def test_unknown_and_inventory(self):
        self.init()
        for answer in ("unknown", self.owner.replace("team", "unknown"), self.owner.replace("404", "") + "\n"):
            self.call("draft", answers=answer, code=2)
            self.assertNotIn("draft", self.files())
        self.call("draft", "--inventory")
        self.assertEqual(19, len(yaml.safe_load(self.files()["draft"].read_bytes())["bindings"]))
        self.call("review", answers="confirm", code=2)

    def test_state_guards(self):
        self.init()
        for version in (True, 2):
            data = {"version": version, "step": "init", "files": {"spec": local.reference(self.spec)}}
            local.STATE.write_text(json.dumps(data))
            self.call("status", code=2)
            self.assertEqual(data, json.loads(local.STATE.read_text()))
        local.STATE.unlink()
        local.STATE.symlink_to(self.spec)
        self.call("status", code=2)

    def test_explicit_shared_reader(self):
        self.init("orders-tenant")
        self.call("draft", "--shared-reader-role", "", code=2,
                  answers="tenant_shared_cross_denied\nuser\na\nuser\nb\n404")
        self.call("draft", "--shared-reader-role", "reader",
                  answers="tenant_shared_cross_denied\nuser\na\nuser\nb\n404")
        self.call("review", answers="confirm\nsave")
        data = yaml.safe_load(self.files()["reviewed"].read_bytes())
        self.assertEqual("same_tenant_peer", data["bindings"][0]["shared_reader"])

    def test_seven_reads(self):
        for name, policy, answers in [
            ("orders", "", self.owner), ("orders-query", "", self.owner),
            ("orders-tenant", "", "tenant_shared_cross_denied\nuser\na\nuser\nb\n404"),
            ("tenant-list", "tenant_list", "a\nuser\nyes"),
            ("field-visibility", "fields_detail", "1\na\nowner\nreader\nid description\nunitCost\nyes"),
            ("field-visibility", "fields_list", "0\na\nowner\nreader\nid description\nunitCost\nyes"),
            ("role-read", "admin_only", "a\n404\nyes"),
        ]:
            folder = Path(name + policy)
            folder.mkdir()
            with self.subTest(name=name, policy=policy), contextlib.chdir(folder):
                self.init(name)
                self.call("draft", *(["--policy", policy] if policy else []), answers=answers)
                self.call("review", answers="confirm\nsave")
                files = self.files()
                profile = yaml.safe_load(files["reviewed"].read_bytes())
                binding = profile["bindings"][0]
                self.assertEqual("confirmed", binding["review_state"])
                self.assertEqual([404] if binding["decision"] == "deny" else [200], binding["allowed_statuses"])
                self.assertFalse(profile["target"]["authorization_confirmed"])
                report = json.loads(files["readiness"].read_bytes())
                self.assertEqual(1, report["profile"]["counts"]["blocked"])
                self.assertNotIn("binding_review", report["profile"]["missing"])
