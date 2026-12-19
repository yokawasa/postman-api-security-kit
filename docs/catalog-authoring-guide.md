# Security Test Catalog Authoring Guide

## Purpose

A catalog entry describes one independently testable API security property. Definitions are **framework-neutral** (not tied to OWASP), **runner-neutral** (not tied to Postman), and declarative YAML. Phase 2 establishes the format, validator and sample; Phase 3 introduces the production test catalog.

The [JSON Schema](../schema/catalog.schema.json) and [illustrative example](../examples/catalog/AUTHZ-OBJ-001.yaml) are the authoritative starting points. The example is not an executable attack and must not be reported as coverage.

## ID and filename rules

Use `<FAMILY>-NNN`, for example `AUTHZ-OBJ-001`, where `AUTHZ-OBJ` exists in [taxonomy.yaml](../catalog/taxonomy.yaml). Start sequences at 001 and preserve an ID after it is published, including if the test title is renamed. Never reuse retired IDs. The filename must equal `<ID>.yaml`. Published tests go under `catalog/tests/<domain>/`.

Each test should express a distinct security invariant. HTTP method differences alone do not require separate IDs when the same setup, unauthorized action and oracle can be parameterized. Use separate entries when security boundaries, prerequisites or expected effects differ.

Examples under `examples/catalog/` have a separate ID namespace and do not reserve production IDs. IDs must be unique within each namespace. To promote an example, review and adapt it as a production definition under `catalog/tests/<domain>/`, assigning an unused production ID (which may match the example's ID). The example may remain for documentation; it is never included in production coverage. The published-ID preservation and retirement rules apply to production entries.

## Field semantics

| Field | Description |
| --- | --- |
| `schema_version` | Format version, currently `0.1.0` |
| `id`, `title`, `summary`, `family` | Stable identity and security taxonomy family |
| `target` | Candidate REST operation, HTTP methods and object identifier location |
| `requires` | Actors, resource fixtures and whether security profile or business-flow context is required |
| `preconditions` | Conditions required before executing the attack |
| `attack` | Declarative steps and the actor making the request; never embed scripts |
| `expected` | Security decision, acceptable statuses and **behavioral oracle** (including forbidden effects) |
| `generation` | Whether OpenAPI can determine targets, only infer candidates or provide no insight |
| `safety` | Operational risks, state mutations, cleanup and explicit permission requirement |

A passing HTTP status is not a sufficient oracle. A 403 can still carry sensitive data, and some APIs have different documented deny responses; the Security Profile will supply target-specific allowed responses. An OpenAPI path containing an object ID is only a **candidate** for BOLA, not proof of ownership.

For `decision: deny`, select documented target-specific 4xx responses, including 400, 405 or 422 when appropriate. Success, redirect and server-error statuses are not accepted as denial outcomes. Denial entries must declare at least one `forbidden_effects` item; a matching status alone never proves that authorization was enforced.

The test catalog does not embed credentials. Store them in secure runtime configuration. A state-changing scenario must include a cleanup plan. `production_safe` is conservative author metadata and does not authorize production scanning. All targets require explicit authorization.

The JSON Schema enforces these safety rules: `mutate` or `cleanup` steps require `mutates_state: true`; destructive tests also require `mutates_state: true` and `production_safe: false`; every state-changing test requires a non-blank `cleanup` plan. For irreversible changes, the plan must explain disposal or replacement of isolated fixtures. High-risk tests cannot be marked production-safe. Authors must also identify state changes hidden in `setup`, `request` or `repeat` descriptions; declarative validation cannot infer their effects.

## Reference mappings

Keep standards references in independent versioned mapping files. The Phase 1 mappings link framework controls to **families**, not tests. Phase 3 must introduce test-to-control evidence mappings that may express partial support without claiming that a successful test demonstrates compliance. Changes to a framework cannot require renaming test IDs.

## Validation

```bash
python -m pip install -r requirements-dev.txt
python scripts/validate_knowledge.py
python scripts/validate_catalog.py
python -m unittest discover -s tests -v
```

The JSON Schema checks entry structure, safety consistency and denial-specific assertions. The catalog validator additionally checks unique IDs within each namespace, filename conventions, taxonomy-family existence, ID/family consistency and actor references. Consumers must run both validation layers. A schema-valid entry is **not** necessarily semantically correct or executable. Human review of the policy model and attack behavior remains required.

## Future additions

Phase 3 will populate `catalog/tests/` with real attack definitions and evidence mappings; Phase 4 adds target applicability and planning. Version changes require explicit migration rules and tests.
