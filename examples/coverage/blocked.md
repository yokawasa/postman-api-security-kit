# API authorization coverage

| Scope | Count |
| --- | ---: |
| Catalog definitions | 55 |
| Definitions with structural candidates | 19 |
| Template IDs | 7 |
| Unbound definitions | 54 |
| Bindings - generated | 0 |
| Bindings - blocked | 1 |
| Bindings - unsupported | 0 |
| Bindings - not_applicable | 0 |
| Generated requests | 0 |

## Execution

Run status **unknown**. No execution summary supplied.

Executed, passed and failed scenarios are **unknown**. JUnit counts assertions only.

Assertion results unavailable.

## Rule evidence

Fully observed 0 of 1 confirmed rules.

- `rule-58ec590992cffc96ba7e5394` deny (confirmed) - unknown

## Profile and generated checks

Matched answer policy unverified.

### AUTHZ-OBJ-001 - `GET /orders/{orderId}`

- `bindings[0]` - confirmed - deny
- Allowed responses 403, 404
- **blocked** - Resolve the missing prerequisites with the reviewer.
- Missing actor_fixture, isolated_environment, resource_fixture, target_authorization

## Remaining scope

Structural matches do not establish authorization policy.
Review unbound candidates with the API owner. No framework compliance is implied.

- Supported templates - AUTHZ-FUNC-008, AUTHZ-OBJ-001, AUTHZ-OBJ-004, AUTHZ-PROP-005, AUTHZ-PROP-006, AUTHZ-TENANT-001, AUTHZ-TENANT-003
- Unbound structural candidates - AUTHN-IDENTITY-001, AUTHN-IDENTITY-002, AUTHN-TOKEN-001, AUTHN-TOKEN-002, AUTHN-TOKEN-003, AUTHN-TOKEN-004, AUTHZ-FUNC-001, AUTHZ-OBJ-002, AUTHZ-OBJ-006, AUTHZ-OBJ-008, AUTHZ-OBJ-009, AUTHZ-PROP-001, AUTHZ-PROP-002, AUTHZ-PROP-004, AUTHZ-PROP-005, AUTHZ-PROP-008, AUTHZ-TENANT-001, AUTHZ-TENANT-002
