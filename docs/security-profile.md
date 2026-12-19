# Phase 5 — Security Profile

## Purpose

OpenAPI describes endpoints, authentication declarations and data shapes, but generally **cannot express ownership, tenant isolation, role permissions, protected properties, or permitted state transitions**. A Security Profile holds the missing *human-reviewed security intent* separately from the API contract.

This phase implements a machine-readable [JSON Schema](../schema/security-profile.schema.json), an offline scaffold command, a semantic validator, a conservative binding refiner, and positive/negative tests. It **does not** call APIs, generate Postman scripts or validate real credentials.

## Start from OpenAPI

```bash
python -m pip install -r requirements-dev.txt
python scripts/security_profile.py init --spec examples/openapi/orders.yaml --output /tmp/profile.yaml
python scripts/security_profile.py validate --spec examples/openapi/orders.yaml --profile /tmp/profile.yaml
python scripts/security_profile.py refine --spec examples/openapi/orders.yaml --profile /tmp/profile.yaml --output /tmp/refined-plan.json
```

An example with manually supplied context is in [security-profile.example.yaml](../examples/security-profile.example.yaml).

The scaffold examines Phase 4 candidates, adds named actor/resource fixture **aliases** and proposed test-to-operation bindings, but deliberately leaves credentials, ownership and authorization rules unset. It never infers a tenant or a policy from path names. It does not invent bindings for business scenarios whose `generation.openapi` value is `unavailable` (e.g. payment approval order).

## Security Profile model

`target` records the base URL and two independently reviewed gates: `authorization_confirmed` and `isolated_environment`. Both default to false. These are operator assertions to be corroborated during later execution, **not authorization granted by this tool**.

`actors` contains role/tenant and reference-only fixture names. `resources` contains owner actor, tenant, protected properties and fixture names; never embed live object IDs or secrets. The `fixture_status` field can be `missing`, `configured` or `verified`, with `verified` an operator declaration, not a checked live API result.

`authorization` specifies explicit allow/deny decisions for actor, resource and operation. `workflows` represents named states/transitions and their review status. `bindings` ties a **catalog test ID** to an OpenAPI method/path, attack actor, resources and policy expectation. Every binding is `proposed` until reviewed. The `not_applicable` state is permitted only with an explicit reason; absence of a structural match is *not* proof that a test does not apply.

A confirmed binding requires a behavioral oracle, an acceptable status list and an isolation-review flag; for allow/deny checks, an exact corresponding authorization rule must also exist. The validator checks that a binding refers to a published catalog test, known declared actors/resources, and an existing structural operation. It does not certify the underlying business intent or verify the external API.

## Refinement semantics

Refinement **retains the full Phase 4 report for every catalog test** and adds `profile_assessments` for manually bound operations. Each assessment is `blocked`, `ready` or `not_applicable`.

`ready` means that the explicit binding is confirmed, all relevant fixture aliases have been operator-verified, the target and isolated-environment gates are enabled, and any required workflow/isolation metadata is reviewed. It does **not** mean a Postman Collection exists, an API request ran, or a security assertion passed. All missing prerequisites are reported per binding.

Unbound tests remain in their previous Phase 4 structural/flow categories, and remain unknown rather than being considered safe. `not_applicable` is an explicit human decision requiring a rationale.

## Credentials and safe use

Never commit access tokens, passwords, tenant secrets or live resource identifiers in a Security Profile. Use secret stores and environment variables at test execution time. This tool deliberately records only *fixture aliases*. Actual actor/token resolution, fixture setup/cleanup, operation-level status and policy assertions, and enforced authorization to the test target belong to Phase 6.

## Validate

```bash
python scripts/security_profile.py validate --spec examples/openapi/orders.yaml --profile examples/security-profile.example.yaml
python -m unittest discover -s tests -v
```

Validation errors fail closed with exit code 1. Inputs are parsed entirely offline; malformed documents or unknown references are not treated as proof of non-applicability.
