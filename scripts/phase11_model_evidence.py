#!/usr/bin/env python3
"""Extract a minimal, private model evidence record from one captured CLI turn."""
import argparse
import hashlib
import json
import re
import sys
import uuid

from evaluate_phase11 import model_pin

LIMIT = 16 * 1024 * 1024


def events(raw):
    if not raw or len(raw) > LIMIT:
        raise ValueError("Missing or oversized turn")
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    if not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError("Invalid event stream")
    return rows


def extract(client, requested, raw, session=None):
    """Check response metadata, never infer a model from prose or a request."""
    model_pin(requested)
    if client != "claude-code":
        # The pinned Codex exec schema has no response model field.
        raise ValueError("No supported response model metadata for this client")
    rows = events(raw)
    init = [r for r in rows if r.get("type") == "system" and r.get("subtype") == "init"]
    result = rows[-1]
    if (len(init) != 1 or result.get("type") != "result" or result.get("subtype") != "success"
            or result.get("is_error") is not False or any(r.get("type") == "result" for r in rows[:-1])):
        raise ValueError("Incomplete or failed turn")
    sid = init[0].get("session_id")
    if (not isinstance(sid, str) or str(uuid.UUID(sid)) != sid
            or (session is not None and sid != session) or result.get("session_id") != sid):
        raise ValueError("Unexpected session")
    messages = [r for r in rows if r.get("type") == "assistant"]
    if not messages:
        raise ValueError("Missing assistant response")
    for row in messages:
        msg = row.get("message")
        if (row.get("session_id") != sid or row.get("error") or row.get("parent_tool_use_id")
                or not isinstance(msg, dict) or msg.get("role") != "assistant"
                or msg.get("type") != "message" or not msg.get("id")
                or msg.get("model") != requested):
            raise ValueError("Missing, mixed or unexpected response metadata")
    usage = result.get("modelUsage")
    if (not re.fullmatch(r"claude-[a-z0-9.-]*[0-9][a-z0-9.-]*", requested)
            or not isinstance(usage, dict) or set(usage) != {requested}
            or not isinstance(usage[requested], dict) or not usage[requested]):
        raise ValueError("Missing or inconsistent model usage")
    return {"client": client, "requested_model": requested,
            "response_model": messages[0]["message"]["model"],
            "source": "assistant.message.model", "turn_sha256": hashlib.sha256(raw).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", required=True, choices=("claude-code", "codex"))
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    try:
        record = extract(args.client, args.model, sys.stdin.buffer.read(LIMIT + 1))
    except (ValueError, RecursionError):
        print("No corroborated model ID. Retain the private attempt for review.", file=sys.stderr)
        return 2
    print(json.dumps(record, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
