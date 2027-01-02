"""Verify documentation navigation and detect broken local links."""
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_docs_links import validate


class DocumentationLinksTests(unittest.TestCase):
    def test_repository_links(self):
        self.assertEqual([], validate(ROOT))

    def test_missing_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "README.md").write_text("[Broken](docs/missing.md)\n", encoding="utf-8")
            self.assertTrue(any("missing target" in msg for msg in validate(root)))

    def test_onboarding_entry_points(self):
        top = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"[\u3000-\u30ff\u3400-\u9fff]", top))
        self.assertEqual(1, top.count("](docs/user-guide/README.md)"))
        self.assertNotRegex(top, r"\]\(docs/(?:ja/|user-guide/(?!README\.md))")
        for directory in ("docs", "docs/ja"):
            index = (ROOT / directory / "README.md").read_text(encoding="utf-8")
            self.assertEqual(1, index.count("](user-guide/README.md)"))
            self.assertNotRegex(index, r"\]\(user-guide/(?!README\.md)")

    def test_user_guide_language_pairs(self):
        english = ROOT / "docs/user-guide"
        japanese = ROOT / "docs/ja/user-guide"
        names = {path.name for path in english.glob("*.md")}
        self.assertEqual(names, {path.name for path in japanese.glob("*.md")})
        for directory in (english, japanese):
            index = (directory / "README.md").read_text(encoding="utf-8")
            for name in sorted(names - {"README.md"}):
                with self.subTest(directory=str(directory.relative_to(ROOT)), file=name):
                    self.assertIn(f"]({name})", index)
                    header = (directory / name).read_text(encoding="utf-8").splitlines()[:5]
                    if directory == english:
                        nav = f"[User Guide](README.md) · [Japanese](../ja/user-guide/{name})"
                    else:
                        nav = f"[ユーザーガイド](README.md) · [English](../../user-guide/{name})"
                    self.assertIn(nav, header)

    def test_shared_orders_walkthrough(self):
        pages = ["reviewing-security-profile.md", "generating-tests.md",
                 "running-tests.md", "interpreting-results.md"]
        for directory in ("docs/user-guide", "docs/ja/user-guide"):
            guide = ROOT / directory
            for entry in ("using-ai-agents.md", "your-openapi.md"):
                self.assertIn(f"]({pages[0]})", (guide / entry).read_text(encoding="utf-8"))
            for step, page in enumerate(pages, 2):
                text = (guide / page).read_text(encoding="utf-8")
                self.assertTrue(text.startswith(f"# {step}. "), page)
                sample = text.split('<a id="order-demo"></a>')[1]
                if step < 5:
                    self.assertIn(f"]({pages[step - 1]}#order-demo)", sample)

    def test_onboarding_command_pairs(self):
        blocks = re.compile(r"```(?:bash|json)\n(.*?)\n```", re.S)
        for name in ("authorization-matrix.md", "authorization-regression.md", "postman-reuse.md",
                     "installation.md", "getting-started.md", "using-ai-agents.md",
                     "external-pilot.md", "your-openapi.md", "reviewing-security-profile.md",
                     "manual-evaluation.md", "agent-skill.md"):
            with self.subTest(file=name):
                english = (ROOT / "docs/user-guide" / name).read_text(encoding="utf-8")
                japanese = (ROOT / "docs/ja/user-guide" / name).read_text(encoding="utf-8")
                self.assertEqual(blocks.findall(english), blocks.findall(japanese))


if __name__ == "__main__":
    unittest.main()
