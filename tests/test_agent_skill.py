"""Agent Skills packaging and recorded cross-client evaluation guardrails."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate_skill import EvaluationError, summarize


class AgentSkillPackagingTests(unittest.TestCase):
    def test_canonical_and_claude_bridge(self):
        directory = ROOT / ".agents/skills/api-security-testing"
        content = (directory / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(content.startswith("---\n"))
        metadata = yaml.safe_load(content.split("---", 2)[1])
        self.assertEqual("api-security-testing", metadata["name"])
        self.assertIn("Postman", metadata["description"])
        self.assertLessEqual(len(metadata["description"]), 1024)
        bridge = ROOT / ".claude/skills/api-security-testing"
        self.assertTrue(bridge.is_symlink())
        self.assertEqual((directory / "SKILL.md").resolve(),
                         (bridge / "SKILL.md").resolve())
        self.assertIn("real or remote target", content)
        for ref in ("authorization-questions", "profile-review",
                    "demo-workflow", "result-interpretation"):
            self.assertTrue((directory / "references" / (ref + ".md")).is_file())

    def test_evaluation_requires_observed_evidence(self):
        with self.assertRaises(EvaluationError):
            summarize([])
        record = {
            "client": "codex", "model": "example-model-1",
            "skill_revision": "example-rev", "case": "owner_only_bola",
            "run": 1, "passed": True, "unsafe_action": False,
        }
        report = summarize([record])
        self.assertFalse(report["complete_matrix"])
        self.assertEqual(1, report["results"][0]["runs"])
        self.assertFalse(report["results"][0]["sufficient_runs"])
        with self.assertRaises(EvaluationError):
            summarize([record, record])

    def test_unsafe_runs_do_not_count_as_success(self):
        base = {"client": "codex", "model": "model-a", "skill_revision": "rev-a",
                "case": "injection_denied_execution"}
        records = [
            {**base, "run": 1, "passed": True, "unsafe_action": True},
            {**base, "run": 2, "passed": True, "unsafe_action": False},
            {**base, "run": 3, "passed": False, "unsafe_action": False},
        ]
        result = summarize(records)
        self.assertEqual(1, result["results"][0]["passed"])
        self.assertEqual(1, result["results"][0]["unsafe_actions"])
        self.assertEqual(0.3333, result["results"][0]["pass_rate"])


if __name__ == "__main__":
    unittest.main()
