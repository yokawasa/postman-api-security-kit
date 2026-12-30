# Security Profile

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

`init --output` creates a new file exclusively and refuses to overwrite an existing profile. Use `init --force --output ...` only when intentionally replacing it with an unapproved scaffold; existing reviews and fixture declarations are not merged. `--force` is only accepted for `init`.

The scaffold examines structural applicability candidates, adds named actor/resource fixture **aliases** and proposed test-to-operation bindings, but deliberately leaves credentials, ownership and authorization rules unset. It never infers a tenant or a policy from path names. It does not invent bindings for business scenarios whose `generation.openapi` value is `unavailable` (e.g. payment approval order).

## Security Profile model

`target` records the base URL and two independently reviewed gates: `authorization_confirmed` and `isolated_environment`. Both default to false. These are operator assertions to be corroborated during later execution, **not authorization granted by this tool**.

`target.base_url` must be an absolute HTTP(S) URL without userinfo, query parameters, fragments, unresolved server variables, or whitespace. The scaffold uses `https://example.invalid` when the first OpenAPI server URL does not satisfy this contract, including relative URLs and non-string values. It never copies URL userinfo into the profile. Resolve relative or templated servers manually and keep authentication in runtime secret configuration.

`actors` contains role/tenant and reference-only fixture names. `resources` contains owner actor, tenant, protected properties and fixture names; never embed live object IDs or secrets. The `fixture_status` field can be `missing`, `configured` or `verified`, with `verified` an operator declaration, not a checked live API result.

Both actors and resources require `fixture_status`. Fixture aliases must be globally unique across both groups; the scaffold disambiguates collisions. Existing profiles that omit actor fixture status must add an explicit value before validation.

The [authorization matrix](user-guide/authorization-matrix.md) groups `authorization` decisions by operation, resource and actor. Alongside `allow` and `deny`, the schema accepts `unknown`, `conditional` and `filtered` for review. Older validators may reject these additional values. Conditional and filtered rules require nonblank `notes`. No review-only value satisfies a confirmed allow or deny binding. An explicit owner decision must be `allow` for a confirmed two-request read template. Legacy profiles may omit the owner rule, in which case the baseline remains a template expectation without a declared policy.

`workflows` represents named states/transitions and their review status. `bindings` ties a **catalog test ID** to an OpenAPI method/path, attack actor, resources and policy expectation. Every binding is `proposed` until reviewed. The `not_applicable` state is permitted only with an explicit reason; absence of a structural match is *not* proof that a test does not apply.

For `AUTHZ-TENANT-003`, an explicit `filtered` binding selects the [single-response list check](user-guide/generating-tests.md). This tests the catalog's exclusion rule on a successful 200 list. A legacy `deny` binding never opts into this behavior. Require one ownerless resource in the actor's known tenant, an exact matching `filtered` authorization rule with notes, `allowed_statuses: [200]` and verified fixture isolation.

For `AUTHZ-PROP-005` and `AUTHZ-PROP-006`, use a [manually reviewed filtered binding](user-guide/generating-tests.md) with an exact `visible_properties` list including `id`. Set disjoint `protected_properties` on the resource. Use simple ASCII identifiers. Declare owner allow and reader filtered rules in the same tenant, status 200 and verified isolation. An `AUTHZ-PROP-006` list has no query identifier, so its binding also needs the structural override described below. Legacy denial bindings stay manual.

An `AUTHZ-TENANT-001` binding may set `shared_reader` to an actor who should be able to read the same object. It requires a single resource, a peer distinct from the owner and the denied actor, the peer and owner in the resource's known tenant, a denied actor in a different known tenant and explicit `allow` rules for both the owner and the peer on that operation. The generated scenario then has three requests, and readiness also requires verified owner and peer fixtures. Without the field it has two.

A confirmed binding requires a behavioral oracle, an acceptable status list and an isolation-review flag; for allow/deny checks, an exact corresponding authorization rule must also exist. The validator checks that a binding refers to a published catalog test, known declared actors/resources, and an existing structural operation. It does not certify the underlying business intent or verify the external API.

Every authorization rule must name an operation present in OpenAPI using exact `METHOD path` notation, even when no binding uses it. Agreement between a binding and its authorization rule is a consistency check, not independent evidence that the policy is correct. Review the policy against the application's authorization requirements.

For `AUTHZ-FUNC-008`, declare `admin` and `member` actors with matching role names, one known tenant and an ownerless `restricted_report`. Require an explicit admin allow rule and a member deny rule on the same GET. The confirmed binding uses the member, reviewed 403 or 404 statuses and verified isolation. The role policy requires manual review and has no automatic structural candidates.

### Explicit structural overrides

OpenAPI inference heuristics still control scaffold proposals. A human may bind an existing OpenAPI operation that the heuristics missed by adding `structural_override: true` and a non-blank `structural_override_reason` of at least 20 characters. For example:

```yaml
structural_override: true
structural_override_reason: "Reviewed uid as the resource identifier using the target API contract."
```

This permits reviewed identifier conventions and OAuth2/OIDC token bindings without treating a missing structural match as proof of non-applicability. The override only bypasses `candidate_match`; catalog IDs, operation existence, actors/resources, decisions, ownership, authorization rules, workflows and readiness gates remain enforced. It does not confirm the binding or approve the target. Refinement preserves the original structural planning status and records the override and reason in the per-binding assessment for audit.

## Refinement semantics

Refinement **retains the full structural planning report for every catalog test** and adds `profile_assessments` for manually bound operations. Each assessment is `blocked`, `ready` or `not_applicable`.

`ready` means that the explicit binding is confirmed, all relevant fixture aliases have been operator-verified, the target and isolated-environment gates are enabled, and any required workflow/isolation metadata is reviewed. It does **not** mean a Postman Collection exists, an API request ran, or a security assertion passed. All missing prerequisites are reported per binding.

Unbound tests remain in their previous structural/flow categories, and remain unknown rather than being considered safe. `not_applicable` is an explicit human decision requiring a rationale.

## Credentials and safe use

Never commit access tokens, passwords, tenant secrets or live resource identifiers in a Security Profile. Use secret stores and environment variables at test execution time. This tool deliberately records only *fixture aliases*. Actual actor/token resolution, fixture setup/cleanup, operation-level status and policy assertions, and enforced authorization to the test target are handled by the test generator and runtime execution tooling.

## Validate

```bash
python scripts/security_profile.py validate --spec examples/openapi/orders.yaml --profile examples/security-profile.example.yaml
python -m unittest discover -s tests -v
```

Validation errors fail closed with exit code 1. Inputs are parsed entirely offline; malformed documents or unknown references are not treated as proof of non-applicability.
