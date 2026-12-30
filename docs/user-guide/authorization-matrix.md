# Review an authorization matrix

[User Guide](README.md) · [Japanese](../ja/user-guide/authorization-matrix.md)

Before preparing credentials, check which decisions have a planned test. After [installation](installation.md), run this from the repository root. The preview builds a package in memory and prints a table. It writes no files and contacts no API.

```bash
python scripts/authorization_matrix.py --spec examples/openapi/orders-tenant.yaml --profile examples/security-profile-tenant.example.yaml
```

## Read the tenant example

The [sample profile](../../examples/security-profile-tenant.example.yaml) declares three rules for `GET /tenant-orders/{orderId}`.

| Actor | Decision | What the plan checks |
| --- | --- | --- |
| Owner | Allow | The owner baseline expects a 2xx response and the fixture marker. |
| Another member of the same tenant | Allow | No matching check. An owner success cannot establish that sharing works. |
| Foreign user | Deny | Expect 403 or 404 without the protected marker. |

The two planned checks are blocked by missing prerequisites. To include the peer, [opt into a shared read](generating-tests.md) and repeat the preview. A generated preview has no execution evidence. Only a separate, authorized run can produce results.

## Record open decisions and constraints

Add one `authorization` entry per operation, resource and actor in the [Security Profile](security-profile.md). Declare the actor and resource first. Use `unknown` for an unanswered policy question. Use `conditional` for a known condition or `filtered` for a limit on visible records or fields. For the latter two, describe the constraint in `notes`. These need manual review. A [filtered list binding](generating-tests.md) can check one specific record scope. An example replacement for the peer rule follows.

```yaml
- actor: same_tenant_peer
  resource: tenant_resource
  operation: "GET /tenant-orders/{orderId}"
  decision: conditional
  notes: "Allow only while assigned to this order."
```

A guided sharing draft uses an unreviewed peer role until you supply it. Review that role with the API owner. The matrix shows declared rules and the two legs of supported single-resource bindings. A leg with no rule is `undeclared`. Operations with no explicit rules appear separately. The matrix cannot discover undeclared actors or all missing combinations.

## Compare two profiles

Save a copy of the tenant example as `current.yaml`. If the foreign user must now receive 404 only, set the binding's `allowed_statuses` to `[404]` in that copy. Review the binding and oracle again before any execution.

```bash
python scripts/authorization_matrix.py --spec examples/openapi/orders-tenant.yaml --profile current.yaml --previous examples/security-profile-tenant.example.yaml --format json
```

The foreign row changes from `[403, 404]` to `[404]`. Owner and peer rows remain unchanged. Omit `--format json` for Markdown. Both profiles must validate against the same spec. Renaming an actor or resource changes the row key. Review removed rows as well as additions. Keep labels and rule notes free of sensitive data because they appear in both formats.

For matched rows, `changed_fields` names differences in the displayed policy and preview, fixture aliases, protected property names and the denial oracle. The last three are compared locally without printing their values. The comparison excludes target URLs, live fixture values and execution results. Use version control to review the full profile.
