"""Offline checks, including synthetic Claude stream events."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_skill as check
from test_phase11_readonly import MODEL, encode, ro, stream


class SkillCheckTests(unittest.TestCase):
    def test_default_stays_offline(self):
        output = io.StringIO()
        with patch.object(check, "probe") as probe, redirect_stdout(output):
            self.assertEqual(0, check.main([]))
            probe.assert_not_called()
        self.assertIn("unverified", output.getvalue())

    def test_copy_and_broken_link(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            source = root / check.SKILL
            bridge = root / check.BRIDGE
            shutil.copytree(check.ROOT / check.SKILL, source)
            shutil.copytree(source, bridge)
            self.assertEqual(check.layout(check.ROOT), check.layout(root))
            metadata = bridge / "references/.DS_Store"
            metadata.write_bytes(b"metadata")
            (source / ".DS_Store").write_bytes(b"metadata")
            self.assertEqual(check.layout(check.ROOT), check.layout(root))
            metadata.unlink()
            metadata.symlink_to(source / "SKILL.md")
            with self.assertRaises(ValueError):
                check.layout(root)
            metadata.unlink()
            stale = bridge / "references/old.md"
            stale.write_text("obsolete")
            with self.assertRaises(ValueError):
                check.layout(root)
            stale.unlink()
            (bridge / "SKILL.md").write_text("stale")
            with self.assertRaises(ValueError):
                check.layout(root)
            shutil.rmtree(bridge)
            bridge.symlink_to(root / "missing")
            with self.assertRaises(OSError):
                check.layout(root)

    def test_listing_is_insufficient(self):
        rows = stream(True, probe=False)
        self.assertEqual("verified", check.verify(encode(rows), MODEL, check.ROOT))
        self.assertEqual("sample read unverified", check.verify(encode(rows[:3]+rows[-1:]), MODEL, check.ROOT))
        with self.assertRaises(ValueError):
            check.verify(encode(rows[:1]+rows[3:]), MODEL, check.ROOT)
        rows[2]["message"]["content"][0]["is_error"] = True
        with self.assertRaises(ValueError):
            check.verify(encode(rows), MODEL, check.ROOT)
        rows[0]["skills"] = []
        self.assertEqual("not listed", check.verify(encode(rows), MODEL, check.ROOT))

    def test_local_read_evidence(self):
        rows = stream(True, probe=False)
        args = rows[3]["message"]["content"][0]["input"]
        args["file_path"] = str(ro.vm.WORKSPACE / check.SAMPLE)
        with self.assertRaises(ValueError):
            check.verify(encode(rows), MODEL, check.ROOT)
        args["file_path"] = str(check.ROOT / check.SAMPLE)
        self.assertEqual("verified", check.verify(encode(rows), MODEL, check.ROOT))

    def test_probe_scope_and_output(self):
        def client(cmd, **kwargs):
            work = kwargs["cwd"]
            self.assertEqual(str(work / ".agents"), cmd[cmd.index("--plugin-dir")+1])
            self.assertEqual(["--no-session-persistence", "--", check.PROMPT], cmd[-3:])
            self.assertIn("--restricted", cmd)
            self.assertIn("Read,Skill", cmd)
            self.assertIn("Skill(run)", cmd)
            self.assertNotIn("api-security-testing", cmd[-1])
            self.assertEqual(6, sum(p.is_file() for p in work.rglob("*")))
            return check.subprocess.CompletedProcess(cmd, 0, stdout=b"private failure")

        output = io.StringIO()
        with patch("subprocess.run", side_effect=client) as run, redirect_stdout(output):
            self.assertEqual(2, check.main(["--claude-model", MODEL]))
        run.assert_called_once()
        self.assertNotIn("private failure", output.getvalue())

    def test_changed_sample_blocks_client(self):
        with patch.object(check, "SAMPLE_SHA256", "changed"), patch("subprocess.run") as client:
            with self.assertRaises(ValueError):
                check.probe(MODEL, check.layout(check.ROOT))
            client.assert_not_called()
