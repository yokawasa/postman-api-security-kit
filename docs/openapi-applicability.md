# OpenAPI Applicability and Inference

## Goal

Discover **candidate operations** for the 54 framework-neutral API security scenarios from an OpenAPI 3.0.x or 3.1.x document, without pretending the contract establishes authorization, ownership, tenant boundaries or business rules.

The implementation is intentionally conservative and **offline**. It makes no HTTP requests, does not fetch remote schemas, does not create Postman test scripts and does not report vulnerabilities. This is an inference component, not a scanner.

## How to run

```bash
python -m pip install -r requirements-dev.txt
python scripts/plan_applicability.py --spec examples/openapi/orders.yaml --output /tmp/applicability.json
python -m json.tool /tmp/applicability.json
```

The command accepts `--root` for an alternate catalog repository root and writes to stdout when `--output` is omitted. It exits nonzero for unsupported OpenAPI versions, unresolved references or invalid input rather than silently claiming that no security tests apply.

Input: `OpenAPI 3.0.x / 3.1.x YAML or JSON`; local `#/...` references are resolved for path items, parameters, request bodies, schemas and security schemes. External URLs and other reference types are **not** fetched. Recursive schema property references are bounded. This phase does not resolve security-profile policies or runtime fixtures.

## Status model

| Status | Meaning |
| --- | --- |
| `candidate` | At least one operation matches structural rules and no catalog-specified security/flow profile is required. **Not executable yet.** |
| `context_required` | Structural candidate found, but access policy, ownership or property semantics must be supplied. |
| `flow_required` | Business workflow, states or transition conditions cannot be established from the OpenAPI document. |
| `no_structural_match` | Matching endpoint evidence is absent. **Does not imply not-applicable or safe.** |

A result also records the catalog `generation.openapi` value (`automatic`, `candidate` or `unavailable`), candidate methods/paths, evidence, and an explicit list of unmet prerequisites such as `actor_fixtures`, `resource_fixtures`, `security_profile`, `business_flow`, `isolated_mutation_target` and `target_authorization`.

**No result is automatically considered runnable or passing.** A later Security Profile and test generator must make application-specific decisions. The planner currently has no `not_applicable` status because that would require reliable knowledge of the target's policy and supported business semantics, not just the OpenAPI structure.

## Inference rules and limitations

[Configuration](../generation/applicability.yaml) records the intended principles. Matching uses explicitly declared HTTP methods, location of ID-shaped parameters, and the effective `security` declaration (including an operation-level empty override). Only an `http` bearer scheme is considered for token-validation family checks. Local `$ref` handling supports component parameter and body-schema declarations.

Authentication filters apply before identifier-location matching, including `none` and `multiple`. An anonymous security alternative (`{}`) or `security: []` prevents authentication scenarios from matching. Identifier hints use standalone `id`/`uuid`, camelCase suffixes such as `orderId`/`orderUUID`, or separator suffixes such as `order_id`/`order-ID`. Arbitrary lowercase suffixes (`paid`, `valid`, `android`) and generic key names (`api_key`, `key`) are not identifier evidence. This deliberately trades some recall for fewer false object-authorization candidates.

OAuth2 and OpenID Connect declarations can mark an operation as protected for `AUTHN-IDENTITY`, but do not currently satisfy the explicit HTTP bearer filter for `AUTHN-TOKEN`. Support for those token declarations is deferred; their `no_structural_match` results must receive manual review rather than being treated as not-applicable. No discovery document is fetched and no token format is inferred.

Malformed components, media types, parameter lists, schema property/composition containers and security requirements are rejected with `ERROR:` and a nonzero exit code before output is written. These checks validate the structures the planner consumes, not the complete OpenAPI specification. OpenAPI 3.1 boolean schemas are accepted and provide no property-name evidence.

The planner **does not** infer object ownership or expected authorization from names such as `orderId`. It also does not guess which role owns a property, which endpoint implements an administrative function, or what constitutes a valid business-flow transition. Method and identifier matches are weak evidence and may produce false candidates. A defined `security` scheme only suggests documented authentication, not its actual enforcement. External schema references and complex dynamic payload schemas are out of scope; unsupported external references trigger an error rather than being silently ignored.

The planner evaluates all catalog entries, including those with no structural match, to avoid misleading coverage reports. The JSON file is an **applicability planning report**, not measured security coverage.

## Example interpretation

On the example OpenAPI, `GET /orders/{orderId}` is a structural candidate for `AUTHZ-OBJ-001`. The result must be `context_required`: owner/non-owner identities and test objects must be provided before generating a valid BOLA assertion.

`BIZ-FLOW-001` is `flow_required`, regardless of whether matching-looking endpoints exist, because approval requirements and state transitions are not captured by OpenAPI.

Operations such as `GET /health` with `security: []` are not treated as protected resources just because a root bearer scheme exists.

## Adding security context

A Security Profile supplies explicit actors, ownership/tenant relationships, expected behavior, fixture setup and allowed target environments. Structural planning results are then refined into `applicable`, `not_applicable`, `blocked` or `ready` **with evidence**. Executable Postman tests can only be generated for supported cases after the necessary target-specific context and safety checks have been confirmed.

## Checks

```bash
python scripts/validate_knowledge.py
python scripts/validate_catalog.py
python scripts/validate_test_mappings.py
python -m unittest discover -s tests -v
```

The applicability tests cover deterministic full-catalog output, candidate matching, security overrides, local references, explicit unsupported versions and malformed/external references. No network access or API credentials are required.
