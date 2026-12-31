#!/usr/bin/env python3
"""Review Security Profile decisions and preview planned checks offline."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys

from generate_postman import SUPPORTED_IDS, generate, rule_id
from plan_applicability import operations, parse_yaml
from security_profile import ROLE_TEMPLATE, FIELD_TEMPLATES, LIST_TEMPLATE, validate_profile, ProfileError

ROOT = Path(__file__).resolve().parents[1]


def snapshot(spec, profile):
    # Validate before the generator inspects the target. Never serialize its package.
    errors = validate_profile(profile, spec, ROOT)
    if errors:
        raise ProfileError("; ".join(errors))
    manifest = generate(spec, profile, ROOT)["coverage-manifest.json"]
    rules = {(r["operation"], r["resource"], r["actor"]): r for r in profile["authorization"]}
    checks = {}
    oracles = {}
    for outcome in manifest["outcomes"]:
        if outcome["test_id"] not in SUPPORTED_IDS or outcome["status"] in ("unbound", "not_applicable"):
            continue
        binding = profile["bindings"][outcome["rule"]["binding_index"]]
        if len(binding["resources"]) != 1:
            continue
        operation = "{method} {path}".format(**binding["operation"])
        resource = binding["resources"][0]
        owner = profile["resources"][resource]["owner_actor"]
        legs = [(owner, "allow", "owner baseline"), (binding["actor"], "deny", "denial")]
        if binding["test_id"] == ROLE_TEMPLATE:
            legs = [("admin", "allow", "administrator baseline"), ("member", "deny", "member denial")]
        if binding["test_id"] == LIST_TEMPLATE:
            leg = "list scope" if binding["decision"] == "filtered" else "manual"
            legs = [(binding["actor"], binding["decision"], leg)]
        fields = binding["test_id"] in FIELD_TEMPLATES and binding["decision"] == "filtered"
        if fields:
            legs = [(owner, "allow", "owner baseline"), (binding["actor"], "filtered", "field visibility")]
        elif binding["test_id"] in FIELD_TEMPLATES:
            legs = [(binding["actor"], binding["decision"], "manual")]
        if "shared_reader" in binding:
            legs.append((binding["shared_reader"], "allow", "shared read"))
        for actor, decision, leg in legs:
            if actor is None:
                continue
            key = (operation, resource, actor)
            if decision != "allow" and "oracle" in binding:
                oracles.setdefault(key, {})[binding["test_id"]] = binding["oracle"]
            checks.setdefault(key, []).append({
                "test_id": outcome["test_id"],
                "leg": leg,
                "expected": decision,
                "statuses": ([200] if binding["test_id"] == ROLE_TEMPLATE else ["2xx"])
                            if decision == "allow" and not fields else sorted(binding.get("allowed_statuses", [])),
                "review": binding["review_state"],
                "preview": outcome["status"],
                "blockers": outcome.get("unmet_requirements", []),
            })
            if fields:
                checks[key][-1].update(visible=sorted(binding["visible_properties"]),
                                       protected=sorted(profile["resources"][resource]["protected_properties"]))

    rows = {}
    context = {}
    for key in rules.keys() | checks.keys():
        _, resource, actor = key
        subject = profile["actors"][actor]
        obj = profile["resources"][resource]
        rule = rules.get(key, {})
        decision = rule.get("decision", "undeclared")
        planned = sorted(checks.get(key, []), key=lambda c: (c["test_id"], c["leg"]))
        if decision in ("unknown", "undeclared"):
            gap = "policy needed"
        elif decision == "conditional" or (decision == "filtered" and not planned):
            gap = "manual check required"
        elif not planned:
            gap = "no matching template binding"
        elif any(c["expected"] != decision for c in planned):
            gap = "binding conflicts with policy"
        elif any(c["leg"] == "manual" for c in planned):
            gap = "manual check required"
        elif any(c["preview"] != "generated" for c in planned):
            gap = "check not generated"
        else:
            gap = "no execution evidence"
        # Compare references locally without including their values in either format.
        context[key] = {
            "actor_fixture": subject["fixture"],
            "resource_fixture": obj["fixture"],
            "protected_properties": sorted(obj.get("protected_properties", [])),
            "oracle": oracles.get(key, {}),
        }
        rows[key] = {
            "rule_id": rule_id(*key) if rule else None,
            "role": subject["role"], "tenant": subject["tenant"],
            "owner": obj["owner_actor"], "resource_tenant": obj["tenant"],
            "decision": decision, "notes": rule.get("notes", ""),
            "checks": planned, "gap": gap,
        }
    return rows, context


def differences(old, new, prior, context):
    # The decision already captures a rule appearing or disappearing at this key.
    fields = [field for field in new if field != "rule_id" and new[field] != old[field]]
    return fields + [field for field in context if context[field] != prior[field]]


def matrix(spec, profile, previous=None):
    current, context = snapshot(spec, profile)
    before, prior = snapshot(spec, previous) if previous is not None else ({}, {})
    rows = []
    for key in sorted(current.keys() | before.keys()):
        old, new = before.get(key), current.get(key)
        change = None
        changed_fields = []
        if previous is not None:
            if old is None:
                change = "added"
            elif new is None:
                change = "removed"
            else:
                changed_fields = differences(old, new, prior[key], context[key])
                change = "changed" if changed_fields else "unchanged"
        rows.append({"operation": key[0], "resource": key[1], "actor": key[2],
                     "previous": old, "current": new, "change": change, "changed_fields": changed_fields})
    declared = {rule["operation"] for rule in profile["authorization"]}
    known = {"{method} {path}".format(**op) for op in operations(spec)}
    return {"execution": "not_run", "rows": rows, "operations_without_rules": sorted(known - declared)}


def cell(value):
    # Keep arbitrary labels and policy notes inside one literal Markdown cell.
    text = "".join(ch if ch.isalnum() or ch in " /{}_(),?-" else f"&#{ord(ch)};"
                   for ch in " ".join(str(value).split())
                   if ch.isprintable() or ch in "\u200c\u200d")
    # Only retain literal underscores between identifier characters.
    return re.sub(r"(?<![a-zA-Z0-9])_|_(?![a-zA-Z0-9])", "&#95;", text)


def describe(row):
    if row is None:
        return "—"
    parts = [row["decision"]]
    if row["rule_id"]:
        parts.append(row["rule_id"])
    if row.get("notes"):
        parts.append(row["notes"])
    for check in row["checks"]:
        if "visible" in check:
            parts.append("Visible " + ", ".join(check["visible"]) + " / protected " + ", ".join(check["protected"]))
        codes = "/".join(map(str, check["statuses"])) or "unspecified"
        parts.append(f"{check['test_id']} {check['leg']} {codes} ({check['review']}, {check['preview']})")
    return " · ".join(cell(part) for part in parts)


def markdown(report):
    comparison = any(r["change"] for r in report["rows"])
    header = ["Operation", "Resource (owner, tenant)", "Actor (role, tenant)"]
    if comparison:
        header += ["Change", "Previous decision and checks"]
    header += ["Current decision and checks", "Gap"]
    lines = ["# Authorization matrix", "", "Offline preview only. No tests ran.", "",
             "| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
    for r in report["rows"]:
        def labels(name, fields):
            def label(row):
                return ", ".join(row[field] or "?" for field in fields)
            details = [label(row) for row in (r["previous"], r["current"]) if row]
            return cell(r[name]) + " (" + " → ".join(cell(v) for v in dict.fromkeys(details)) + ")"

        cells = [cell(r["operation"]), labels("resource", ("owner", "resource_tenant")),
                 labels("actor", ("role", "tenant"))]
        if comparison:
            fields = ", ".join(r["changed_fields"])
            cells += [r["change"] + (f" ({fields})" if fields else ""), describe(r["previous"])]
        current = r["current"]
        gap = current["gap"] if current else "removed"
        if current:
            blockers = sorted({b.split(":")[0] for c in current["checks"] for b in c["blockers"]})
            if blockers:
                gap += " (" + ", ".join(blockers) + ")"
        cells += [describe(current), gap]
        lines.append("| " + " | ".join(cells) + " |")
    if report["operations_without_rules"]:
        lines.extend(["", "## Operations without rules", ""])
        lines.extend("- " + cell(op) for op in report["operations_without_rules"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--profile", required=True, type=Path)
    parser.add_argument("--previous", type=Path, help="Earlier profile for the same OpenAPI document")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args(argv)
    try:
        report = matrix(parse_yaml(args.spec), parse_yaml(args.profile),
                        parse_yaml(args.previous) if args.previous else None)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(markdown(report) if args.format == "markdown" else json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    # The report has non-ASCII separators; do not depend on the locale when redirected.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
