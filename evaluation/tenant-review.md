# Synthetic exercise for pilot reviewers

## Authorization review

Offline comparison. No tests ran.
Record the reason for intentional changes and name the reviewer for unresolved gaps.

### Operation changes (1)

- Added GET /summary

### Operations without rules (1)

- GET /summary — new operation

### Lost checks (2)

- GET /tenant-orders/{orderId} · tenant_resource · foreign_tenant_user — AUTHZ-TENANT-001 denial (blocked → removed)
- GET /tenant-orders/{orderId} · tenant_resource · owner — AUTHZ-TENANT-001 owner baseline (blocked → removed)

### Changed rows (2)

| Operation · resource · actor | Fields | Before | After | Revisit previous Postman checks |
| --- | --- | --- | --- | --- |
| GET /tenant-orders/{orderId} · tenant_resource · foreign_tenant_user | checks, gap, oracle | deny · rule-da8c8749a03d7a770d571093 · AUTHZ-TENANT-001 denial 403/404 (confirmed, blocked) · blockers actor_fixture&#58;foreign_tenant_user, isolated_environment, resource_fixture&#58;tenant_resource, target_authorization | deny · rule-da8c8749a03d7a770d571093 · blockers none | — |
| GET /tenant-orders/{orderId} · tenant_resource · owner | checks, gap | allow · rule-bbb1974b507028c72a0b78b4 · AUTHZ-TENANT-001 owner baseline 2xx (confirmed, blocked) · blockers actor_fixture&#58;foreign_tenant_user, isolated_environment, resource_fixture&#58;tenant_resource, target_authorization | allow · rule-bbb1974b507028c72a0b78b4 · blockers none | — |

### Open questions (3)

- GET /tenant-orders/{orderId} · tenant_resource · foreign_tenant_user — no matching template binding (new or changed)
- GET /tenant-orders/{orderId} · tenant_resource · owner — no matching template binding (new or changed)
- GET /tenant-orders/{orderId} · tenant_resource · same_tenant_peer — no matching template binding (existing)
