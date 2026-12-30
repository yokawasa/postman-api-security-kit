#!/usr/bin/env python3
"""Generate an offline Postman Collection from explicitly reviewed read bindings.

Supports reviewed GET object, tenant list and field visibility checks.
No HTTP requests are sent; unsupported and blocked tests are reported separately.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

from plan_applicability import PlanningError, parse_yaml, operations, resolve, bearer_scheme
from security_profile import ProfileError, ROLE_TEMPLATE, FIELD_TEMPLATES, LIST_TEMPLATE, READ_DENIAL_TEMPLATES, catalog, refine, valid_base_url

SUPPORTED_IDS = READ_DENIAL_TEMPLATES | {LIST_TEMPLATE} | FIELD_TEMPLATES | {ROLE_TEMPLATE}
COLLECTION_SCHEMA = "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
PLACEHOLDER = re.compile(r"\{([^{}]+)\}")
SAFE_FIXTURE = re.compile(r"^[a-z][a-z0-9_]*$")


class GenerationError(ValueError):
    """A profile or binding is not safe or sufficiently explicit to render."""


def require_supported_binding(binding: dict, definition: dict, profile: dict) -> tuple[str, str, str, str]:
    """Return (attacker token, owner token, object ID, canary variable names)."""
    ident = definition["id"]
    method, path = binding["operation"]["method"], binding["operation"]["path"]
    if ident not in READ_DENIAL_TEMPLATES:
        raise GenerationError(f"{ident}: template not implemented")
    if method != "GET" or definition["target"]["operation"] != "read_one":
        raise GenerationError(f"{ident}: only GET read_one operations are supported")
    if not path.startswith("/") or "?" in path or "#" in path:
        raise GenerationError(f"{ident}: request path must be a plain OpenAPI path")
    placeholders = PLACEHOLDER.findall(path)
    if ident in ("AUTHZ-OBJ-001", "AUTHZ-TENANT-001"):
        if len(placeholders) != 1 or not all("{" + part + "}" in path for part in placeholders):
            raise GenerationError(f"{ident}: exactly one OpenAPI path identifier is required")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", placeholders[0]):
            raise GenerationError(f"{ident}: unsafe OpenAPI identifier name")
    elif ident == "AUTHZ-OBJ-004" and placeholders:
        raise GenerationError(f"{ident}: query BOLA requires a path without placeholders")
    if len(binding["resources"]) != 1:
        raise GenerationError(f"{ident}: exactly one bound owner resource is required")
    resource = profile["resources"][binding["resources"][0]]
    actor = profile["actors"][binding["actor"]]
    if not resource["owner_actor"] or resource["owner_actor"] == binding["actor"]:
        raise GenerationError(f"{ident}: actor must differ from owner")
    for alias in (actor["fixture"], resource["fixture"]):
        if not SAFE_FIXTURE.fullmatch(alias):
            raise GenerationError(f"{ident}: unsafe fixture alias")
    if binding["decision"] != "deny":
        raise GenerationError(f"{ident}: denial binding required")
    if not binding.get("allowed_statuses") or not all(
        status in (403, 404) for status in binding["allowed_statuses"]
    ):
        raise GenerationError(f"{ident}: require target-reviewed 403/404 denial statuses; 401 does not establish object authorization")
    token_var = f"actor_{actor['fixture']}_token"
    owner_var = f"actor_{profile['actors'][resource['owner_actor']]['fixture']}_token"
    object_var = f"fixture_{resource['fixture']}_id"
    canary_var = f"canary_{resource['fixture']}"
    return token_var, owner_var, object_var, canary_var


def read_contract(spec, path):
    operation = next(o for o in operations(spec) if o["method"] == "GET" and o["path"] == path)
    route = resolve(spec["paths"][path], spec)
    get = route["get"]
    # As in operations(), an operation parameter overrides the path-level one.
    params = {}
    for level in (route, get):
        local = {}
        for entry in level.get("parameters", []):
            parameter = resolve(entry, spec)
            key = (parameter["name"], parameter["in"])
            if key in local:
                raise GenerationError("Duplicate read parameter at the same level")
            local[key] = parameter
        params.update(local)
    requirements = get.get("security", spec.get("security", []))
    if (not operation["security_declared"] or not operation["bearer_declared"]
            or not any(len(req) == 1 and bearer_scheme(spec, req) for req in requirements)
            or "requestBody" in get):
        raise GenerationError("Read requires bearer auth without a request body")
    responses = get.get("responses")
    if not isinstance(responses, dict):
        raise GenerationError("Read requires a responses mapping")
    try:
        # Unquoted YAML status keys load as integers.
        response = resolve(responses.get("200", responses.get(200)), spec)
        schema = resolve(response["content"]["application/json"]["schema"], spec)
        return params, schema
    except (KeyError, TypeError, PlanningError) as exc:
        raise GenerationError("Unsupported read response schema") from exc


def list_item(binding, definition, profile, spec):
    """Check a complete, unpaginated list without a client-side tenant filter."""
    path = binding["operation"]["path"]
    if (binding["decision"] != "filtered" or not re.fullmatch(r"(/[A-Za-z0-9_~-]+)+", path)
            or spec is None):
        raise GenerationError("List scope requires a reviewed filtered GET on a static path")
    params, schema = read_contract(spec, path)
    if any(p.get("required") or p["in"] != "query" or p["name"] != "tenantId" for p in params.values()):
        raise GenerationError("List scope accepts only an optional tenantId parameter")
    try:
        row = resolve(schema["items"], spec)
        if (schema["type"] != "array" or row["type"] != "object"
                or any(resolve(row["properties"][k], spec)["type"] != "string" for k in ("id", "tenantId"))):
            raise GenerationError("List scope requires an array of objects with string id and tenantId")
    except (KeyError, TypeError, PlanningError) as exc:
        raise GenerationError("Unsupported list response schema") from exc

    actor = profile["actors"][binding["actor"]]["fixture"]
    resource = profile["resources"][binding["resources"][0]]["fixture"]
    if not all(SAFE_FIXTURE.fullmatch(a) for a in (actor, resource)):
        raise GenerationError("Unsafe list fixture alias")
    token = f"actor_{actor}_token"
    if sum(b["test_id"] == LIST_TEMPLATE and b["decision"] == "filtered" for b in profile["bindings"]) > 1:
        scope = rule_id("GET " + path, binding["resources"][0], binding["actor"])
        resource += "_" + scope.removeprefix("rule-")
    tenant = f"list_{resource}_tenant"
    ids = f"list_{resource}_ids"
    keys = ["base_url", token, tenant, ids]
    pre = [
        "const required = " + json.dumps(keys) + ";",
        "for (const key of required) {",
        "  const v = pm.environment.get(key);",
        "  if (typeof v !== 'string' || !v.trim()) throw new Error('Missing list input');",
        "}",
    ]
    tests = [
        "const tenant = pm.environment.get(" + json.dumps(tenant) + ");",
        "const expected = JSON.parse(pm.environment.get(" + json.dumps(ids) + "));",
        'pm.test("Complete list returned as a JSON array", function () {',
        "  pm.expect(pm.response.code).to.equal(200);",
        "  pm.expect(Array.isArray(pm.response.json())).to.equal(true);",
        "});",
        'pm.test("Every record belongs to the expected tenant", function () {',
        "  const rows = pm.response.json();",
        "  pm.expect(rows.every(r => r && r.tenantId === tenant)).to.equal(true);",
        "});",
        'pm.test("Exactly the expected record IDs are visible", function () {',
        "  const actual = pm.response.json().map(r => r.id);",
        "  pm.expect(Array.isArray(expected) && expected.length > 0 &&",
        "    expected.every(id => typeof id === 'string' && !!id.trim()) &&",
        "    new Set(expected).size === expected.length).to.equal(true);",
        "  const visible = new Set(actual);",
        "  pm.expect(actual.length === expected.length && expected.every(id => visible.has(id))).to.equal(true);",
        "});",
    ]
    request = {
        "name": "Tenant list without a filter",
        "request": {"method": "GET", "url": "{{base_url}}" + path,
                    "auth": {"type": "bearer", "bearer": [
                        {"key": "token", "value": "{{" + token + "}}", "type": "string"}]}},
        "event": [{"listen": stage, "script": {"type": "text/javascript", "exec": lines}}
                  for stage, lines in (("prerequest", pre), ("test", tests))],
    }
    return ({"name": definition["id"] + " — " + definition["title"], "item": [request]},
            [{"key": k, "value": "", "type": "default" if k == "base_url" else "secret",
              "enabled": True} for k in keys])


def field_item(binding, definition, profile, spec):
    """Compare two independently authenticated views of the same fixture set."""
    path = binding["operation"]["path"]
    listing = definition["id"] == "AUTHZ-PROP-006"
    pattern = r"(?:/[A-Za-z0-9_~-]+)+" + ("" if listing else r"/\{([A-Za-z_][A-Za-z0-9_]*)\}")
    match = re.fullmatch(pattern, path)
    if not match or binding["decision"] != "filtered" or spec is None:
        raise GenerationError("Field visibility needs a filtered GET on a fixed list or detail path")
    params, schema = read_contract(spec, path)
    visible = binding["visible_properties"]
    protected = profile["resources"][binding["resources"][0]]["protected_properties"]
    try:
        if listing:
            if params or schema["type"] != "array":
                raise GenerationError("Field lists require an unparameterized array response")
            row = resolve(schema["items"], spec)
        else:
            param = (match[1], "path")
            if set(params) != {param} or params[param].get("required") is not True:
                raise GenerationError("Field detail requires one required path identifier")
            row = schema
        types = {key: resolve(row["properties"][key], spec)["type"] for key in visible + protected}
        if (row["type"] != "object" or types["id"] != "string"
                or any(t not in ("string", "boolean", "integer", "number") for t in types.values())):
            raise GenerationError("Field visibility requires scalar properties and a string id")
    except (KeyError, TypeError, PlanningError) as exc:
        raise GenerationError("Unsupported field response schema") from exc

    obj = profile["resources"][binding["resources"][0]]
    owner, viewer = [profile["actors"][a]["fixture"] for a in (obj["owner_actor"], binding["actor"])]
    fixture = obj["fixture"]
    if owner == viewer or not all(SAFE_FIXTURE.fullmatch(a) for a in (owner, viewer, fixture)):
        raise GenerationError("Field visibility requires safe aliases and distinct actors")
    tokens = [f"actor_{a}_token" for a in (owner, viewer)]
    if sum(b["test_id"] == definition["id"] and b["decision"] == "filtered" for b in profile["bindings"]) > 1:
        scope = rule_id("GET " + path, binding["resources"][0], binding["actor"])
        fixture += "_" + scope.removeprefix("rule-")
    ids = f"list_{fixture}_ids" if listing else f"fixture_{fixture}_id"
    keys = ["base_url", *tokens, ids]
    url = "{{base_url}}" + (path if listing else path.rsplit("/", 1)[0] + "/{{" + ids + "}}")
    pre = [
        "const required = " + json.dumps(keys) + ";",
        "const values = required.map(k => pm.environment.get(k));",
        "if (!values.every(v => typeof v === 'string' && v.trim()) || values[1].trim() === values[2].trim())",
        "  throw new Error('Missing field input or repeated credentials');",
    ]
    if not listing:
        pre.append("if (!/^[A-Za-z0-9._~-]+$/.test(values[3]) || ['.', '..'].includes(values[3])) throw new Error('Invalid ID');")
    common = [
        "const raw = pm.environment.get(" + json.dumps(ids) + ");",
        "const expected = " + ("JSON.parse(raw);" if listing else "[raw];"),
        "const rows = () => " + ("pm.response.json();" if listing else "[pm.response.json()];"),
        "const idSet = new Set(Array.isArray(expected) ? expected : []);",
        "const matches = data => Array.isArray(data) && Array.isArray(expected) && expected.length > 0 &&",
        "  expected.every(id => typeof id === 'string' && id.trim()) && idSet.size === expected.length &&",
        "  data.length === expected.length && data.every(r => r && typeof r === 'object' && !Array.isArray(r)) &&",
        "  new Set(data.map(r => r.id)).size === data.length && data.every(r => idSet.has(r.id));",
        "const types = new Map(" + json.dumps(list(types.items())) + ");",
        "const valid = (v, t) => t === 'string' ? typeof v === 'string' && !!v.trim() :",
        "  t === 'integer' ? Number.isInteger(v) : t === 'number' ? Number.isFinite(v) : typeof v === 'boolean';",
        "const populated = (r, keys) => keys.every(k => Object.prototype.hasOwnProperty.call(r, k) && valid(r[k], types.get(k)));",
        "const visible = " + json.dumps(visible) + ";",
    ]
    baseline = common + [
        "const protectedKeys = " + json.dumps(protected) + ";",
        'pm.test("Owner sees populated visible and protected fields on every fixture", function () {',
        "  pm.expect(pm.response.code === 200 && matches(rows()) &&",
        "    rows().every(r => populated(r, visible.concat(protectedKeys)))).to.equal(true);",
        "});",
    ]
    filtered = common + [
        "const protectedKeys = " + json.dumps(protected) + ";",
        "let data;",
        "try { data = rows(); } catch (_) { data = null; }",
        'pm.test("Reader receives the same fixtures", function () {',
        "  pm.expect(pm.response.code === 200 && matches(data)).to.equal(true);",
        "});",
        'pm.test("No protected keys observed in returned reader records", function () {',
        "  const exposed = pm.response.code === 200 && Array.isArray(data) && data.some(r =>",
        "    r && typeof r === 'object' && protectedKeys.some(k => Object.prototype.hasOwnProperty.call(r, k)));",
        "  pm.expect(exposed).to.equal(false);",
        "});",
        'pm.test("Reader records have populated permitted fields and no unclassified keys", function () {',
        "  pm.expect(Array.isArray(data) && data.every(r => r && populated(r, visible) &&",
        "    Object.keys(r).every(k => visible.includes(k) || protectedKeys.includes(k)))).to.equal(true);",
        "});",
    ]
    return paired_read(definition, keys, url, pre, tokens, ("Owner field baseline", "Reader field visibility"),
                       (baseline, filtered))


def role_item(binding, definition, profile, spec):
    path = binding["operation"]["path"]
    if spec is None or not re.fullmatch(r"(/[A-Za-z0-9_~-]+)+", path):
        raise GenerationError("Role reads require a static report path")
    params, schema = read_contract(spec, path)
    try:
        if (params or schema["type"] != "object"
                or resolve(schema["properties"]["canary"], spec)["type"] != "string"):
            raise GenerationError("Role reads require a parameterless report with a string canary")
    except (KeyError, TypeError, PlanningError) as exc:
        raise GenerationError("Unsupported role report schema") from exc
    aliases = [profile["actors"][a]["fixture"] for a in ("admin", "member")]
    fixture = profile["resources"]["restricted_report"]["fixture"]
    if not all(SAFE_FIXTURE.fullmatch(a) for a in [*aliases, fixture]):
        raise GenerationError("Unsafe report fixture alias")
    tokens = [f"actor_{alias}_token" for alias in aliases]
    marker = "canary_" + fixture
    if sum(b["test_id"] == ROLE_TEMPLATE for b in profile["bindings"]) > 1:
        marker += "_" + rule_id("GET " + path, "restricted_report", "member").removeprefix("rule-")
    keys = ["base_url", *tokens, marker]
    pre = [
        "const required = " + json.dumps(keys) + ";",
        "const values = required.map(k => pm.environment.get(k));",
        "if (!values.every(v => typeof v === 'string' && v.trim()) || values[1].trim() === values[2].trim())",
        "  throw new Error('Missing report input or repeated credentials');",
    ]
    common = ["const marker = pm.environment.get(" + json.dumps(marker) + ");"]
    baseline = common + [
        'pm.test("Administrator receives the expected report", function () {',
        "  pm.expect(pm.response.code === 200 && pm.response.json().canary === marker).to.equal(true);",
        "});",
    ]
    denial = common + [
        "const accepted = " + json.dumps(binding["allowed_statuses"]) + ";",
        'pm.test("Member receives the reviewed denial status", function () {',
        "  pm.expect(accepted.includes(pm.response.code)).to.equal(true);",
        "});",
        'pm.test("Member response excludes the report marker", function () {',
        "  const body = pm.response.text();",
        "  let decoded = '';",
        "  try { decoded = JSON.stringify(JSON.parse(body)); } catch (_) { /* Plain text denial */ }",
        "  pm.expect(body.includes(marker) || decoded.includes(JSON.stringify(marker).slice(1, -1))).to.equal(false);",
        "});",
    ]
    return paired_read(definition, keys, "{{base_url}}" + path, pre, tokens,
                       ("Administrator report", "Member denial"), (baseline, denial))


def paired_read(definition, keys, url, pre, tokens, names, scripts):
    requests = []
    for name, token, tests in zip(names, tokens, scripts):
        requests.append({
            "name": name,
            "request": {"method": "GET", "url": url, "auth": {"type": "bearer", "bearer": [
                {"key": "token", "value": "{{" + token + "}}", "type": "string"}]}},
            "event": [{"listen": stage, "script": {"type": "text/javascript", "exec": lines}}
                      for stage, lines in (("prerequest", pre), ("test", tests))],
        })
    return ({"name": definition["id"] + " — " + definition["title"], "item": requests},
            [{"key": k, "value": "", "type": "default" if k == "base_url" else "secret",
              "enabled": True} for k in keys])


def make_item(binding: dict, definition: dict, profile: dict, spec: dict | None = None) -> tuple[dict, list[dict]]:
    if definition["id"] == ROLE_TEMPLATE:
        return role_item(binding, definition, profile, spec)
    if definition["id"] in FIELD_TEMPLATES:
        return field_item(binding, definition, profile, spec)
    if definition["id"] == LIST_TEMPLATE:
        return list_item(binding, definition, profile, spec)
    token_var, owner_token_var, object_var, canary_var = require_supported_binding(binding, definition, profile)
    path = binding["operation"]["path"]
    if definition["id"] == "AUTHZ-OBJ-004":
        if spec is None:
            raise GenerationError("Query BOLA requires the original OpenAPI specification")
        matches = [
            op for op in operations(spec)
            if op["method"] == binding["operation"]["method"] and op["path"] == path
        ]
        identifiers = matches[0]["identifier_evidence"].get("query", []) if len(matches) == 1 else []
        if (len(identifiers) != 1 or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", identifiers[0])
                or any(char in path for char in "?#")):
            raise GenerationError("Query BOLA requires exactly one unambiguous, safe query identifier")
        relative = path + "?" + identifiers[0] + "={{" + object_var + "}}"
    else:
        placeholder = PLACEHOLDER.findall(path)[0]
        relative = path.replace("{" + placeholder + "}", "{{" + object_var + "}}")
    # Do not render any arbitrary profile content inside the JavaScript.
    allowed = json.dumps(binding["allowed_statuses"])
    required_variables = ["base_url", token_var, owner_token_var, object_var, canary_var]
    peer_token = None
    if "shared_reader" in binding:
        alias = profile["actors"][binding["shared_reader"]]["fixture"]
        if not SAFE_FIXTURE.fullmatch(alias):
            raise GenerationError("Invalid shared reader fixture alias")
        peer_token = f"actor_{alias}_token"
        required_variables.append(peer_token)
    pre_request = [
        "const required = " + json.dumps(required_variables) + ";",
        "for (const key of required) {",
        "  const value = pm.environment.get(key);",
        "  if (typeof value !== 'string' || !value.trim()) {",
        "    throw new Error('Required runtime variable is missing: ' + key);",
        "  }",
        "}",
        "const objectId = pm.environment.get(" + json.dumps(object_var) + ");",
        "if (/[^A-Za-z0-9._~-]/.test(objectId) || objectId === '.' || objectId === '..') {",
        "  throw new Error('Unsafe runtime fixture identifier');",
        "}",
    ]
    if peer_token:
        tokens = json.dumps([owner_token_var, token_var, peer_token])
        pre_request += [
            "const identities = " + tokens + ".map(key => pm.environment.get(key).trim());",
            "if (new Set(identities).size !== 3) throw new Error('Distinct actor tokens required');",
        ]
    baseline_script = [
        "const canary = pm.environment.get(" + json.dumps(canary_var) + ");",
        "pm.test(" + json.dumps("Owner can read the fixture before negative testing") + ", function () {",
        "  pm.expect(pm.response.code).to.be.within(200, 299);",
        "  pm.expect(pm.response.text(), 'Owner canary must appear in the baseline body').to.include(canary);",
        "});",
    ]
    test_script = [
        "const accepted = " + allowed + ";",
        "const canary = pm.environment.get(" + json.dumps(canary_var) + ");",
        "pm.test(" + json.dumps("Expected authorization denial status") + ", function () {",
        "  pm.expect(accepted).to.include(pm.response.code);",
        "});",
        "pm.test(" + json.dumps("Owner canary is not disclosed to non-owner") + ", function () {",
        "  pm.expect(canary, 'Missing owner canary').to.be.a('string').and.not.empty;",
        "  pm.expect(pm.response.text()).not.to.include(canary);",
        "});",
    ]
    def request_item(name: str, bearer_var: str, test_lines: list[str]) -> dict:
        return {
            "name": name,
            "request": {
                "method": "GET",
                "url": "{{base_url}}" + relative,
                "auth": {"type": "bearer", "bearer": [
                    {"key": "token", "value": "{{" + bearer_var + "}}", "type": "string"}
                ]},
            },
            "event": [
                {"listen": "prerequest",
                 "script": {"type": "text/javascript", "exec": pre_request}},
                {"listen": "test",
                 "script": {"type": "text/javascript", "exec": test_lines}},
            ],
        }
    item = {
        "name": definition["id"] + " — " + definition["title"],
        "description": (
            "Two-step isolated BOLA test: the owner baseline must succeed and "
            "contain the canary, then non-owner access must be denied. "
            "Never run against unapproved targets."
        ),
        "item": [
            request_item("1. Owner baseline (must pass)", owner_token_var, baseline_script),
            request_item("2. Non-owner access (must be denied)", token_var, test_script),
        ],
    }
    variables = [
        {"key": "base_url", "value": "", "type": "default", "enabled": True},
        {"key": token_var, "value": "", "type": "secret", "enabled": True},
        {"key": owner_token_var, "value": "", "type": "secret", "enabled": True},
        {"key": object_var, "value": "", "type": "default", "enabled": True},
        {"key": canary_var, "value": "", "type": "secret", "enabled": True},
    ]
    if peer_token:
        item["description"] = "Verify owner access, foreign tenant denial and explicit same-tenant sharing."
        item["item"].append(request_item("3. Shared reader (must pass)", peer_token, [
            "const canary = pm.environment.get(" + json.dumps(canary_var) + ");",
            'pm.test("Shared reader can read the same fixture", function () {',
            "  pm.expect(pm.response.code).to.be.within(200, 299);",
            "  pm.expect(pm.response.text()).to.include(canary);",
            "});",
        ]))
        variables.append({"key": peer_token, "value": "", "type": "secret", "enabled": True})
    return item, variables


def assertion_names(test_lines: list[str]) -> list[str]:
    """Decode the JSON string titles emitted by our own test templates."""
    return [
        json.JSONDecoder().raw_decode(line[len("pm.test("):])[0]
        for line in test_lines if line.startswith("pm.test(")
    ]


def rule_id(operation, resource, actor):
    key = json.dumps([operation, resource, actor], separators=(",", ":"))
    return "rule-" + hashlib.sha256(key.encode()).hexdigest()[:24]


def rule_plans(profile):
    """Link declared decisions to binding positions, even before generation."""
    plans = {}
    for rule in profile["authorization"]:
        key = rule["operation"], rule["resource"], rule["actor"]
        plans[key] = {"rule_id": rule_id(*key), "operation": key[0],
                      "decision": rule["decision"], "checks": []}
    for index, binding in enumerate(profile["bindings"]):
        if binding["review_state"] == "not_applicable" or binding["decision"] == "invariant":
            continue
        operation = "{method} {path}".format(**binding["operation"])
        for resource in binding["resources"]:
            actors = [(binding["actor"], "denial" if binding["test_id"] in READ_DENIAL_TEMPLATES else "manual")]
            if binding["test_id"] == LIST_TEMPLATE and binding["decision"] == "filtered":
                actors = [(binding["actor"], "list_scope")]
            if binding["test_id"] == ROLE_TEMPLATE:
                actors = [("admin", "baseline"), ("member", "denial")]
            if binding["test_id"] in FIELD_TEMPLATES and binding["decision"] == "filtered":
                actors = [(profile["resources"][resource]["owner_actor"], "baseline"),
                          (binding["actor"], "field_visibility")]
            if binding["test_id"] in READ_DENIAL_TEMPLATES and len(binding["resources"]) == 1:
                actors.append((profile["resources"][resource]["owner_actor"], "baseline"))
            if "shared_reader" in binding:
                actors.append((binding["shared_reader"], "shared_read"))
            for actor, leg in actors:
                plan = plans.get((operation, resource, actor))
                if plan:
                    plan["checks"].append({"binding_index": index, "leg": leg})
    return list(plans.values())


def generate(spec: dict, profile: dict, root: Path) -> dict[str, dict]:
    if not valid_base_url(profile.get("target", {}).get("base_url")):
        raise GenerationError("Invalid target base URL")
    index, definitions = catalog(root)
    plan = refine(spec, profile, root)
    bindings = {(binding["test_id"], binding["operation"]["method"], binding["operation"]["path"]): binding
                for binding in profile["bindings"]}
    positions = {key: i for i, key in enumerate(bindings)}
    emitted = []
    emitted_bindings = []
    variables: dict[str, dict] = {}
    outcomes = []
    traceability = []
    for row in plan["results"]:
        assessments = row["profile_assessments"]
        if not assessments:
            outcomes.append({"test_id": row["test_id"], "status": "unbound",
                             "reason": "No explicit Security Profile binding",
                             "structural_status": row["status"]})
            continue
        for assessment in assessments:
            op = assessment["operation"]
            label = {"test_id": row["test_id"], "operation": op}
            key = (row["test_id"], op["method"], op["path"])
            binding = bindings[key]
            label["rule"] = {
                "binding_index": positions[key], "decision": binding["decision"],
                "review_state": binding["review_state"],
                "allowed_statuses": binding.get("allowed_statuses", []),
            }
            if assessment["status"] != "ready":
                outcomes.append({**label, "status": assessment["status"],
                                 "reason": assessment["reason"],
                                 "unmet_requirements": assessment["unmet_requirements"]})
                continue
            definition = definitions[row["test_id"]]
            try:
                item, required_variables = make_item(binding, definition, profile, spec)
            except GenerationError as exc:
                outcomes.append({**label, "status": "unsupported", "reason": str(exc)})
                continue
            emitted.append(item)
            emitted_bindings.append(positions[key])
            # Explicitly track how a reviewed binding becomes a generated
            # Collection request and assertion. No execution is implied.
            traceability.append({
                "test_id": row["test_id"],
                "operation": op,
                "profile_review_state": binding["review_state"],
                "expected_decision": binding["decision"],
                "collection_folder": item["name"],
                "requests": [
                    {
                        "name": request["name"],
                        "method": request["request"]["method"],
                        "url": request["request"]["url"],
                        "assertions": [
                            name
                            for event in request["event"]
                            if event["listen"] == "test"
                            for name in assertion_names(event["script"]["exec"])
                        ],
                    }
                    for request in item["item"]
                ],
                "evidence_status": "generated_only",
            })
            if "shared_reader" in binding or binding["test_id"] in FIELD_TEMPLATES | {ROLE_TEMPLATE}:
                resource = binding["resources"][0]
                first = "admin" if binding["test_id"] == ROLE_TEMPLATE else profile["resources"][resource]["owner_actor"]
                actors = (first, binding["actor"], binding.get("shared_reader"))
                for request, actor in zip(traceability[-1]["requests"], actors):
                    request["rule_id"] = rule_id("{method} {path}".format(**op), resource, actor)
            if binding["test_id"] == LIST_TEMPLATE and binding["decision"] == "filtered":
                traceability[-1]["requests"][0]["rule_id"] = rule_id(
                    "{method} {path}".format(**op), binding["resources"][0], binding["actor"])
            for entry in required_variables:
                variables.setdefault(entry["key"], entry)
            outcomes.append({**label, "status": "generated",
                             "reason": "Reviewed GET template rendered; runtime values remain unset"})
    # JUnit suite names come from folder names, so one template on two operations needs a suffix.
    names = Counter(item["name"] for item in emitted)
    for item, trace, binding_index in zip(emitted, traceability, emitted_bindings):
        if names[item["name"]] > 1:
            item["name"] = trace["collection_folder"] = f"{item['name']} [binding {binding_index}]"
    collection = {
        "info": {"name": "API Security — generated authorization tests",
                 "description": "Generated from reviewed profile bindings; do not use without target authorization.",
                 "schema": COLLECTION_SCHEMA},
        "item": emitted,
    }
    environment = {"name": "API Security — runtime values (fill locally)",
                   "values": [variables[k] for k in sorted(variables)]}
    manifest = {
        "format_version": "0.1.0",
        "catalog_version": index["catalog_version"],
        "profile_version": profile["schema_version"],
        "total_catalog_tests": len(plan["results"]),
        "generated_scenarios": len(emitted),
        "generated_requests": sum(len(scenario["item"]) for scenario in emitted),
        "supported_test_ids": sorted(SUPPORTED_IDS),
        "structural_candidate_ids": [row["test_id"] for row in plan["results"]
                                     if row["candidate_operations"]],
        "generation_traceability": traceability,
        "rule_plans": rule_plans(profile),
        "outcomes": outcomes,
        "notice": ("Generated does not mean executed, passed or safe for production. "
                   "All environment values are deliberately blank. "
                   "Review generated assertions against the intended access policy."),
    }
    return {"security.collection.json": collection,
            "security.environment.json": environment,
            "coverage-manifest.json": manifest}


def write_package(files: dict[str, dict], output: Path) -> None:
    if output.exists():
        raise GenerationError(f"Output already exists: {output}; choose a new path")
    parent = output.parent
    parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".api-security-", dir=parent))
    try:
        for name, data in files.items():
            (staging / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
        # Claim the destination exclusively; rename could replace a concurrently
        # created empty directory. Publish files only after serialization succeeds.
        try:
            output.mkdir(mode=0o700)
        except FileExistsError as exc:
            raise GenerationError(f"Output already exists: {output}; choose a new path") from exc
        try:
            for source in staging.iterdir():
                source.rename(output / source.name)
        except OSError:
            shutil.rmtree(output)
            raise
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Offline Postman security test package generator")
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--profile", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    try:
        spec = parse_yaml(args.spec)
        profile = parse_yaml(args.profile)
        data = generate(spec, profile, args.root)
        write_package(data, args.output)
        summary = data["coverage-manifest.json"]
        print(f"Defined catalog tests: {summary['total_catalog_tests']}")
        print(f"Generated scenarios: {summary['generated_scenarios']} "
              f"({summary['generated_requests']} requests)")
        counts = {}
        for outcome in summary["outcomes"]:
            status = outcome["status"]
            counts[status] = counts.get(status, 0) + 1
        print("Generation outcomes (per test/operation, not executed tests): " +
              ", ".join(f"{status}={count}" for status, count in sorted(counts.items())))
        print("No API tests were executed. See per-case reasons in " +
              str(args.output / "coverage-manifest.json"))
        return 0
    except (ProfileError, PlanningError, GenerationError, OSError, ValueError, KeyError, TypeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
