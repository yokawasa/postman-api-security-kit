#!/usr/bin/env python3
"""Machine-readable offline profile readiness and safe proposed-only merging."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

import yaml

from plan_applicability import PlanningError, parse_yaml
from security_profile import ProfileError, refine, validate_profile


class ReviewError(ValueError):
    """Proposed changes conflict with verified or reviewed policy."""


def describe(spec: dict, profile: dict, root: Path) -> dict:
    report = refine(spec, profile, root)
    rows = []
    for row in report["results"]:
        for assessment in row["profile_assessments"]:
            rows.append({
                "test_id": row["test_id"],
                "operation": assessment["operation"],
                "status": assessment["status"],
                "unmet_requirements": assessment["unmet_requirements"],
                "structural_status": row.get("status"),
            })
    return {
        "format_version": "0.1.0",
        "ready_is_declarative": True,
        "target_authorization_verified_independently": False,
        "counts": report["profile_assessment_counts"],
        "bindings": rows,
        "notice": (
            "Profile flags do not prove human approval. A signed package/target "
            "approval is separately required by the execution runner."
        ),
    }


def safe_merge(current: dict, proposed: dict, spec: dict, root: Path) -> dict:
    for profile in (current, proposed):
        problems = validate_profile(profile, spec, root)
        if problems:
            raise ReviewError("Invalid input profile: " + "; ".join(problems))
    if current["schema_version"] != proposed["schema_version"]:
        raise ReviewError("Cannot merge different schema versions")
    for section in ("target", "workflows"):
        if current[section] != proposed[section]:
            raise ReviewError(f"Proposed {section} changes are not supported; review them separately")
    # Untrusted proposals cannot change the existing target or workflows.
    result = deepcopy(current)
    for group in ("actors", "resources"):
        for key, value in proposed[group].items():
            if key in result[group]:
                existing = result[group][key]
                # A draft's unreviewed role adds no information, so keep the existing declaration.
                if group == "actors" and value["role"] == "unreviewed" and value["fixture_status"] == "missing":
                    value = {**value, "role": existing["role"], "fixture_status": existing["fixture_status"]}
                if existing != value:
                    raise ReviewError(f"{group}.{key}: proposed replacement forbidden")
                continue
            if value["fixture_status"] != "missing":
                raise ReviewError(f"{group}.{key}: new fixture must be missing")
            result[group][key] = deepcopy(value)
    rule_keys = {
        (r["actor"], r["resource"], r["operation"]): r for r in result["authorization"]
    }
    for rule in proposed["authorization"]:
        key = (rule["actor"], rule["resource"], rule["operation"])
        if key in rule_keys:
            if rule_keys[key] != rule:
                raise ReviewError("Proposed authorization rule conflicts with existing policy")
        else:
            result["authorization"].append(deepcopy(rule))
            rule_keys[key] = rule
    binding_keys = {
        (b["test_id"], b["operation"]["method"], b["operation"]["path"]): b
        for b in result["bindings"]
    }
    for binding in proposed["bindings"]:
        key = (binding["test_id"], binding["operation"]["method"], binding["operation"]["path"])
        if key in binding_keys:
            if binding_keys[key] != binding:
                raise ReviewError("Existing binding cannot be silently updated")
        else:
            if binding["review_state"] != "proposed":
                raise ReviewError("New binding must remain proposed")
            result["bindings"].append(deepcopy(binding))
    errors = validate_profile(result, spec, root)
    if errors:
        raise ReviewError("Merged profile invalid: " + "; ".join(errors))
    return result


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Offline structured review of Security Profiles")
    p.add_argument("action", choices=("status", "merge-proposals"))
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument("--profile", type=Path, required=True)
    p.add_argument("--proposal", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    a = p.parse_args(argv)
    try:
        spec = parse_yaml(a.spec)
        current = parse_yaml(a.profile)
        if a.action == "status":
            if a.proposal is not None:
                raise ReviewError("status does not accept a proposed profile")
            result = json.dumps(describe(spec, current, a.root), indent=2) + "\n"
        else:
            if a.proposal is None or a.output is None:
                raise ReviewError("merge-proposals requires --proposal and --output")
            merged = safe_merge(current, parse_yaml(a.proposal), spec, a.root)
            result = yaml.safe_dump(merged, sort_keys=False, allow_unicode=True)
        if a.output:
            with a.output.open("x", encoding="utf-8") as f:
                f.write(result)
        else:
            sys.stdout.write(result)
        return 0
    except (ReviewError, PlanningError, ProfileError, OSError, ValueError, TypeError,
            KeyError, FileExistsError) as e:
        print("ERROR: " + str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
