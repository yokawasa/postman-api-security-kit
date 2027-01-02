"""Focus on one read and review its policy without changing fixture facts."""
from copy import deepcopy
import difflib
import json
from pathlib import Path
import tempfile

import yaml

from authorization_matrix import markdown, matrix
from local_project import STORE, ProjectError, current, project, reference, save, stale, status
from plan_applicability import parse_yaml
from read_policy import SHAPES, guided
from security_profile import scaffold, validate_profile
from skill_workflow import _actor, guided_candidates, propose, read_answers, readiness

ROOT = Path(__file__).resolve().parents[1]


def register(commands):
    for name, help_text in [
        ("init", "Track a local spec in a new private project."),
        ("status", "Resume and check for changed inputs."),
        ("draft", "Draft one read interactively or from agent answers."),
        ("review", "Preview and save a policy decision in a new copy."),
    ]:
        parser = commands.add_parser(name, help=help_text, allow_abbrev=False)
        if name == "init":
            parser.add_argument("--spec", required=True, type=Path)
        if name == "draft":
            parser.add_argument("--shared-reader-role", help="Explicit same-tenant reader for tenant sharing")
            group = parser.add_mutually_exclusive_group()
            group.add_argument("--policy", choices=SHAPES)
            group.add_argument("--answers", type=Path)
            group.add_argument("--inventory", action="store_true", help="Full inventory for manual YAML review")
        if name == "review":
            parser.add_argument("--index", type=int, default=0, help="Zero-based binding index")


def ask(spec):
    choices = guided_candidates(spec, ROOT)
    if not choices:
        raise ProjectError("No guided read. Check GET identifiers or use draft --inventory for manual review.")
    for i, item in enumerate(choices):
        print(i, json.dumps(item["operation"]))
    index = int(input("Operation number: ")) if len(choices) > 1 else 0
    if not 0 <= index < len(choices):
        raise ProjectError("Choose a listed operation.")
    policy = input("Policy (owner_only / tenant_shared_cross_denied / unknown): ")
    if policy not in ("owner_only", "tenant_shared_cross_denied"):
        raise ProjectError("Unresolved. Ask who may read the resource before drafting.")

    def actor(name):
        return {"role": input(name + " role label: "), "tenant": input(name + " tenant label: ")}

    return {"operation": choices[index]["operation"], "policy": policy,
            "owner": actor("Owner"), "peer": actor("Other user"),
            "denial_statuses": [int(code) for code in input("Exact denial codes (space separated): ").split()]}


def snapshot(state, spec, profile, step):
    if validate_profile(profile, spec, ROOT):
        raise ProjectError("Invalid profile. Check the selected rule and operation.")
    report = readiness(spec, ROOT, profile)
    table = markdown(matrix(spec, profile))
    folder = Path(tempfile.mkdtemp(dir=STORE, prefix="snapshot-")).relative_to(Path.cwd())
    key = "reviewed" if step == "review" else "draft"
    for name, filename, text in [
        (key, "profile.yaml", yaml.safe_dump(profile, sort_keys=False)),
        ("matrix", "matrix.md", table),
        ("readiness", "readiness.json", json.dumps(report, indent=2)),
    ]:
        path = folder / filename
        path.write_text(text, encoding="utf-8")
        state["files"][name] = reference(path)
    state["step"] = step
    save(state)
    print(table)
    print("Operations analyzed:", report["operations_analyzed"])
    print("Selected operations:", len({(b["operation"]["method"], b["operation"]["path"])
                                       for b in profile["bindings"]}))
    print("Missing:", ", ".join(report["profile"]["missing"]) or "none")


def review(state, spec, profile, index):
    if not 0 <= index < len(profile["bindings"]):
        raise ProjectError("Choose an existing binding index.")
    binding = profile["bindings"][index]
    print(markdown(matrix(spec, profile)))
    print("Selected binding", index, json.dumps(binding))
    if binding["review_state"] != "proposed":
        raise ProjectError("Choose a proposed binding. Keep confirmed work separate.")
    choice = input("confirm / edit / unresolved / skip / cancel: ")
    if choice in ("unresolved", "skip"):
        state["step"] = choice
        save(state)
        return
    if choice not in ("confirm", "edit"):
        return
    if not profile["authorization"]:
        raise ProjectError("Inventory only. Use manual YAML review to supply missing policy.")
    updated = deepcopy(profile)
    change = updated["bindings"][index]
    if choice == "edit":
        if change["decision"] != "deny":
            raise ProjectError("Use the advanced YAML path to edit filtered access.")
        change["allowed_statuses"] = [int(s) for s in input("Exact denial codes: ").split()]
    codes = change.get("allowed_statuses", [])
    if change["decision"] == "deny" and (not codes or not set(codes) <= {403, 404}):
        raise ProjectError("Unresolved. Confirm exact documented 403 or 404 responses.")
    change.update(review_state="confirmed", isolation_verified=False)
    change.setdefault("oracle", "The other user must be denied access to the resource.")
    if validate_profile(updated, spec, ROOT):
        raise ProjectError("Unresolved or conflicting policy. Check the rule and actors.")
    before, after = (yaml.safe_dump(p, sort_keys=False).splitlines() for p in (profile, updated))
    print("\n".join(difflib.unified_diff(before, after, "draft", "reviewed", lineterm="")))
    if input("Save only this policy decision? Type save: ") == "save":
        snapshot(state, spec, updated, "review")


def run(args):
    with project(getattr(args, "spec", None)) as state:
        if args.command in ("draft", "review"):
            if stale(state):
                raise ProjectError("Stale inputs. Run status before continuing.")
            spec = parse_yaml(current(state, "spec"))
            if args.command == "draft":
                if state["step"] != "init":
                    raise ProjectError("Existing draft. Run status or use a new project directory.")
                if args.inventory:
                    profile = scaffold(spec, ROOT)
                    profile["target"]["base_url"] = "https://example.invalid"
                elif args.policy:
                    profile = guided(args.policy, spec)
                else:
                    answers = read_answers(args.answers) if args.answers else ask(spec)
                    profile = propose(spec, answers, ROOT)
                if args.shared_reader_role:
                    binding = profile["bindings"][0]
                    if args.inventory or binding["test_id"] != "AUTHZ-TENANT-001":
                        raise ProjectError("A shared reader requires an explicit tenant sharing policy.")
                    tenant = profile["actors"]["owner"]["tenant"]
                    profile["actors"]["same_tenant_peer"] = _actor(
                        {"role": args.shared_reader_role, "tenant": tenant}, "same_tenant_peer")
                    binding["shared_reader"] = "same_tenant_peer"
                snapshot(state, spec, profile, "draft")
            else:
                key = "reviewed" if "reviewed" in state["files"] else "draft"
                if key not in state["files"]:
                    raise ProjectError("Run draft first.")
                review(state, spec, parse_yaml(current(state, key)), args.index)
        report = status(state)
        print(json.dumps(report, indent=2))
        return 1 if report["stale"] else 0
