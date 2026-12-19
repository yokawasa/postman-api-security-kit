#!/usr/bin/env python3
"""Conservative, offline OpenAPI-to-catalog applicability planner.

This module never sends API requests and never produces executable attack code.
Candidates require target-specific authorization and fixture validation later.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

import yaml

HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")
ID_NAMES = re.compile(r"(?:^(?:id|ID|uuid|UUID)$|[_-](?:id|ID|uuid|UUID)$|[a-z0-9](?:Id|ID|Uuid|UUID)$)")
BEARER_REQUIRED = {"AUTHN-TOKEN"}


class PlanningError(ValueError):
    """Invalid or unsupported OpenAPI input; never silently under-plan."""


def mapping(value, context):
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise PlanningError(f"{context} must be an object with string keys")
    return value


def array(value, context):
    if not isinstance(value, list):
        raise PlanningError(f"{context} must be an array")
    return value


def parse_yaml(path: Path):
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise PlanningError(f"Cannot parse {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise PlanningError(f"{path} must contain a mapping")
    return value


def local_ref(ref: str, document: dict):
    if not isinstance(ref, str) or not ref.startswith("#/"):
        raise PlanningError(f"External or malformed $ref is unsupported: {ref!r}")
    current = document
    for part in ref[2:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict) or key not in current:
            raise PlanningError(f"Unresolved $ref: {ref}")
        current = current[key]
    return current


def resolve(value, document, seen=None):
    if not isinstance(value, dict) or "$ref" not in value:
        return value
    ref = value["$ref"]
    if not isinstance(ref, str):
        raise PlanningError("$ref must be a string")
    seen = set() if seen is None else set(seen)
    if ref in seen:
        raise PlanningError(f"Cyclic $ref: {ref}")
    seen.add(ref)
    return resolve(local_ref(ref, document), document, seen)


def schema_property_names(schema, document, seen=None):
    """Read only structural property names; a recursive schema is bounded."""
    if isinstance(schema, bool) and str(document.get("openapi", "")).startswith("3.1."):
        return set()
    schema = mapping(schema, "Schema")
    if "$ref" in schema:
        ref = schema["$ref"]
        if not isinstance(ref, str):
            raise PlanningError("Schema $ref must be a string")
        seen = set() if seen is None else set(seen)
        if ref in seen:
            return set()
        seen.add(ref)
        return schema_property_names(local_ref(ref, document), document, seen)
    result = set(mapping(schema.get("properties", {}), "Schema properties"))
    for group in ("allOf", "oneOf", "anyOf"):
        for item in array(schema.get(group, []), f"Schema {group}"):
            result.update(schema_property_names(item, document, seen))
    return result


def body_fields(operation, document):
    if "requestBody" not in operation:
        return set()
    body = mapping(resolve(operation["requestBody"], document), "Request body")
    names = set()
    for media in mapping(body.get("content", {}), "Request body content").values():
        media = mapping(media, "Media type")
        names.update(schema_property_names(media.get("schema", {}), document))
    return names


def bearer_scheme(document, requirement):
    schemes = mapping(mapping(document.get("components", {}), "Components").get("securitySchemes", {}), "Security schemes")
    bearer = False
    for name, scopes in mapping(requirement, "Security requirement").items():
        if not all(isinstance(scope, str) for scope in array(scopes, f"Security scopes for {name}")):
            raise PlanningError(f"Security scopes for {name} must be strings")
        scheme = schemes.get(name)
        if scheme is None:
            raise PlanningError(f"Unknown security scheme: {name}")
        scheme = mapping(resolve(scheme, document), f"Security scheme {name}")
        scheme_name = scheme.get("scheme", "")
        if not isinstance(scheme_name, str):
            raise PlanningError(f"Security scheme {name}: scheme must be a string")
        if scheme.get("type") == "http" and scheme_name.lower() == "bearer":
            bearer = True
    return bearer


def operations(document):
    document = mapping(document, "OpenAPI document")
    version = document.get("openapi", "")
    if not isinstance(version, str) or not re.fullmatch(r"3\.(?:0|1)\.\d+(?:[-+][A-Za-z0-9.-]+)?", version):
        raise PlanningError("Only OpenAPI 3.0.x and 3.1.x are supported")
    paths = mapping(document.get("paths"), "OpenAPI paths")
    components = mapping(document.get("components", {}), "Components")
    mapping(components.get("securitySchemes", {}), "Security schemes")
    root_security = document.get("security", [])
    if not isinstance(root_security, list):
        raise PlanningError("OpenAPI root security must be an array")
    results = []
    for path, item in sorted(paths.items()):
        if not isinstance(item, dict):
            raise PlanningError(f"Path {path} is not an object")
        item = mapping(resolve(item, document), f"Path {path}")
        common = array(item.get("parameters", []), f"Path {path} parameters")
        for method in HTTP_METHODS:
            if method not in item:
                continue
            op = item[method]
            if not isinstance(op, dict):
                raise PlanningError(f"Operation {method.upper()} {path} is not an object")
            params = {}
            for parameter in [*common, *array(op.get("parameters", []), f"Operation {method} {path} parameters")]:
                param = resolve(parameter, document)
                if not isinstance(param, dict):
                    raise PlanningError(f"Invalid parameter at {method.upper()} {path}")
                name, location = param.get("name"), param.get("in")
                if not isinstance(name, str) or not name or location not in ("path", "query", "header", "cookie"):
                    raise PlanningError(f"Invalid parameter name or location at {method.upper()} {path}")
                params[(name, location)] = param
            places = {}
            for param in params.values():
                loc = param.get("in")
                if loc in ("path", "query", "header") and ID_NAMES.search(str(param.get("name", ""))):
                    places.setdefault(loc, []).append(param["name"])
            fields = body_fields(op, document)
            ids = [name for name in fields if ID_NAMES.search(name)]
            if ids:
                places["body"] = sorted(ids)
            requirement = op.get("security", root_security)
            if not isinstance(requirement, list):
                raise PlanningError(f"Security must be a list for {method.upper()} {path}")
            protected = bool(requirement) and all(bool(obj) for obj in requirement)
            # Empty requirement object represents an anonymous alternative.
            # Validate every alternative, even after finding a bearer scheme.
            bearer = any([bearer_scheme(document, obj) for obj in requirement])
            results.append({
                "method": method.upper(), "path": path, "operation_id": op.get("operationId"),
                "security_declared": protected, "bearer_declared": bearer,
                "identifier_evidence": places,
                "request_fields": sorted(fields),
            })
    return results


def candidate_match(test, op):
    target = test["target"]
    if op["method"] not in target.get("methods", []):
        return False
    if test["family"] in BEARER_REQUIRED and not op["bearer_declared"]:
        return False
    if test["family"].startswith("AUTHN-") and not op["security_declared"]:
        return False
    loc = target["identifier_location"]
    if loc == "none":
        return True
    if loc == "multiple":
        return len(op["identifier_evidence"]) >= 2
    if loc not in op["identifier_evidence"]:
        return False
    # The name/id shape is only structural evidence, never ownership proof.
    return True


def infer(document, index, root: Path):
    ops = operations(document)
    output = []
    for item in index["tests"]:
        definition = parse_yaml(root / item["path"])
        if definition["id"] != item["id"]:
            raise PlanningError(f"Catalog index mismatch for {item['id']}")
        required = definition["requires"]
        needs = []
        if required["security_profile"]:
            needs.append("security_profile")
        if required["business_flow"]:
            needs.append("business_flow")
        if required.get("actors"):
            needs.append("actor_fixtures")
        if required.get("resources"):
            needs.append("resource_fixtures")
        if definition["safety"]["mutates_state"]:
            needs.append("isolated_mutation_target")
        if definition["safety"]["explicit_authorization_required"]:
            needs.append("target_authorization")
        evidence = []
        if definition["generation"]["openapi"] == "unavailable":
            status = "flow_required" if required["business_flow"] else "context_required"
            reason = "The catalog scenario cannot be inferred from OpenAPI structure alone."
        else:
            candidates = [op for op in ops if candidate_match(definition, op)]
            for op in candidates:
                evidence.append({
                    "method": op["method"], "path": op["path"],
                    "operation_id": op["operation_id"],
                    "identifier_evidence": op["identifier_evidence"],
                    "security_declared": op["security_declared"],
                    "bearer_declared": op["bearer_declared"],
                })
            if not candidates:
                status = "no_structural_match"
                reason = "No operation satisfies the catalog method, identifier and authentication filters; this does not prove non-applicability."
            elif required["business_flow"]:
                status = "flow_required"
                reason = "Potential endpoint found, but workflow and authorization intent are unknown."
            elif required["security_profile"]:
                status = "context_required"
                reason = "Potential endpoint found, but ownership, roles or property permissions are unknown."
            else:
                status = "candidate"
                reason = "Potential endpoint found; identity fixtures, authorization and expectations remain unverified."
        output.append({
            "test_id": definition["id"], "family": definition["family"],
            "status": status, "inference_level": definition["generation"]["openapi"],
            "candidate_operations": evidence, "unmet_requirements": needs,
            "reason": reason,
        })
    return {
        "format_version": "0.1.0", "openapi_version": document["openapi"],
        "catalog_version": index["catalog_version"],
        "total_tests": len(output), "total_operations": len(ops),
        "counts": {s: sum(row["status"] == s for row in output) for s in
                   ("candidate", "context_required", "flow_required", "no_structural_match")},
        "results": output,
        "disclaimer": "Structural hints only. No requests executed; no vulnerability or compliance conclusion."
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Offline OpenAPI security test applicability planner")
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, help="Write JSON output; stdout otherwise")
    args = parser.parse_args(argv)
    try:
        spec = parse_yaml(args.spec)
        index = parse_yaml(args.root / "catalog/catalog.yaml")
        result = infer(spec, index, args.root)
        encoded = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(encoded, encoding="utf-8")
        else:
            sys.stdout.write(encoded)
        return 0
    except (PlanningError, OSError, KeyError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
