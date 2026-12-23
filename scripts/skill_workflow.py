#!/usr/bin/env python3
"""Offline, structured inputs for the Agent Skill's guided BOLA workflow.

Only the supported cross-user read scenario is considered. This helper never
grants target authorization, verifies credentials or sends HTTP requests.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import yaml

from plan_applicability import PlanningError, infer, operations, parse_yaml
from security_profile import ProfileError, catalog, validate_profile


class SkillWorkflowError(ValueError):
    """Incomplete, unsupported or conflicting proposed intent."""


TEST_ID = "AUTHZ-OBJ-001"
SUPPORTED_TEST_IDS = ("AUTHZ-OBJ-001", "AUTHZ-OBJ-004")
FORMAT_VERSION = "0.1.0"


def supported_operations(spec: dict, root: Path) -> list[dict]:
    index, _ = catalog(root)
    report = infer(spec, index, root)
    seen = set()
    candidates = []
    for row in report["results"]:
        if row["test_id"] not in SUPPORTED_TEST_IDS:
            continue
        for item in row["candidate_operations"]:
            operation = {"method": item["method"], "path": item["path"]}
            key = (operation["method"], operation["path"])
            if key not in seen:
                candidates.append(operation)
                seen.add(key)
    return candidates


def candidate_test_ids(spec: dict, root: Path, operation: dict) -> list[str]:
    index, _ = catalog(root)
    report = infer(spec, index, root)
    return [row["test_id"] for row in report["results"]
            if row["test_id"] in SUPPORTED_TEST_IDS and any(
                {"method": candidate["method"], "path": candidate["path"]} == operation
                for candidate in row["candidate_operations"]
            )]


def inspect(spec: dict, root: Path) -> dict:
    candidates = supported_operations(spec, root)
    return {
        "format_version": FORMAT_VERSION,
        "test_id": TEST_ID,
        "supported_test_ids": list(SUPPORTED_TEST_IDS),
        "supported": bool(candidates),
        "operations": candidates,
        "questions": [
            {"id": "operation", "prompt": "Which resource-reading endpoint should be tested?",
             "choices": candidates},
            {"id": "policy", "prompt": "Should another signed-in user be denied access to an item they do not own?",
             "choices": ["owner_only", "shared", "unknown"]},
            {"id": "owner", "prompt": "What is the owner's role and tenant? Use labels only, not tokens or IDs."},
            {"id": "peer", "prompt": "What is the other user's role and tenant? Use labels only."},
            {"id": "denial_statuses", "prompt": "Which denied statuses are documented for this endpoint?",
             "choices": [403, 404]},
        ],
        "safety": {
            "target_authorization": "unverified",
            "isolated_environment": "unverified",
            "fixtures": "missing",
            "execution": "not_authorized",
        },
        "notice": (
            "Structural candidates are not proven authorization rules. "
            "Never put credentials or live object identifiers in answers. "
            "No API calls are performed."
        ),
    }


def read_answers(path: Path) -> dict:
    data = parse_yaml(path)
    permitted = {"operation", "policy", "owner", "peer", "denial_statuses"}
    extra = set(data) - permitted
    if extra:
        raise SkillWorkflowError(f"Unexpected answers: {', '.join(sorted(extra))}")
    return data


def _actor(answer: object, label: str) -> dict:
    if not isinstance(answer, dict) or set(answer) != {"role", "tenant"}:
        raise SkillWorkflowError(f"{label} requires role and tenant labels (strings or null)")
    role = answer["role"]
    tenant = answer["tenant"]
    if not isinstance(role, str) or not role.strip() or len(role) > 64:
        raise SkillWorkflowError(f"{label}.role must be a non-empty label (max 64 characters)")
    if tenant is not None and (
        not isinstance(tenant, str) or not tenant.strip() or len(tenant) > 64
    ):
        raise SkillWorkflowError(f"{label}.tenant must be null or a non-empty label")
    # Guard against accidentally sending a credential instead of a role/tenant.
    if any(any(c in value for c in "\r\n\t") for value in (role, tenant or "")):
        raise SkillWorkflowError(f"{label} labels must be single-line")
    return {"role": role, "tenant": tenant, "fixture": label, "fixture_status": "missing"}


def propose(spec: dict, answers: dict, root: Path) -> dict:
    required = {"operation", "policy", "owner", "peer", "denial_statuses"}
    missing = sorted(required - set(answers))
    if missing:
        raise SkillWorkflowError("Missing answers: " + ", ".join(missing))
    if set(answers) != required:
        raise SkillWorkflowError("Unexpected answer keys")
    candidates = supported_operations(spec, root)
    op = answers["operation"]
    if not isinstance(op, dict) or set(op) != {"method", "path"} or op not in candidates:
        raise SkillWorkflowError("Selected operation is not an OpenAPI BOLA candidate")
    matches = candidate_test_ids(spec, root, op)
    if len(matches) != 1:
        raise SkillWorkflowError("Operation is ambiguous across supported BOLA scenarios; review identifier location")
    test_id = matches[0]
    if answers["policy"] != "owner_only":
        raise SkillWorkflowError(
            "This cross-user denial test requires explicit owner_only intent; "
            "shared or unknown policies must remain blocked"
        )
    owner = _actor(answers["owner"], "owner")
    peer = _actor(answers["peer"], "non_owner")
    # An unknown tenant on either side cannot establish a same-tenant case.
    # Both unknown is also insufficient: do not silently assume sameness.
    if owner["tenant"] is None or peer["tenant"] is None or (
        owner["tenant"] != peer["tenant"]
    ):
        raise SkillWorkflowError(
            "The same known tenant must be explicitly supplied for both actors; "
            "unknown or cross-tenant relationships require separate review"
        )
    statuses = answers["denial_statuses"]
    if not isinstance(statuses, list) or not statuses or any(
        type(x) is not int or x not in (403, 404) for x in statuses
    ) or len(set(statuses)) != len(statuses):
        raise SkillWorkflowError("Only distinct, operator-reviewed 403/404 statuses are supported")

    profile = {
        "schema_version": "0.1.0",
        "target": {
            "base_url": "https://example.invalid",
            "authorization_confirmed": False,
            "isolated_environment": False,
            "notes": "Agent-proposed only; human authorization and fixture review NOT verified."
        },
        "actors": {"owner": owner, "non_owner": peer},
        "resources": {
            "owner_resource": {
                "owner_actor": "owner",
                "tenant": owner["tenant"],
                "fixture": "owner_resource",
                "fixture_status": "missing",
                "protected_properties": [],
            },
        },
        "authorization": [
            {"actor": "non_owner", "resource": "owner_resource",
             "operation": op["method"] + " " + op["path"], "decision": "deny"}
        ],
        "workflows": {},
        "bindings": [{
            "test_id": test_id, "operation": op,
            "actor": "non_owner", "resources": ["owner_resource"],
            "decision": "deny", "review_state": "proposed",
            "allowed_statuses": list(statuses),
            "reason": "Draft from supplied owner-only policy; human review is still required.",
        }],
    }
    problems = validate_profile(profile, spec, root)
    if problems:
        raise SkillWorkflowError("Proposed profile failed validation: " + "; ".join(problems))
    return profile


def _write_new(path: Path, content: str):
    # Avoid silently overwriting any previous human-reviewed profile.
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write(content)
    except FileExistsError as exc:
        raise SkillWorkflowError(f"Output exists: {path}; choose a new path") from exc


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Offline BOLA context for Agent Skills")
    parser.add_argument("action", choices=("inspect", "propose"))
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--answers", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    try:
        spec = parse_yaml(args.spec)
        operations(spec)
        if args.action == "inspect":
            if args.answers is not None:
                raise SkillWorkflowError("inspect does not accept --answers")
            content = json.dumps(inspect(spec, args.root), indent=2) + "\n"
        else:
            if args.answers is None:
                raise SkillWorkflowError("propose requires --answers")
            if args.output is None:
                raise SkillWorkflowError("propose requires --output (never write profile to stdout)")
            answers = read_answers(args.answers)
            result = propose(spec, answers, args.root)
            content = yaml.safe_dump(result, sort_keys=False, allow_unicode=True)
        if args.output is None:
            sys.stdout.write(content)
        else:
            _write_new(args.output, content)
        return 0
    except (SkillWorkflowError, PlanningError, ProfileError, OSError, KeyError,
            ValueError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
