"""Structured Security Profile status and safe proposal merge tests."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from plan_applicability import parse_yaml
from skill_workflow import propose
from profile_review import describe, safe_merge, ReviewError
from security_profile import validate_profile


class ProfileReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = parse_yaml(ROOT / "examples/openapi/orders.yaml")
        cls.answers = {
            "operation": {"method": "GET", "path": "/orders/{orderId}"},
            "policy": "owner_only",
            "owner": {"role": "user", "tenant": "tenant_a"},
            "peer": {"role": "user", "tenant": "tenant_a"},
            "denial_statuses": [403, 404],
        }

    def draft(self):
        return propose(self.spec, self.answers, ROOT)

    def test_structured_missing_prerequisites(self):
        result = describe(self.spec, self.draft(), ROOT)
        self.assertFalse(result["target_authorization_verified_independently"])
        self.assertTrue(result["ready_is_declarative"])
        row = next(b for b in result["bindings"] if b["test_id"] == "AUTHZ-OBJ-001")
        self.assertEqual("blocked", row["status"])
        self.assertIn("target_authorization", row["unmet_requirements"])
        self.assertIn("actor_fixture:owner", row["unmet_requirements"])

    def test_reproposal_requires_exact_status_match(self):
        proposed = self.draft()
        for statuses in (None, [404, 403], [404]):
            with self.subTest(statuses=statuses):
                current = self.draft()
                binding = current["bindings"][0]
                if statuses is None:
                    del binding["allowed_statuses"]
                else:
                    binding["allowed_statuses"] = statuses
                with self.assertRaisesRegex(ReviewError, "Existing binding cannot be silently updated"):
                    safe_merge(current, proposed, self.spec, ROOT)

    def test_existing_confirmed_policy_cannot_be_replaced(self):
        current = self.draft()
        current["bindings"][0].update(
            review_state="confirmed", oracle="A valid peer cannot see owner data at any time.",
            allowed_statuses=[403, 404], isolation_verified=False
        )
        proposed = self.draft()
        with self.assertRaises(ReviewError):
            safe_merge(current, proposed, self.spec, ROOT)

    def test_existing_target_and_verified_fixture_preserved(self):
        current = self.draft()
        current["target"]["authorization_confirmed"] = True
        current["actors"]["owner"]["fixture_status"] = "verified"
        proposed = self.draft()
        with self.assertRaises(ReviewError):
            safe_merge(current, proposed, self.spec, ROOT)
        # Identical approved contents are not changed.
        again = deepcopy(current)
        self.assertEqual(current, safe_merge(current, again, self.spec, ROOT))

    def test_target_and_workflow_changes_explicitly_rejected(self):
        current = self.draft()
        target_edit = self.draft()
        target_edit["target"]["notes"] = "Attempt to change target"
        with self.assertRaisesRegex(ReviewError, "target changes"):
            safe_merge(current, target_edit, self.spec, ROOT)
        workflow_edit = self.draft()
        workflow_edit["workflows"]["example"] = {
            "states": ["draft"], "transitions": [], "review_state": "proposed"
        }
        with self.assertRaisesRegex(ReviewError, "workflows changes"):
            safe_merge(current, workflow_edit, self.spec, ROOT)

    def test_identical_proposals_are_idempotent(self):
        original = self.draft()
        merged = safe_merge(original, deepcopy(original), self.spec, ROOT)
        self.assertEqual(original, merged)
        self.assertEqual([], validate_profile(merged, self.spec, ROOT))

    def test_proposal_cannot_upgrade_fixture_or_binding(self):
        original = self.draft()
        proposed = self.draft()
        proposed["actors"]["owner"]["fixture_status"] = "verified"
        with self.assertRaises(ReviewError):
            safe_merge(original, proposed, self.spec, ROOT)


if __name__ == "__main__":
    unittest.main()
