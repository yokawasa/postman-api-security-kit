#!/usr/bin/env python3
"""Offline Security Profile scaffolding, validation, and plan refinement.

No network access, credentials, live API calls, or Postman scripts.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator
import yaml

from plan_applicability import PlanningError, infer, operations, parse_yaml, candidate_match


ROLE_TEMPLATE = "AUTHZ-FUNC-008"
FIELD_TEMPLATES = frozenset({"AUTHZ-PROP-005", "AUTHZ-PROP-006"})
LIST_TEMPLATE = "AUTHZ-TENANT-003"
# The owner succeeds and the other actor is denied.
READ_DENIAL_TEMPLATES = frozenset({"AUTHZ-OBJ-001", "AUTHZ-OBJ-004", "AUTHZ-TENANT-001"})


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


def valid_base_url(value):
    """Accept absolute HTTP(S) endpoints without credential-bearing URL parts."""
    if not isinstance(value, str) or any(c.isspace() or c in "{}\\" or ord(c) < 32 for c in value):
        return False
    try:
        url = urlsplit(value)
        return (url.scheme in ("http", "https") and bool(url.hostname)
                and url.username is None and url.password is None
                and not url.query and not url.fragment
                and (url.port is None or 0 < url.port <= 65535))
    except ValueError:
        return False


def scaffold(spec: dict, root: Path) -> dict:
    index, definitions = catalog(root)
    plan = infer(spec, index, root)
    try:
        base_url = spec.get("servers", [{}])[0].get("url", "https://example.invalid")
    except (IndexError, AttributeError, TypeError):
        base_url = "https://example.invalid"
    if not valid_base_url(base_url):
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
    # Actor and resource names can overlap; fixture aliases must not.
    used = set()
    for group in ("actors", "resources"):
        for name, fixture in profile[group].items():
            alias = fixture["fixture"]
            while alias in used:
                alias = f"{group}_{alias}"
            fixture["fixture"] = alias
            used.add(alias)
    return profile


def validate_profile(profile: dict, spec: dict, root: Path) -> list[str]:
    return _validate_profile(profile, spec, root)


def _validate_profile(profile, spec, root, definitions=None):
    errors: list[str] = []
    for e in schema_validator(root).iter_errors(profile):
        errors.append(f"{'.'.join(map(str, e.path)) or '$'}: {e.message}")
    if errors:
        return errors

    if definitions is None:
        _, definitions = catalog(root)
    known_operations = {(op["method"], op["path"]): op for op in operations(spec)}
    actors = profile["actors"]
    resources = profile["resources"]
    if not valid_base_url(profile["target"]["base_url"]):
        errors.append("target.base_url: absolute HTTP(S) URL without userinfo, query, fragment or templates required")
    aliases = set()
    for group in (actors, resources):
        for fixture in group.values():
            alias = fixture["fixture"]
            if alias in aliases:
                errors.append(f"duplicate fixture alias: {alias}")
            aliases.add(alias)
    operation_names = {f"{method} {path}" for method, path in known_operations}
    for name, resource in resources.items():
        if resource["owner_actor"] is not None and resource["owner_actor"] not in actors:
            errors.append(f"resources.{name}: unknown owner_actor")
    rules = {}
    for rule in profile["authorization"]:
        if rule["operation"] not in operation_names:
            errors.append(f"authorization: operation does not exist in OpenAPI: {rule['operation']}")
        if rule["actor"] not in actors or rule["resource"] not in resources:
            errors.append(f"authorization: unknown actor/resource {rule['actor']}/{rule['resource']}")
        signature = (rule["actor"], rule["resource"], rule["operation"])
        if signature in rules:
            errors.append(f"authorization: duplicate rule {signature}")
        rules[signature] = rule["decision"]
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
            if not candidate_match(definition, known_operations[op_key]) and not binding.get("structural_override", False):
                errors.append(f"bindings.{ident}: operation does not match structural candidate rules")
        if binding["actor"] not in actors or binding["actor"] != definition["attack"]["actor"]:
            errors.append(f"bindings.{ident}: unknown or inconsistent attack actor")
        if not set(definition["requires"]["actors"]).issubset(actors):
            errors.append(f"bindings.{ident}: required actor fixtures are not declared")
        if not set(definition["requires"]["resources"]).issubset(binding["resources"]):
            errors.append(f"bindings.{ident}: required resources are absent from binding")
        if any(r not in resources for r in binding["resources"]):
            errors.append(f"bindings.{ident}: unknown resource")
        if "shared_reader" in binding:
            peer = binding["shared_reader"]
            resource = binding["resources"][0]
            obj = resources.get(resource, {})
            owner = obj.get("owner_actor")
            tenant = obj.get("tenant")
            foreign = actors.get(binding["actor"], {}).get("tenant")
            operation = f"{op_key[0]} {op_key[1]}"
            if (ident != "AUTHZ-TENANT-001" or len(binding["resources"]) != 1
                    or binding["operation"]["method"] != "GET"):
                errors.append(f"bindings.{ident}: shared_reader requires a single tenant read ({operation})")
            elif (peer in (owner, binding["actor"]) or not tenant or tenant != tenant.strip()
                  or not foreign or foreign != foreign.strip() or foreign == tenant
                  or any(actors.get(name, {}).get("tenant") != tenant for name in (owner, peer))):
                errors.append(f"bindings.{ident}: shared_reader requires a distinct peer in the owner's known tenant ({operation})")
            elif any(rules.get((name, resource, operation)) != "allow" for name in (owner, peer)):
                errors.append(f"bindings.{ident}: shared_reader requires explicit owner and peer allow rules ({operation})")
        if ident == ROLE_TEMPLATE:
            report = resources.get("restricted_report", {})
            tenant = report.get("tenant")
            if op_key[0] != "GET" or binding["resources"] != ["restricted_report"]:
                errors.append(f"bindings.{ident}: require one GET report")
            if binding["review_state"] == "confirmed":
                if (not tenant or tenant.strip() != tenant or report.get("owner_actor") is not None
                        or any(actors.get(a, {}).get("role") != a or actors[a]["tenant"] != tenant
                               for a in ("admin", "member"))):
                    errors.append(f"bindings.{ident}: require admin and member roles and an ownerless report in one tenant")
                if rules.get(("admin", "restricted_report", "GET " + op_key[1])) != "allow":
                    errors.append(f"bindings.{ident}: require an explicit admin allow rule")
                if not binding.get("allowed_statuses") or set(binding["allowed_statuses"]) - {403, 404}:
                    errors.append(f"bindings.{ident}: require documented 403 or 404 denial")
        listing = ident == LIST_TEMPLATE and binding["decision"] == "filtered"
        fields = ident in FIELD_TEMPLATES and binding["decision"] == "filtered"
        if "visible_properties" in binding and not fields:
            errors.append(f"bindings.{ident}: visible_properties requires a filtered field template")
        if fields:
            resource = binding["resources"][0]
            obj = resources.get(resource, {})
            owner = obj.get("owner_actor")
            viewer = binding["actor"]
            tenant = obj.get("tenant")
            visible = set(binding.get("visible_properties", []))
            protected = set(obj.get("protected_properties", []))
            if op_key[0] != "GET" or len(binding["resources"]) != 1:
                errors.append(f"bindings.{ident}: field visibility requires one GET resource")
            if ("id" not in visible or not protected or visible & protected
                    or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) for k in visible | protected)):
                errors.append(f"bindings.{ident}: require visible id and disjoint visible and protected field names")
            if binding["review_state"] == "confirmed":
                if (owner == viewer or not tenant or tenant != tenant.strip()
                        or any(actors.get(a, {}).get("tenant") != tenant for a in (owner, viewer))
                        or rules.get((owner, resource, f"{op_key[0]} {op_key[1]}")) != "allow"
                        or binding.get("allowed_statuses") != [200]):
                    errors.append(f"bindings.{ident}: require a distinct allowed owner, same tenant and status 200")
        if listing and (op_key[0] != "GET" or len(binding["resources"]) != 1):
            errors.append(f"bindings.{ident}: filtered lists require one GET resource")
        if binding["review_state"] == "confirmed":
            if listing:
                scope = resources.get(binding["resources"][0], {})
                tenant = actors.get(binding["actor"], {}).get("tenant")
                if (not tenant or tenant.strip() != tenant or tenant != scope.get("tenant")
                        or scope.get("owner_actor") is not None or binding.get("allowed_statuses") != [200]):
                    errors.append(f"bindings.{ident}: expected tenant-scoped list without owner and status 200")
            if binding["decision"] == "deny" and any(
                status < 400 or status >= 500 for status in binding.get("allowed_statuses", [])
            ):
                errors.append(f"bindings.{ident}: denial must use documented 4xx responses")
            if not listing and definition["family"] in ("AUTHZ-OBJ", "AUTHZ-TENANT"):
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
        if not (listing or fields) and binding["decision"] != definition["expected"]["decision"]:
            errors.append(f"bindings.{ident}: decision conflicts with catalog scenario")
        if definition["requires"]["business_flow"] and binding["review_state"] == "confirmed":
            flow_name = binding.get("workflow")
            if flow_name not in profile["workflows"]:
                errors.append(f"bindings.{ident}: confirmed workflow is missing")
        if binding["review_state"] == "confirmed" and binding["decision"] in ("allow", "deny", "filtered"):
            expected = f"{op_key[0]} {op_key[1]}"
            for resource in binding["resources"]:
                if ident in READ_DENIAL_TEMPLATES and resource in resources:
                    owner = resources[resource]["owner_actor"]
                    baseline = rules.get((owner, resource, expected))
                    if baseline is not None and baseline != "allow":
                        errors.append(f"bindings.{ident}: owner baseline conflicts with authorization rule")
                if rules.get((binding["actor"], resource, expected)) != binding["decision"]:
                    errors.append(f"bindings.{ident}: confirmed authorization rule missing for {resource}")
    return errors


def refine(spec: dict, profile: dict, root: Path) -> dict:
    index, definitions = catalog(root)
    errors = _validate_profile(profile, spec, root, definitions)
    if errors:
        raise ProfileError("; ".join(errors))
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
                required_actors = set(definition["requires"]["actors"])
                if "shared_reader" in b:
                    required_actors.update((b["shared_reader"], profile["resources"][b["resources"][0]]["owner_actor"]))
                field_check = row["test_id"] in FIELD_TEMPLATES and b["decision"] == "filtered"
                if field_check:
                    owner = profile["resources"][b["resources"][0]]["owner_actor"]
                    if owner:
                        required_actors.add(owner)
                for name in required_actors:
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
                if row["test_id"] == ROLE_TEMPLATE and not b.get("isolation_verified"):
                    missing.append("role_fixture_isolation")
                if b["decision"] == "filtered" and not b.get("isolation_verified"):
                    missing.append("field_fixture_isolation" if field_check else "list_fixture_isolation")
                if definition["safety"]["mutates_state"] and not b.get("isolation_verified", False):
                    missing.append("mutation_isolation_review")
                if not missing:
                    status = "ready"
            row["profile_assessments"].append({
                "operation": b["operation"], "status": status,
                "unmet_requirements": sorted(set(missing)),
                "reason": b.get("reason", "Explicit profile binding"),
                "structural_override": b.get("structural_override", False),
                "structural_override_reason": b.get("structural_override_reason"),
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
    parser.add_argument("--force", action="store_true", help="Allow init to replace an existing output file")
    args = parser.parse_args(argv)
    try:
        if args.force and args.action != "init":
            raise ProfileError("--force is only supported for init")
        spec = parse_yaml(args.spec)
        operations(spec)  # Fully validate consumed input before writing.
        if args.action == "init":
            result = scaffold(spec, args.root)
            serialized = yaml.safe_dump(result, sort_keys=False, allow_unicode=True)
        else:
            if args.profile is None:
                raise ProfileError("--profile is required for validate and refine")
            profile = parse_yaml(args.profile)
            if args.action == "validate":
                errors = validate_profile(profile, spec, args.root)
                if errors:
                    raise ProfileError("; ".join(errors))
                result = {"valid": True}
            else:
                result = refine(spec, profile, args.root)
            serialized = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            mode = "x" if args.action == "init" and not args.force else "w"
            try:
                with args.output.open(mode, encoding="utf-8") as stream:
                    stream.write(serialized)
            except FileExistsError as exc:
                raise ProfileError("Output already exists; use init --force to replace it") from exc
        else:
            sys.stdout.write(serialized)
        return 0
    except (PlanningError, ProfileError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
