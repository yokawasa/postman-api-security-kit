"""Expand explicit answers into a proposed read policy using bundled profile shapes."""
from pathlib import Path

from local_project import ProjectError
from plan_applicability import operations, parse_yaml
from skill_workflow import _actor

ROOT = Path(__file__).resolve().parents[1]
SHAPES = {
    "tenant_list": ("list", "Only the caller's tenant records are returned with 200."),
    "fields_detail": ("field-detail", "The owner sees protected fields. The reader sees only listed fields with 200."),
    "fields_list": ("field-list", "Both see all shared rows. Only the owner sees protected fields. Both receive 200."),
    "admin_only": ("role", "The administrator can read the report. The member is denied."),
}


def guided(kind, spec):
    paths = [op["path"] for op in operations(spec) if op["method"] == "GET"]
    if not paths:
        raise ProjectError("No GET operation. Review scope manually.")
    for i, path in enumerate(paths):
        print(i, repr(path))
    index = int(input("GET number: ")) if len(paths) > 1 else 0
    if not 0 <= index < len(paths):
        raise ProjectError("Choose a listed GET.")
    if kind == "fields_list" and "{" in paths[index]:
        raise ProjectError("Choose a complete shared list without a path identifier.")
    shape, explanation = SHAPES[kind]
    print(explanation)
    profile = parse_yaml(ROOT / f"examples/security-profile-{shape}.example.yaml")
    binding = profile["bindings"][0]
    binding.update(operation={"method": "GET", "path": paths[index]}, review_state="proposed",
                   reason="Proposed from explicit answers.", oracle=explanation)
    for rule in profile["authorization"]:
        rule["operation"] = "GET " + paths[index]
    tenant = input("Common tenant label: ")
    for name, actor in profile["actors"].items():
        role = name if kind == "admin_only" else input(name + " role label: ")
        actor.update(_actor({"role": role, "tenant": tenant}, actor["fixture"]))
    resource = profile["resources"][binding["resources"][0]]
    resource.update(tenant=tenant, fixture_status="missing")
    if kind.startswith("fields"):
        binding["visible_properties"] = input("Visible fields including id (space separated): ").split()
        resource["protected_properties"] = input("Protected fields (space separated): ").split()
    if kind == "admin_only":
        codes = [int(s) for s in input("Exact member denial codes: ").split()]
        if not codes or not set(codes) <= {403, 404}:
            raise ProjectError("Unresolved. Specify documented denial codes.")
        binding["allowed_statuses"] = codes
    if input("Do these relationships and responses apply? Type yes: ") != "yes":
        raise ProjectError("Unresolved. Review actor relationships and allowed data.")
    return profile
