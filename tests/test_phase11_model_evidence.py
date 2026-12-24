"""Synthetic event tests. No client calls."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from phase11_model_evidence import extract

SID = "11111111-1111-4111-8111-111111111111"
MODEL = "claude-sonnet-4-6"


def turn():
    return [
        dict(type="system", subtype="init", session_id=SID, model=MODEL),
        dict(type="assistant", session_id=SID, message=dict(
            role="assistant", type="message", id="msg_test", model=MODEL,
            content=[dict(type="text", text="private payload")])),
        dict(type="result", session_id=SID, subtype="success", is_error=False,
             modelUsage={MODEL: {"inputTokens": 10}}),
    ]


def encode(rows):
    return "\n".join(map(json.dumps, rows)).encode()


class ModelEvidenceTests(unittest.TestCase):
    def test_minimal_record(self):
        raw = encode(turn())
        record = extract("claude-code", MODEL, raw, SID)
        self.assertEqual(record["response_model"], MODEL)
        self.assertEqual(record["turn_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertNotIn("private payload", str(record))
        self.assertNotIn(SID, str(record))

    def test_fail_closed(self):
        for mutate in (lambda r: r.pop(1), lambda r: r.pop(),
                       lambda r: r[1]["message"].pop("model"),
                       lambda r: r[1]["message"].update(model="<synthetic>"),
                       lambda r: r[1].update(session_id="other"),
                       lambda r: r[-1].update(is_error=True),
                       lambda r: r[-1]["modelUsage"].update(other={}),
                       lambda r: r.insert(1, dict(r[1], message=dict(r[1]["message"], model="other")))):
            rows = turn()
            mutate(rows)
            with self.assertRaises(ValueError):
                extract("claude-code", MODEL, encode(rows))
        with self.assertRaises(ValueError):
            extract("claude-code", MODEL, encode(turn()), "different")
        with self.assertRaises(ValueError):
            extract("codex", "gpt-6.3-astra", encode([dict(type="turn.completed", model="gpt-6.3-astra")]))
