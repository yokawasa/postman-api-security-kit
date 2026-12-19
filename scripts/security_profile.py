#!/usr/bin/env python3
"""Offline Security Profile scaffolding, validation, and plan refinement.

No network access, credentials, live API calls, or Postman scripts.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator
import yaml

from plan_applicability import PlanningError, infer, operations, parse_yaml, candidate_match


class ProfileError(ValueError):
    """Invalid profile or inconsistent explicitly declared policy."""


def schema_validator(root: Path):
    path = root / "schema/security-profile.schema.json"
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
    except (OSError, ValueError) as exc:
        raise ProfileError(f"Invalid profile schema: {exc}") from exc
    return Draft202012Validator(schema)


def catalog(root: Path):
    index = parse_yaml(root / "catalog/catalog.yaml")
    return index, {item["id"]: parse_yaml(root / item["path"]) for item in index["tests"]}


def scaffold(spec: dict, root: Path) -> dict:
    index, definitions = catalog(root)
    plan = infer(spec, index, root)
    try:
        base_url = spec.get("servers", [{}])[0].get("url", "https://example.invalid")
    except (IndexError, AttributeError, TypeError):
        base_url = "https://example.invalid"
    profile = {
        "schema_version": "0.1.0",
        "target": {
            # No target is approved merely because it appears in OpenAPI.
            "base_url": base_url,
            "authorization_confirmed": False,
            "isolated_environment": False,
            "notes": "Review manually; do not store credentials or fixture IDs in this file."
        },
        "actors": {}, "resources": {}, "authorization": [],
        "workflows": {}, "bindings": []
    }
    for record in plan["results"]:
        definition = definitions[record["test_id"]]
        if not record["candidate_operations"]:
            continue
        for actor in definition["requires"]["actors"]:
            profile["actors"].setdefault(actor, {
                "role": "unreviewed", "tenant": None, "fixture": actor, "fixture_status": "missing"
            })
        for name in definition["requires"]["resources"]:
            profile["resources"].setdefault(name, {
                "owner_actor": None, "tenant": None, "fixture": name,
                "fixture_status": "missing", "protected_properties": []
            })
        # The first matching operation is a proposed association, not a policy.
        op = record["candidate_operations"][0]
        profile["bindings"].append({
            "test_id": record["test_id"],
            "operation": {"method": op["method"], "path": op["path"]},
            "actor": definition["attack"]["actor"],
            "resources": list(definition["requires"]["resources"]),
            "decision": definition["expected"]["decision"],
            "review_state": "proposed",
            "reason": "Structural OpenAPI candidate only; verify authorization and resource relationships."
        })
    return profile


def validate_profile(profile: dict, spec: dict, root: Path) -> list[str]:
    errors: list[str] = []
    for e in schema_validator(root).iter_errors(profile):
        errors.append(f"{'.'.join(map(str, e.path)) or '$'}: {e.message}")
    if errors:
        return errors

    _, definitions = catalog(root)
    known_operations = {(op["method"], op["path"]): op for op in operations(spec)}
    actors = profile["actors"]
    resources = profile["resources"]
    for name, resource in resources.items():
        if resource["owner_actor"] is not None and resource["owner_actor"] not in actors:
            errors.append(f"resources.{name}: unknown owner_actor")
    rules = set()
    for rule in profile["authorization"]:
        if rule["actor"] not in actors or rule["resource"] not in resources:
            errors.append(f"authorization: unknown actor/resource {rule['actor']}/{rule['resource']}")
        signature = (rule["actor"], rule["resource"], rule["operation"])
        if signature in rules:
            errors.append(f"authorization: duplicate rule {signature}")
        rules.add(signature)
    for name, flow in profile["workflows"].items():
        states = set(flow["states"])
        for transition in flow["transitions"]:
            if transition["from"] not in states or transition["to"] not in states:
                errors.append(f"workflows.{name}: transition references undefined state")
            if transition["actor"] not in actors:
                errors.append(f"workflows.{name}: unknown transition actor")
    seen = set()
    for binding in profile["bindings"]:
        ident = binding["test_id"]
        key = (ident, binding["operation"]["method"], binding["operation"]["path"])
        if key in seen:
            errors.append(f"bindings: duplicate test and operation {key}")
        seen.add(key)
        definition = definitions.get(ident)
        if definition is None:
            errors.append(f"bindings: unknown test ID {ident}")
            continue
        op_key = (binding["operation"]["method"], binding["operation"]["path"])
        if op_key not in known_operations:
            errors.append(f"bindings.{ident}: operation does not exist in OpenAPI")
        elif definition["generation"]["openapi"] != "unavailable":
            if not candidate_match(definition, known_operations[op_key]):
                errors.append(f"bindings.{ident}: operation does not match structural candidate rules")
        if binding["actor"] not in actors or binding["actor"] != definition["attack"]["actor"]:
            errors.append(f"bindings.{ident}: unknown or inconsistent attack actor")
        if not set(definition["requires"]["actors"]).issubset(actors):
            errors.append(f"bindings.{ident}: required actor fixtures are not declared")
        if not set(definition["requires"]["resources"]).issubset(binding["resources"]):
            errors.append(f"bindings.{ident}: required resources are absent from binding")
        if any(r not in resources for r in binding["resources"]):
            errors.append(f"bindings.{ident}: unknown resource")
        if binding["review_state"] == "confirmed":
            if binding["decision"] == "deny" and any(
                status < 400 or status >= 500 for status in binding.get("allowed_statuses", [])
            ):
                errors.append(f"bindings.{ident}: denial must use documented 4xx responses")
            if definition["family"] in ("AUTHZ-OBJ", "AUTHZ-TENANT"):
                for resource_name in binding["resources"]:
                    if resource_name not in resources:
                        continue
                    resource = resources[resource_name]
                    owner = resource["owner_actor"]
                    if owner is None or owner not in actors:
                        errors.append(f"bindings.{ident}: resource owner must be declared for object authorization")
                    elif owner == binding["actor"]:
                        errors.append(f"bindings.{ident}: actor cannot be the protected resource owner")
                    elif definition["family"] == "AUTHZ-TENANT":
                        tenant = actors[binding["actor"]]["tenant"]
                        if not tenant or not resource["tenant"] or tenant == resource["tenant"]:
                            errors.append(f"bindings.{ident}: cross-tenant actors and resources require distinct known tenants")
                    elif definition["family"] == "AUTHZ-OBJ":
                        if actors[owner]["tenant"] and resource["tenant"] and (
                            actors[owner]["tenant"] != resource["tenant"]
                        ):
                            errors.append(f"bindings.{ident}: declared resource tenant conflicts with owner tenant")
        if binding["decision"] != definition["expected"]["decision"]:
            errors.append(f"bindings.{ident}: decision conflicts with catalog scenario")
        if definition["requires"]["business_flow"] and binding["review_state"] == "confirmed":
            flow_name = binding.get("workflow")
            if flow_name not in profile["workflows"]:
                errors.append(f"bindings.{ident}: confirmed workflow is missing")
        if binding["review_state"] == "confirmed" and binding["decision"] in ("allow", "deny"):
            expected = f"{op_key[0]} {op_key[1]}"
            for resource in binding["resources"]:
                if not any(rule["actor"] == binding["actor"] and rule["resource"] == resource
                           and rule["operation"] == expected and rule["decision"] == binding["decision"]
                           for rule in profile["authorization"]):
                    errors.append(f"bindings.{ident}: confirmed authorization rule missing for {resource}")
    return errors


def refine(spec: dict, profile: dict, root: Path) -> dict:
    errors = validate_profile(profile, spec, root)
    if errors:
        raise ProfileError("; ".join(errors))
    index, definitions = catalog(root)
    plan = infer(spec, index, root)
    bindings = {}
    for row in profile["bindings"]:
        bindings.setdefault(row["test_id"], []).append(row)
    for row in plan["results"]:
        definition = definitions[row["test_id"]]
        matches = bindings.get(row["test_id"], [])
        row["profile_assessments"] = []
        for b in matches:
            missing = []
            if b["review_state"] == "not_applicable":
                status = "not_applicable"
            else:
                status = "blocked"
                if b["review_state"] != "confirmed":
                    missing.append("binding_review")
                if not profile["target"]["authorization_confirmed"]:
                    missing.append("target_authorization")
                if not profile["target"]["isolated_environment"]:
                    missing.append("isolated_environment")
                for name in definition["requires"]["actors"]:
                    if profile["actors"][name].get("fixture_status") != "verified":
                        missing.append(f"actor_fixture:{name}")
                for name in b["resources"]:
                    if profile["resources"][name]["fixture_status"] != "verified":
                        missing.append(f"resource_fixture:{name}")
                if definition["requires"]["business_flow"] and (
                    b.get("workflow") not in profile["workflows"] or
                    profile["workflows"][b["workflow"]]["review_state"] != "confirmed"
                ):
                    missing.append("confirmed_workflow")
                if definition["safety"]["mutates_state"] and not b.get("isolation_verified", False):
                    missing.append("mutation_isolation_review")
                if not missing:
                    status = "ready"
            row["profile_assessments"].append({
                "operation": b["operation"], "status": status,
                "unmet_requirements": sorted(set(missing)),
                "reason": b.get("reason", "Explicit profile binding"),
            })
        # Keep structural and policy results distinct: ready only applies to a
        # specific confirmed binding, never to the whole test family.
    plan["profile_version"] = profile["schema_version"]
    plan["profile_assessment_counts"] = {
        status: sum(a["status"] == status for row in plan["results"] for a in row["profile_assessments"])
        for status in ("ready", "blocked", "not_applicable")
    }
    plan["disclaimer"] = "Profile review metadata only: ready does not execute or prove a test passed."
    return plan


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Generate, validate and refine offline Security Profiles")
    parser.add_argument("action", choices=("init", "validate", "refine"))
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        spec = parse_yaml(args.spec)
        operations(spec)  # Fully validate consumed input before writing.
        if args.action == "init":
            result = scaffold(spec, args.root)
            serialized = yaml.safe_dump(result, sort_keys=False, allow_unicode=True)
        else:
            if args.profile is None:
                raise ProfileError("--profile is required for validate and refine")
            profile = parse_yaml(args.profile)
            errors = validate_profile(profile, spec, args.root)
            if errors:
                raise ProfileError("; ".join(errors))
            result = {"valid": True} if args.action == "validate" else refine(spec, profile, args.root)
            serialized = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(serialized, encoding="utf-8")
        else:
            sys.stdout.write(serialized)
        return 0
    except (PlanningError, ProfileError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
