# API authorization coverage

| Scope | Count |
| --- | ---: |
| Catalog definitions | 55 |
| Definitions with structural candidates | 19 |
| Template IDs | 7 |
| Unbound definitions | 54 |
| Bindings - generated | 1 |
| Bindings - blocked | 0 |
| Bindings - unsupported | 0 |
| Bindings - not_applicable | 0 |
| Generated requests | 2 |

## Execution

Run status **failed**. Inspect CLI failures, skipped checks, fixtures and owner baseline before triage.

Executed, passed and failed scenarios are **unknown**. JUnit counts assertions only.

| Reported | Passed | Failed | Errors | Skipped |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 1 | 2 | 0 | 0 |

## Rule evidence

Fully observed 0 of 1 confirmed rules.

- `rule-58ec590992cffc96ba7e5394` deny (confirmed) - unknown

## Profile and generated checks

Matched answer policy unverified.

### AUTHZ-OBJ-001 - `GET /orders/{orderId}`

- `bindings[0]` - confirmed - deny
- Allowed responses 403, 404
- **generated** - Check the separate execution summary and review any failures.
- Collection item 0, request 0 - `1. Owner baseline (must pass)`
  - `Owner can read the fixture before negative testing`
- Collection item 0, request 1 - `2. Non-owner access (must be denied)`
  - Rule `rule-58ec590992cffc96ba7e5394`
  - `Expected authorization denial status`
  - `Owner canary is not disclosed to non-owner`

## Remaining scope

Structural matches do not establish authorization policy.
Review unbound candidates with the API owner. No framework compliance is implied.

- Supported templates - AUTHZ-FUNC-008, AUTHZ-OBJ-001, AUTHZ-OBJ-004, AUTHZ-PROP-005, AUTHZ-PROP-006, AUTHZ-TENANT-001, AUTHZ-TENANT-003
- Unbound structural candidates - AUTHN-IDENTITY-001, AUTHN-IDENTITY-002, AUTHN-TOKEN-001, AUTHN-TOKEN-002, AUTHN-TOKEN-003, AUTHN-TOKEN-004, AUTHZ-FUNC-001, AUTHZ-OBJ-002, AUTHZ-OBJ-006, AUTHZ-OBJ-008, AUTHZ-OBJ-009, AUTHZ-PROP-001, AUTHZ-PROP-002, AUTHZ-PROP-004, AUTHZ-PROP-005, AUTHZ-PROP-008, AUTHZ-TENANT-001, AUTHZ-TENANT-002
