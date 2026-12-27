#!/usr/bin/env python3
"""Offline, structured inputs for the Agent Skill's guided BOLA workflow.

This helper drafts cross-user and cross-tenant reads only. It never
grants target authorization, verifies credentials or sends HTTP requests.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

import yaml

from plan_applicability import PlanningError, infer, operations, parse_yaml
from security_profile import ProfileError, catalog, validate_profile


class SkillWorkflowError(ValueError):
    """Incomplete, unsupported or conflicting proposed intent."""


TENANT_ID = "AUTHZ-TENANT-001"
TENANT_POLICY = "tenant_shared_cross_denied"
SUPPORTED_TEST_IDS = ("AUTHZ-OBJ-001", "AUTHZ-OBJ-004", TENANT_ID)
FORMAT_VERSION = "0.2.0"
MISSING_LABELS = frozenset({
    "unknown", "unreviewed", "tbd", "?", "-", "none", "null", "n/a", "unknown_tenant",
    "unknown_role", "未定", "不明", "未確認", "未設定",
})


def guided_candidates(spec: dict, root: Path) -> list[dict]:
    index, _ = catalog(root)
    candidates = {}
    for row in infer(spec, index, root)["results"]:
        ident = row["test_id"]
        if ident not in SUPPORTED_TEST_IDS:
            continue
        for item in row["candidate_operations"]:
            path = item["path"]
            location = "query" if ident == "AUTHZ-OBJ-004" else "path"
            evidence = item["identifier_evidence"]
            if set(evidence) != {location} or len(evidence[location]) != 1:
                continue
            name = evidence[location][0]
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                continue
            plain = path.replace("{" + name + "}", "", 1) if location == "path" else path
            if (location == "path" and plain == path) or any(c in plain for c in "{}?#"):
                continue
            candidates.setdefault((item["method"], path), []).append(ident)
    return [{"operation": {"method": method, "path": path}, "test_ids": ids}
            for (method, path), ids in candidates.items()]


def inspect(spec: dict, root: Path) -> dict:
    matches = guided_candidates(spec, root)
    candidates = [item["operation"] for item in matches]
    policies = ["owner_only", "shared", "unknown"]
    policy_prompt = ("Which rule applies? Choose owner_only for exclusive owner access, "
                     "shared for general sharing or unknown for unresolved policy.")
    if any(TENANT_ID in item["test_ids"] for item in matches):
        policies.append(TENANT_POLICY)
        policy_prompt += (f" Choose {TENANT_POLICY} only for same-tenant sharing with foreign denial "
                          f"where {TENANT_ID} is listed for the selected operation.")
    return {
        "format_version": FORMAT_VERSION,
        "candidates": matches,
        "supported_test_ids": list(SUPPORTED_TEST_IDS),
        "supported": bool(candidates),
        "operations": candidates,
        "questions": [
            {"id": "operation", "prompt": "Which resource-reading endpoint should be tested?",
             "choices": candidates},
            {"id": "policy", "prompt": policy_prompt,
             "choices": policies},
            {"id": "owner", "prompt": "What is the owner's role and tenant? Use labels only, not tokens or IDs."},
            {"id": "peer", "prompt": "Supply role and tenant labels for the peer (foreign user for cross-tenant denial)."},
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
            "Manually check tenant labels for lookalike characters before relying on them. "
            "No API calls are performed."
        ),
    }


class AnswerLoader(yaml.SafeLoader):
    """Reject conflicting answers instead of silently keeping the last one."""

    def construct_mapping(self, node, deep=False):
        if isinstance(node, yaml.MappingNode) and any(
            key.tag == "tag:yaml.org,2002:merge" for key, _ in node.value
        ):
            raise SkillWorkflowError("YAML merge keys are unsupported. Write each answer explicitly.")
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise SkillWorkflowError("Duplicate answer key")
        return result


def read_answers(path: Path) -> dict:
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=AnswerLoader)
    except SkillWorkflowError:
        raise
    except (yaml.YAMLError, RecursionError, ValueError, KeyError, IndexError,
            AttributeError, TypeError, OverflowError) as exc:
        raise SkillWorkflowError("Invalid answers file") from exc
    if not isinstance(data, dict):
        raise SkillWorkflowError("Answers must be a mapping")
    permitted = {"operation", "policy", "owner", "peer", "denial_statuses"}
    extra = set(data) - permitted
    if extra:
        raise SkillWorkflowError(f"Unexpected answers: {', '.join(sorted(extra))}")
    return data


def _label_key(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold()


def _actor(answer: object, label: str) -> dict:
    if not isinstance(answer, dict) or set(answer) != {"role", "tenant"}:
        raise SkillWorkflowError(f"{label} requires role and tenant labels")
    for key, value in answer.items():
        if (not isinstance(value, str) or not value or len(value) > 64
                or value != value.strip() or not value.isprintable()
                or _label_key(value) in MISSING_LABELS):
            raise SkillWorkflowError(f"{label}.{key} requires a known single-line label (max 64 characters)")
        # Reject invisible fillers and variation selectors, preserving ordinary vowel signs.
        for char in _label_key(value):
            if (char in "\u034f\u115f\u1160\u17b4\u17b5\u2800\U00016fe4" or "\ufe00" <= char <= "\ufe0f"
                    or "\U000e0100" <= char <= "\U000e01ef" or "\u180b" <= char <= "\u180f"):
                raise SkillWorkflowError("Use labels without invisible fillers or variation selectors")
    return {**answer, "fixture": label, "fixture_status": "missing"}


def propose(spec: dict, answers: dict, root: Path) -> dict:
    required = {"operation", "policy", "owner", "peer", "denial_statuses"}
    missing = sorted(required - set(answers))
    if missing:
        raise SkillWorkflowError("Missing answers: " + ", ".join(missing))
    if set(answers) != required:
        raise SkillWorkflowError("Unexpected answer keys")
    policy = answers["policy"]
    if policy not in ("owner_only", TENANT_POLICY):
        raise SkillWorkflowError("Require owner_only or explicit sharing within and denial across tenants")
    tenant_case = policy == TENANT_POLICY
    op = answers["operation"]
    eligible = [ident for item in guided_candidates(spec, root) if item["operation"] == op
                for ident in item["test_ids"] if (ident == TENANT_ID) == tenant_case]
    if len(eligible) != 1:
        raise SkillWorkflowError("No unambiguous supported operation for this policy and identifier")
    test_id = eligible[0]
    actor = "foreign_tenant_user" if tenant_case else "non_owner"
    resource = "tenant_resource" if tenant_case else "owner_resource"
    owner = _actor(answers["owner"], "owner")
    peer = _actor(answers["peer"], actor)
    # Exact agreement establishes sameness. Cosmetic differences alone
    # cannot establish distinct tenants. Never rewrite the supplied labels.
    if tenant_case:
        if _label_key(owner["tenant"]).split() == _label_key(peer["tenant"]).split():
            raise SkillWorkflowError("Cross-tenant denial requires distinct tenant labels")
    elif owner["tenant"] != peer["tenant"]:
        raise SkillWorkflowError("Owner-only denial requires matching tenant labels")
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
        "actors": {"owner": owner, actor: peer},
        "resources": {
            resource: {
                "owner_actor": "owner",
                "tenant": owner["tenant"],
                "fixture": resource,
                "fixture_status": "missing",
                "protected_properties": [],
            },
        },
        "authorization": [
            {"actor": actor, "resource": resource,
             "operation": op["method"] + " " + op["path"], "decision": "deny"}
        ],
        "workflows": {},
        "bindings": [{
            "test_id": test_id, "operation": op,
            "actor": actor, "resources": [resource],
            "decision": "deny", "review_state": "proposed",
            "allowed_statuses": list(statuses),
            "reason": ("Shared within tenant, denied across tenants. Human review required."
                       if tenant_case else "Draft from supplied owner-only policy; human review is still required."),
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
