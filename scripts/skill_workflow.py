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
from security_profile import ProfileError, catalog, refine, validate_profile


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
    return _guided(infer(spec, index, root))


def _guided(plan):
    candidates = {}
    for row in plan["results"]:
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
            # Candidates are copied onto command lines. Leave out paths with shell syntax.
            if not re.fullmatch(r"[\w.~{}/:@,=+-]+", path):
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
    operation = op["method"] + " " + op["path"]
    profile["authorization"].append({
        "actor": "owner", "resource": resource, "operation": operation, "decision": "allow",
    })
    if tenant_case:
        # Sharing is explicit, but no third identity or role has been supplied.
        profile["actors"]["same_tenant_peer"] = {
            "role": "unreviewed", "tenant": owner["tenant"],
            "fixture": "same_tenant_peer", "fixture_status": "missing",
        }
        profile["authorization"].append({
            "actor": "same_tenant_peer", "resource": resource, "operation": operation, "decision": "allow",
        })
    problems = validate_profile(profile, spec, root)
    if problems:
        raise SkillWorkflowError("Proposed profile failed validation: " + "; ".join(problems))
    return profile


def readiness(spec, root, profile=None):
    """Count operations, catalog definitions and bindings separately."""
    plan = (infer(spec, catalog(root)[0], root) if profile is None
            else refine(spec, profile, root))
    candidates = _guided(plan)
    structural = {row["test_id"] for row in plan["results"] if row["candidate_operations"]}
    matched = sorted({name for item in candidates for name in item["test_ids"]})
    steps = []
    report = {
        "format_version": "0.1.0",
        "operations_analyzed": plan["total_operations"],
        "catalog_definitions": plan["total_tests"],
        "structural_definitions": len(structural),
        "guided_operations": len(candidates),
        "matching_template_ids": matched,
        "candidates": candidates,
        "profile": None,
        "next_steps": steps,
        "execution": "not_authorized",
        "notice": "Offline declarations only. No generation, API calls or verified approval.",
    }
    if not candidates:
        steps.append("No guided read found. Review scope manually before drafting.")
    if profile is None:
        if candidates:
            steps.append("Choose a listed operation and clarify who may read it.")
        steps.append("Supply a matching profile to check review and fixture requirements.")
        return report

    pending = set()
    fixtures = set()
    rows = []
    positions = {(b["test_id"], b["operation"]["method"], b["operation"]["path"]): i
                 for i, b in enumerate(profile["bindings"])}
    unmatched, excluded = [], []
    for i, item in enumerate(candidates):
        op = item["operation"]
        indices = [positions.get((name, op["method"], op["path"])) for name in item["test_ids"]]
        bindings = [profile["bindings"][j] for j in indices if j is not None]
        if not bindings:
            unmatched.append(i)
        elif all(b["review_state"] == "not_applicable" for b in bindings):
            excluded.append(i)
    for row in plan["results"]:
        for assessment in row["profile_assessments"]:
            op = assessment["operation"]
            missing = set()
            for requirement in assessment["unmet_requirements"]:
                kind = requirement.partition(":")[0]
                missing.add(kind)
                if kind in ("actor_fixture", "resource_fixture"):
                    fixtures.add(requirement)
            pending.update(missing)
            rows.append({"index": positions[row["test_id"], op["method"], op["path"]],
                         "test_id": row["test_id"], "status": assessment["status"],
                         "missing": sorted(missing)})
    counts = plan["profile_assessment_counts"]
    report["profile"] = {
        "counts": counts,
        "unbound_candidate_indices": unmatched,
        "excluded_only_candidate_indices": excluded,
        "missing": sorted(pending),
        "review_required": sum("binding_review" in b["missing"] for b in rows),
        "unverified_fixtures": len(fixtures),
        "bindings": sorted(rows, key=lambda b: b["index"]),
    }
    if unmatched:
        steps.append("Clarify the access rule for listed operations without a matching binding.")
    elif not rows:
        steps.append("No bindings. Review the intended operations and access rules.")
    if excluded:
        steps.append("Check the intended scope for operations with only excluded bindings.")
    if pending & {"binding_review", "confirmed_workflow"}:
        steps.append("Review proposed rules and required workflows with the API owner.")
    if fixtures:
        steps.append("Check disposable actor and resource fixtures locally.")
    if pending & {"target_authorization", "isolated_environment", "mutation_isolation_review"}:
        steps.append("Confirm authorization and isolation independently before any execution.")
    if counts["ready"]:
        steps.append("Preview generation separately. Profile readiness does not guarantee template support.")
    elif rows and not counts["blocked"] and not excluded:
        steps.append("All bindings are excluded. Verify the reviewed scope.")
    return report


def readiness_text(report):
    lines = ["API test readiness (offline)",
             f"Operations analyzed: {report['operations_analyzed']}",
             f"Catalog definitions with structural matches: {report['structural_definitions']} of {report['catalog_definitions']}",
             f"Guided operations: {report['guided_operations']}",
             "Matching template IDs: " + (", ".join(report["matching_template_ids"]) or "none")]
    profile = report["profile"]
    unbound = set(profile["unbound_candidate_indices"]) if profile else set()
    excluded = set(profile["excluded_only_candidate_indices"]) if profile else set()
    for index, item in enumerate(report["candidates"]):
        op = item["operation"]
        suffix = " (no matching binding)" if index in unbound else ""
        if index in excluded:
            suffix = " (only excluded bindings)"
        lines.append(f"  {op['method']} {json.dumps(op['path'])}  " + ", ".join(item["test_ids"]) + suffix)
    if profile is None:
        lines.append("Profile: not supplied. Review and fixture counts unknown.")
    else:
        lines.append("Bindings: " + ", ".join(f"{k}={v}" for k, v in profile["counts"].items()))
        lines.append(f"Pending binding reviews: {profile['review_required']}")
        lines.append(f"Distinct unverified fixtures: {profile['unverified_fixtures']}")
        if profile["missing"]:
            lines.append("Missing: " + ", ".join(profile["missing"]))
            lines.append("Use --json for details by binding index.")
    lines.extend("- " + step for step in report["next_steps"])
    return "\n".join(lines + [report["notice"]])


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
    parser.add_argument("action", choices=("inspect", "propose", "readiness"))
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--profile", type=Path, help="Optional profile for readiness")
    parser.add_argument("--json", action="store_true", help="Print readiness as JSON")
    parser.add_argument("--answers", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    if args.action == "readiness":
        if args.answers is not None or args.output is not None:
            parser.error("readiness uses stdout and does not accept --answers or --output")
        try:
            profile = parse_yaml(args.profile) if args.profile else None
            report = readiness(parse_yaml(args.spec), args.root, profile)
            print(json.dumps(report, indent=2) if args.json else readiness_text(report))
            return 0
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
            print("Cannot assess readiness. Check the local OpenAPI file and matching profile.", file=sys.stderr)
            return 1
    if args.profile is not None or args.json:
        parser.error("--profile and --json require readiness")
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
