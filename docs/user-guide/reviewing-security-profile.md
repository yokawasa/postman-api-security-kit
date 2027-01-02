# 2. Review, edit and validate the Security Profile

[User Guide](README.md) · [Japanese](../ja/user-guide/reviewing-security-profile.md)

Use one draft from [1-A with an agent](using-ai-agents.md) or [1-B offline](your-openapi.md). Check the operation, allowed and denied users, expected responses, ownership of test data, target and scope of permission.

**Using the orders sample?** Go to [step 2-1 below](#order-demo).

## Your own API

1. Confirm the policy with the API owner and edit a copy using the [profile reference](security-profile.md). Keep tokens and real IDs out of it.
2. Leave unverified items unapproved. Set `spec` and `profile` to your specification and edited copy, then repeat [the checks in 1-B, step 4](your-openapi.md#step-4).
3. Once the profile is valid and the prerequisites for your test are confirmed, [generate tests in step 3](generating-tests.md). Skip the orders settings below.

<a id="order-demo"></a>

## Orders sample

**Use only the bundled `examples/openapi/orders.yaml` and the sample API you start yourself.** The buyer may read order `order-1001` and a different user must receive 404. [Set up Postman CLI](installation.md) and proceed only if you have permission to run the local demo.

Keep your current terminal open as **B**. Open a second terminal, **A**, and work from the repository root in both.

### 2-1. Start the sample API in terminal A

```bash
source .venv/bin/activate
python examples/demo/server.py --mode secure-404 --port 8765
```

Wait for `Local demo: http://127.0.0.1:8765 (mode=secure-404)` and leave the server running. The `secure-404` mode returns 404 to the other user. If startup fails, check that port 8765 is free before continuing.

### 2-2. Copy your draft in terminal B

Choose **one** starting point.

**1-A (agent)** — replace `draft-xxxxxxxx` with the folder name you checked.

```bash
draft=".postman-security/draft-xxxxxxxx/security-profile.yaml"
```

**1-B (offline)** — use the `profile.yaml` you created.

```bash
draft="$profile"
```

Both paths continue here. Make a copy in a new temporary directory and edit only the printed file. Your original draft stays unchanged.

```bash
source .venv/bin/activate
demo=$(mktemp -d)
cp "$draft" "$demo/profile.yaml" && echo "$demo/profile.yaml"
```

If no path appears, stop and check the source with `echo "$draft"`.

### 2-3. Open the copy in an editor and check the target and users

Check the [sample API definition](../../examples/demo/server.py) to verify that `owner` owns `order-1001` and that `demo-owner-token` and `demo-peer-token` represent different users. Make these changes only for the isolated demo you started after verifying permission and test data. Never reuse these values for a real API.

**Destination** — Replace the lines from `target:` through `notes:`.

```yaml
target:
  base_url: http://127.0.0.1:8765
  authorization_confirmed: true
  isolated_environment: true
  notes: Local demo only.
```

**Test data** — Match only these three entries to the table. The `owner` placed the order and the `non_owner` is another user at the same company. Leave matching values alone.

| Entry | Values after verification |
| --- | --- |
| `actors` → `owner` | `role: user`, `tenant: tenant_a`, `fixture_status: verified` |
| `actors` → `non_owner` | `role: user`, `tenant: tenant_a`, `fixture_status: verified` |
| `resources` → `owner_resource` | `owner_actor: owner`, `tenant: tenant_a`, `fixture_status: verified` |

### 2-4. Allow the owner and deny the other user

Replace `authorization: []` with the following. If your agent draft already has these two entries, compare them and avoid adding duplicates.

```yaml
authorization:
- actor: non_owner
  resource: owner_resource
  operation: GET /orders/{orderId}
  decision: deny
- actor: owner
  resource: owner_resource
  operation: GET /orders/{orderId}
  decision: allow
```

Under `bindings:` edit **only the entry for `test_id: AUTHZ-OBJ-001` and `GET /orders/{orderId}`**. Replace `review_state: proposed` through that entry’s `reason` with the block below. Keep the two leading spaces and leave all other candidates `proposed`.

```yaml
  review_state: confirmed
  oracle: Only the owner can read the order.
  isolation_verified: true
  allowed_statuses:
  - 404
  reason: Reviewed for this local demo only.
```

Save, inspect the changes and validate the configuration. Exit code 1 from `diff` means the files differ.

```bash
diff -u "$draft" "$demo/profile.yaml"
python scripts/security_profile.py validate --spec examples/openapi/orders.yaml --profile "$demo/profile.yaml"
```

Look for `"valid": true`. If validation fails, check YAML indentation and look for duplicate entries.

Keep both terminals open and [generate the orders Collection in step 3](generating-tests.md#order-demo). If stopping here, press **Ctrl+C** in A.
