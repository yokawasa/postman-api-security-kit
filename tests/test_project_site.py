"""Keep the Japanese project brief aligned with published sources."""
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from generate_postman import SUPPORTED_IDS


class Brief(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            self.ids.add(fields["id"])
        if tag == "a" and "href" in fields:
            self.links.append((fields["href"] or "").strip())


class ProjectSiteTests(unittest.TestCase):
    def test_anchor_without_link(self):
        brief = Brief()
        brief.feed('<a id="target"></a><a href="#target">Jump</a>')
        self.assertIn("target", brief.ids)
        self.assertEqual(["#target"], brief.links)
        brief.feed('<a href=""></a><a href></a><a href=" "></a>')
        self.assertEqual(["#target", "", "", ""], brief.links)

    def test_navigation(self):
        brief = Brief()
        brief.feed((ROOT / "site/index.html").read_text(encoding="utf-8"))
        repo = "https://github.com/yokawasa/postman-api-security-kit/"
        self.assertIn(repo + "blob/main/docs/ja/user-guide/external-pilot.md", brief.links)
        for link in brief.links:
            with self.subTest(link=link):
                self.assertTrue(link, "Empty href in project site")
                if link.startswith("#"):
                    self.assertIn(link[1:], brief.ids)
                for prefix in ("blob/main/", "tree/main/"):
                    if link.startswith(repo + prefix):
                        self.assertTrue((ROOT / link.removeprefix(repo + prefix)).exists())

    def test_catalog_and_template_counts(self):
        site = (ROOT / "site/index.html").read_text(encoding="utf-8")
        catalog = yaml.safe_load((ROOT / "catalog/catalog.yaml").read_bytes())
        total, supported = len(catalog["tests"]), len(SUPPORTED_IDS)
        self.assertLessEqual(set(SUPPORTED_IDS), {entry["id"] for entry in catalog["tests"]})
        self.assertIn(f">GET {supported}種</span>", site)
        stats = re.findall(r'<div class="stat(?: orange)?"><strong>(\d+)</strong>', site)
        self.assertEqual([total, supported, total - supported], list(map(int, stats)))
        self.assertIn(f">{total}件を定義</text>", site)

    def test_architecture_source(self):
        source = (ROOT / "docs/architecture.mmd").read_text(encoding="utf-8").strip()
        doc = (ROOT / "docs/architecture.md").read_text(encoding="utf-8")
        self.assertIn(f"```mermaid\n{source}\n```", doc)
