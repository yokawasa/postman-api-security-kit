#!/usr/bin/env python3
"""Plan fixture work and review existing Postman v2.1 checks offline."""
from __future__ import annotations

import argparse
import hashlib
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlsplit

import yaml

from authorization_matrix import cell
from generate_postman import COLLECTION_SCHEMA, rule_id
from plan_applicability import operations
from security_profile import validate_profile

ROOT = Path(__file__).resolve().parents[1]
PARAM = re.compile(r"\{[^{} /]+\}")
HOST = re.compile(
    r"(localhost|(?:[a-z0-9-]+\.)+[a-z][a-z0-9-]*|\{\{[^{} /]+\}\}|[0-9.]+)"
    r"(?::([0-9]+|\{\{[^{} /]+\}\}))?", re.IGNORECASE)
ACTIONS = {"missing": "prepare", "configured": "verify", "verified": "recheck before reuse"}


def require(ok):
    if not ok:
        raise ValueError("Invalid review data")


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def read_json(data):
    return json.loads(data, object_pairs_hook=unique_object)


def checks(node, location="root", inherited=()):
    """Yield request positions and applicable script positions, never their contents."""
    require(isinstance(node, dict))
    events = node.get("event", [])
    require(isinstance(events, list))
    active = list(inherited)
    for index, event in enumerate(events, 1):
        require(isinstance(event, dict))
        if event.get("listen") != "test" or event.get("disabled", False) is not False:
            continue
        script = event.get("script")
        if not isinstance(script, dict):
            continue
        lines = script.get("exec", [])
        if isinstance(lines, str):
            lines = [lines]
        if isinstance(lines, list) and any(isinstance(line, str) and line.strip() for line in lines):
            active.append(f"{location}#{index}")
    if "request" in node:
        require("item" not in node and location != "root")
        yield location, node["request"], active
        return
    require(isinstance(node.get("item"), list))
    for i, child in enumerate(node["item"], 1):
        yield from checks(child, f"{location}.{i}", active)


def path_segments(url):
    if isinstance(url, dict):
        parts = url.get("path")
        if isinstance(parts, list):
            segments = [v.get("value") if isinstance(v, dict) else v for v in parts]
            if not all(isinstance(v, str) and "/" not in v for v in segments):
                return None
        elif isinstance(parts, str):
            segments = parts.removeprefix("/").split("/")
        elif parts is None:
            return path_segments(url.get("raw")) if isinstance(url.get("raw"), str) else None
        else:
            return None
        raw = url.get("raw")
        if raw and (not isinstance(raw, str) or path_segments(raw) != segments):
            return None
        return segments
    if not isinstance(url, str):
        return None
    host, slash, rest = url.partition("/")
    authority = HOST.fullmatch(host)
    if slash and authority:
        name, port = authority.groups()
        if re.fullmatch(r"[0-9.]+", name):
            try:
                IPv4Address(name)
            except ValueError:
                return None
        elif name.count(".") == 1 and not port and not name.startswith("{{"):
            # A bare two-label host is indistinguishable from a file such as report.json.
            return None
        url = "/" + rest
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if url.startswith("//") or not (url.startswith("/") or (parsed.scheme in ("http", "https") and parsed.netloc)):
        return None
    return parsed.path.removeprefix("/").split("/")


def match(request, routes):
    if isinstance(request, str):
        request = {"method": "GET", "url": request}
    if not isinstance(request, dict) or not isinstance(request.get("method"), str):
        return None
    parts = path_segments(request.get("url"))
    if parts is None or any(p in (".", "..") or "\\" in p for p in parts):
        return None
    method = request["method"].upper()
    matches = []
    for operation, pattern in routes.get((method, len(parts)), []):
        if all(bool(p) if PARAM.fullmatch(s) else s == p for s, p in zip(pattern, parts)):
            if not any(PARAM.fullmatch(s) for s in pattern):
                return operation
            matches.append(operation)
    return matches[0] if len(matches) == 1 else None


def worksheet(spec_data, profile_data, collection_data=None):
    spec, profile = yaml.safe_load(spec_data), yaml.safe_load(profile_data)
    require(isinstance(spec, dict) and isinstance(profile, dict))
    require(not validate_profile(profile, spec, ROOT))
    sources = [spec_data, profile_data]
    fixtures = []
    for group in ("actors", "resources"):
        for name, item in sorted(profile[group].items()):
            status = item["fixture_status"]
            fixtures.append({"kind": group, "name": name, "status": status,
                             "action": ACTIONS[status], "seconds": None})
    rules = []
    by_operation = {}
    for rule in profile["authorization"]:
        op, resource, actor = rule["operation"], rule["resource"], rule["actor"]
        row = {"rule_id": rule_id(op, resource, actor), "operation": op, "resource": resource,
               "actor": actor, "decision": rule["decision"], "candidates": []}
        rules.append(row)
        if rule["decision"] != "unknown":
            by_operation.setdefault(op, []).append(row)
    unmatched = []
    if collection_data is not None:
        sources.append(collection_data)
        collection = read_json(collection_data)
        require(isinstance(collection, dict) and isinstance(collection.get("info"), dict))
        require(collection["info"].get("schema") == COLLECTION_SCHEMA)
        routes = {}
        for op in operations(spec):
            pattern = op["path"].removeprefix("/").split("/")
            key = op["method"], len(pattern)
            routes.setdefault(key, []).append((op["method"] + " " + op["path"], pattern))
        pairs = 0
        for location, request, events in checks(collection):
            operation = match(request, routes)
            targets = by_operation.get(operation, [])
            if not events or not targets:
                if not operation:
                    reason = "no unique operation"
                else:
                    reason = "no reviewable rule" if events else "no test script"
                unmatched.append({"request": location, "reason": reason})
                continue
            pairs += len(events) * len(targets)
            require(pairs <= 50000)
            for row in targets:
                for event in events:
                    row["candidates"].append({"request": location, "event": event, "review": "pending"})
    return {"version": 1, "source_sha256": [hashlib.sha256(data).hexdigest() for data in sources],
            "fixtures": fixtures, "rules": rules, "unmatched": unmatched}


def apply_review(sheet, edited):
    """Only timing and review choices are editable. Rebuild every other field."""
    require(isinstance(edited, dict))
    for current, saved in zip(sheet["fixtures"], edited["fixtures"], strict=True):
        seconds = saved["seconds"]
        require(seconds is None or type(seconds) is int and seconds >= 0)
        current["seconds"] = seconds
    for rule, saved in zip(sheet["rules"], edited["rules"], strict=True):
        for candidate, entry in zip(rule["candidates"], saved["candidates"], strict=True):
            require(entry["review"] in ("pending", "reuse", "reject"))
            candidate["review"] = entry["review"]
    require(json.dumps(sheet, sort_keys=True) == json.dumps(edited, sort_keys=True))


def measure(sheet):
    for item in sheet["fixtures"]:
        if item["seconds"] is not None:
            continue
        # A terminal prompt needs control characters removed, not Markdown escapes.
        name = "".join(c if c.isprintable() else "?" for c in item["name"])
        label = f'{item["kind"]} / {name} / {item["action"]}'
        print(f"{label} — Enter to start, s to skip", file=sys.stderr)
        if input().strip():
            continue
        start = time.monotonic()
        print("Press Enter when finished.", file=sys.stderr)
        input()
        item["seconds"] = round(time.monotonic() - start)


def report(sheet):
    elapsed = [f["seconds"] for f in sheet["fixtures"] if f["seconds"] is not None]
    mapped = sum(any(c["review"] == "reuse" for c in r["candidates"]) for r in sheet["rules"])
    return {"collection_supplied": len(sheet["source_sha256"]) == 3,
            "execution": "not_run", "approval_granted": False, "mapped_rules": mapped,
            "recorded_seconds": sum(elapsed) if elapsed else None,
            "untimed_fixtures": len(sheet["fixtures"]) - len(elapsed), **sheet}


def markdown(data):
    total = data["recorded_seconds"]
    lines = ["# Postman reuse review", "", "Planning only. No execution, approval or test results.",
             "", "## Fixture preparation", "",
             f"Recorded seconds: {total if total is not None else 'unknown'}. Untimed fixtures: {data['untimed_fixtures']}.",
             "", "| Kind | Profile name | Status | Action | Seconds |", "| --- | --- | --- | --- | --- |"]
    for f in data["fixtures"]:
        seconds = f["seconds"] if f["seconds"] is not None else "—"
        lines.append(f'| {f["kind"]} | {cell(f["name"])} | {f["status"]} | {f["action"]} | {seconds} |')
    if not data["collection_supplied"]:
        return "\n".join(lines + ["", "No Collection supplied. Fixture preparation only."])
    lines += ["", "## Existing checks", "", f"Rules selected for reuse: {data['mapped_rules']} of {len(data['rules'])}.",
              "", "| Rule | Operation | Actor | Resource | Decision | Request / event / review |",
              "| --- | --- | --- | --- | --- | --- |"]
    for r in data["rules"]:
        links = [f'{c["request"]} / {c["event"]} / {c["review"]}' for c in r["candidates"]]
        label = "policy needed" if r["decision"] == "unknown" else "no candidate"
        fields = [cell(r[k]) for k in ("rule_id", "operation", "actor", "resource", "decision")]
        lines.append("| " + " | ".join(fields + ["<br>".join(links) or label]) + " |")
    if data["unmatched"]:
        lines += ["", "## Unmatched requests", ""]
        lines.extend(f'- {r["request"]} — {r["reason"]}' for r in data["unmatched"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--profile", required=True, type=Path)
    parser.add_argument("--collection", type=Path, help="Local Collection v2.1 JSON export")
    parser.add_argument("--review", type=Path, help="Apply a previously saved worksheet")
    parser.add_argument("--save", type=Path, help="Create a new private worksheet for review")
    parser.add_argument("--time", action="store_true", help="Interactively time untimed fixtures")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args(argv)
    if args.time and not args.save:
        parser.error("--time requires --save to retain completed measurements")
    try:
        sheet = worksheet(args.spec.read_bytes(), args.profile.read_bytes(),
                          args.collection.read_bytes() if args.collection else None)
        if args.review:
            apply_review(sheet, read_json(args.review.read_bytes()))
        if args.save:
            interrupted = None
            try:
                fd = os.open(args.save, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                raise
            except OSError:
                print("Could not create the worksheet. Check that its directory exists and is writable.",
                      file=sys.stderr)
                return 1
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                try:
                    if args.time:
                        measure(sheet)
                except (KeyboardInterrupt, EOFError, OSError, UnicodeError) as exc:
                    interrupted = type(exc).__name__
                finally:
                    json.dump(sheet, out, indent=2)
                    out.write("\n")
            if interrupted:
                print(f"Timing interrupted ({interrupted}). Resume with --review, --time and a new --save path.", file=sys.stderr)
                return 1
        data = report(sheet)
        print(markdown(data) if args.format == "markdown" else json.dumps(data, indent=2))
    except FileExistsError:
        print("Worksheet already exists. Choose a new path.", file=sys.stderr)
        return 1
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError, EOFError, yaml.YAMLError):
        print("Check the spec, profile, Collection v2.1 and worksheet. Changed inputs require a fresh review.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
