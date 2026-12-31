#!/usr/bin/env python3
"""Compare two OpenAPI and Security Profile pairs offline for pull request review."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import yaml

from authorization_matrix import cell, describe, differences, snapshot
from plan_applicability import operations, resolve
from review_postman import apply_review, read_json, worksheet


def requirements(spec):
    result = {}
    for op in operations(spec):
        item = resolve(spec["paths"][op["path"]], spec)
        security = item[op["method"].lower()].get("security", spec.get("security", []))
        # Alternatives and scopes are unordered. Keep names and scopes local.
        result["{method} {path}".format(**op)] = frozenset(
            frozenset((name, frozenset(scopes)) for name, scopes in alternative.items())
            for alternative in (security or [{}]))
    return result


def public_row(row):
    if not row:
        return None
    fields = ("test_id", "leg", "expected", "statuses", "review", "preview", "visible", "protected")
    checks = [{k: check[k] for k in fields if k in check} for check in row["checks"]]
    return {"decision": row["decision"], "rule_id": row["rule_id"],
            "checks": checks, "gap": row["gap"]}


def compare(old_spec, old_profile, spec, profile, selected=None):
    before, prior = snapshot(old_spec, old_profile)
    after, context = snapshot(spec, profile)
    base, head = requirements(old_spec), requirements(spec)
    security = {op for op in base.keys() & head.keys() if base[op] != head[op]}
    declared = {r["operation"] for r in profile["authorization"]}
    formerly = {r["operation"] for r in old_profile["authorization"]}
    missing = [{"operation": op, "reason": "new operation" if op not in base else
                "last rule removed" if op in formerly else "existing gap"}
               for op in sorted(head.keys() - declared)]
    changes, lost, questions = [], [], []
    for key in sorted(before.keys() | after.keys()):
        op, resource, actor = key
        label = dict(operation=op, resource=resource, actor=actor)
        old, new = before.get(key), after.get(key)
        if old and new:
            fields = differences(old, new, prior[key], context[key])
        else:
            fields = ["added" if new else "removed"]
        if op in security:
            fields.append("security")
        if new and new["gap"] != "no execution evidence":
            questions.append(dict(label, gap=new["gap"], existing=bool(old and old["gap"] == new["gap"])))
        if not fields:
            continue
        changes.append(dict(label, fields=fields, previous=public_row(old), current=public_row(new),
                            revisit=(selected or {}).get(old["rule_id"], []) if old else []))
        remaining = {(c["test_id"], c["leg"]): c for c in new["checks"]} if new else {}
        for check in old["checks"] if old else []:
            ident = check["test_id"], check["leg"]
            current = remaining.get(ident)
            if not current or (check["preview"] == "generated" and current["preview"] != "generated"):
                lost.append(dict(label, test_id=ident[0], leg=ident[1], previous=check["preview"],
                                 current=current["preview"] if current else "removed"))
    return dict(execution="not_run", added_operations=sorted(head.keys() - base.keys()),
                removed_operations=sorted(base.keys() - head.keys()), security_changed=sorted(security),
                operations_without_rules=missing, changes=changes, lost_checks=lost, questions=questions)


def markdown(report):
    lines = ["## Authorization review", "", "Offline comparison. No tests ran.",
             "Record the reason for intentional changes and name the reviewer for unresolved gaps."]

    def section(title, items):
        lines.extend(["", f"### {title} ({len(items)})", ""])
        lines.extend("- " + item for item in items)

    def label(row):
        return " · ".join(cell(row[k]) for k in ("operation", "resource", "actor"))

    section("Operation changes", [title + " " + cell(op)
                                  for key, title in (("added_operations", "Added"),
                                                     ("removed_operations", "Removed"),
                                                     ("security_changed", "Security requirements changed"))
                                  for op in report[key]])
    section("Operations without rules", [cell(r["operation"]) + " — " + r["reason"]
                                         for r in report["operations_without_rules"]])
    section("Lost checks", [f"{label(r)} — {cell(r['test_id'])} {r['leg']} ({r['previous']} → {r['current']})"
                            for r in report["lost_checks"]])
    lines.extend(["", f"### Changed rows ({len(report['changes'])})", ""])
    if report["changes"]:
        lines.extend(["| Operation · resource · actor | Fields | Before | After | Revisit previous Postman checks |",
                      "| --- | --- | --- | --- | --- |"])
    for row in report["changes"]:
        links = ", ".join(cell(c["request"] + " / " + c["event"]) for c in row["revisit"])
        cells = [label(row), cell(", ".join(row["fields"])), describe(row["previous"]),
                 describe(row["current"]), links or "—"]
        lines.append("| " + " | ".join(cells) + " |")
    section("Open questions", [f"{label(r)} — {r['gap']} ({'existing' if r['existing'] else 'new or changed'})"
                               for r in report["questions"]])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("previous-spec", "previous-profile", "spec", "profile"):
        parser.add_argument("--" + flag, required=True, type=Path)
    parser.add_argument("--previous-collection", type=Path)
    parser.add_argument("--previous-review", type=Path)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args(argv)
    if bool(args.previous_collection) != bool(args.previous_review):
        parser.error("Supply --previous-collection and --previous-review together")
    try:
        base = args.previous_spec.read_bytes(), args.previous_profile.read_bytes()
        selected = {}
        if args.previous_review:
            sheet = worksheet(*base, args.previous_collection.read_bytes())
            apply_review(sheet, read_json(args.previous_review.read_bytes()))
            for rule in sheet["rules"]:
                selected[rule["rule_id"]] = [
                    {"request": c["request"], "event": c["event"]}
                    for c in rule["candidates"] if c["review"] == "reuse"
                ]
        inputs = [yaml.safe_load(data) for data in (*base, args.spec.read_bytes(), args.profile.read_bytes())]
        if not all(isinstance(value, dict) for value in inputs):
            raise ValueError
        report = compare(*inputs, selected=selected)
        print(markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError, OverflowError, yaml.YAMLError):
        print("Check both OpenAPI and profile pairs and any previous Collection and review.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
