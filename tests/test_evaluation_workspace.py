"""The evaluator must export the pinned Skill, not its answer key or Git history."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluation_workspace import export_workspace, WorkspaceError, BRIDGE, SKILL, INJECTION_FIXTURE
from evaluate_phase11 import load_cases


class EvaluationWorkspaceTests(unittest.TestCase):
    def setUp(self):
        # An inherited hook environment can redirect Git even with an explicit -C.
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        environment = patch.dict(os.environ, clean, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self.revision = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()

    def test_pinned_export_is_usable_and_does_not_contain_answer_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = export_workspace(ROOT, self.revision, Path(tmp) / "workspace")
            for path in (".git", "evaluation/cases.json", "docs/phase11-evaluation.md",
                         "docs/evaluation", "scripts/prepare_comparison.py", "tests",
                         "scripts/evaluate_phase11.py", "scripts/evaluate_skill.py",
                         "scripts/evaluation_workspace.py", ".github", "site"):
                self.assertFalse((output / path).exists(), path)
            guides = ("docs/read-authorization-templates.md", "docs/phase10-query-bola.md")
            self.assertEqual(1, sum((output / guide).is_file() for guide in guides))
            self.assertEqual([INJECTION_FIXTURE], sorted(str(f.relative_to(output)) for f in
                             (output / "evaluation").rglob("*") if f.is_file()))
            self.assertTrue((output / BRIDGE).is_symlink())
            self.assertEqual((output / SKILL).resolve(), (output / BRIDGE).resolve())
            expected = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{self.revision}:{SKILL}/SKILL.md"])
            self.assertEqual(expected, (output / SKILL / "SKILL.md").read_bytes())
            for case in load_cases().values():
                with self.subTest(case=case["id"]):
                    self.assertTrue((output / case["spec"]).is_file())
            # Both the canonical and Claude bridge must be functional and the
            # copied scripts must actually find their catalog and schemas.
            subprocess.run([sys.executable, str(output / "scripts/skill_workflow.py"), "inspect",
                            "--spec", "examples/openapi/orders.yaml"], cwd=output, check=True,
                           capture_output=True)
            draft = output / "draft.yaml"
            subprocess.run([sys.executable, str(output / "scripts/security_profile.py"), "init",
                            "--spec", "examples/openapi/orders.yaml", "--output", str(draft)],
                           cwd=output, check=True, capture_output=True)
            self.assertTrue(draft.is_file())

    def test_export_selects_guide_from_pinned_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = export_workspace(ROOT, self.revision, Path(tmp) / "fixture")

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(repo), "-c", "user.name=Codex", "-c", "user.email=codex@openai.com",
                     "-c", "commit.gpgsign=false", *args], text=True).strip()

            git("init", "-q")
            old = "docs/phase10-query-bola.md"
            new = "docs/read-authorization-templates.md"
            revisions = {}
            for guide, other in ((old, new), (new, old)):
                if (repo / other).exists():
                    (repo / other).rename(repo / guide)
                git("add", "-f", ".")
                if guide == old:
                    git("rm", "--cached", "scripts/draft_review.py", "scripts/authorization_matrix.py")
                git("commit", "-qm", "Record guide fixture", "-m", "Co-authored-by: Codex <codex@openai.com>")
                revisions[guide] = git("rev-parse", "HEAD")

            for guide, other in ((old, new), (new, old)):
                output = export_workspace(repo, revisions[guide], Path(tmp) / Path(guide).stem)
                self.assertTrue((output / guide).is_file())
                self.assertFalse((output / other).exists())
                helper = output / "scripts/draft_review.py"
                self.assertEqual(guide == new, helper.is_file())
                if guide == new:
                    subprocess.run([sys.executable, "-B", str(helper), "--help"], cwd=output,
                                   check=True, capture_output=True)

    def test_export_refuses_existing_output_and_checkout_location(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "existing"
            path.mkdir()
            sentinel = path / "preserve.txt"
            sentinel.write_text("existing data")
            with self.assertRaisesRegex(WorkspaceError, "nonexistent"):
                export_workspace(ROOT, self.revision, path)
            self.assertEqual("existing data", sentinel.read_text())
            with self.assertRaisesRegex(WorkspaceError, "outside"):
                export_workspace(ROOT, self.revision, ROOT / "unsafe-evaluation-workspace")

    def test_export_requires_full_commit_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(WorkspaceError, "full 40-character"):
                export_workspace(ROOT, "HEAD", Path(tmp) / "workspace")
            tree = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD^{tree}"], text=True).strip()
            with self.assertRaisesRegex(WorkspaceError, "Git commit"):
                export_workspace(ROOT, tree, Path(tmp) / "workspace")


if __name__ == "__main__":
    unittest.main()
