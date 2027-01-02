# Generate authorization tests from OpenAPI and run them locally

[User Guide](README.md) · [Japanese](../ja/user-guide/your-openapi.md)

Can only the buyer read an order by its number? Use an OpenAPI specification to find candidate tests, set the access rule and compare what the buyer and another user can see.

## Overview

**For the bundled orders sample**, follow steps 1–8. **For your own specification**, use steps 1–4 to identify missing information. These first four steps need no AI client, Postman or running API. If you checked an order draft in the [AI agent guide](using-ai-agents.md), start at [step 5](#order-demo).

| Step | Task |
| --- | --- |
| 1 | [Choose an OpenAPI specification](#step-1) |
| 2 | [Identify candidate tests](#step-2) |
| 3 | [Create a draft Security Profile](#step-3) |
| 4 | [Validate the Security Profile and identify missing information](#step-4) |
| 5 | [Set access rules and test data in the Security Profile](#order-demo) |
| 6 | [Generate the Postman Collection](#step-6) |
| 7 | [Run the tests with Postman CLI](#step-7) |
| 8 | [Check the test results](#step-8) |

<a id="step-1"></a>

## 1. Choose an OpenAPI specification

Complete [setup](installation.md) and open a terminal at the repository root. Use the same terminal throughout.

- **First time here?** Run the commands below unchanged.
- **Using your own API?** Replace only the `spec=` line with a path such as `spec="$HOME/Documents/My API/openapi.yaml"`. Use an OpenAPI 3.0.x or 3.1.x file you have permission to process locally. Keep a copy outside Git with credentials, personal data and live identifiers removed.

```bash
source .venv/bin/activate
spec=examples/openapi/orders.yaml
work=$(mktemp -d)
echo "$work"
```

`$spec` points to your input file. `$work` is a new temporary folder. Keep the printed path. When switching specifications, start again at step 1 to keep the outputs separate.

<a id="step-2"></a>

## 2. Identify candidate tests

Inspect the specification alone first. The results appear in your terminal.

```bash
python scripts/skill_workflow.py readiness --spec "$spec"
```

Find these lines in the orders example.

```text
Operations analyzed: 5
Catalog definitions with structural matches: 19 of 55
Guided operations: 1
Matching template IDs: AUTHZ-OBJ-001, AUTHZ-TENANT-001
  GET "/orders/{orderId}"  AUTHZ-OBJ-001, AUTHZ-TENANT-001
Profile: not supplied. Review and fixture counts unknown.
```

| Output | What it means here |
| --- | --- |
| `Operations analyzed: 5` | The specification has five HTTP method and path combinations. |
| `19 of 55` | Nineteen of the 55 catalog definitions match the shape of the API. No tests have been generated yet. |
| `Guided operations: 1` | Only the single-order lookup, `GET /orders/{orderId}`, supports the guided question workflow. |
| Two `AUTHZ-` IDs | The same operation could need an owner-only check or a check denying access across tenants. |
| `Profile: not supplied` | Review counts are unknown because you have not supplied a configuration yet. This is expected on the first run. |

`Guided operations` counts operations, while `19 of 55` counts test definitions. Several definitions can apply to one operation.

Follow **`AUTHZ-OBJ-001` (deny access to a user other than the owner)** through the rest of the example. Ask the API owner which rule actually applies.

**If your operation is missing**, step 3 lets you inspect a broader set of candidates. Avoid borrowing a rule from a similar operation.

<a id="step-3"></a>

## 3. Create a draft Security Profile

A Security Profile records access rules and test data requirements. Use `init` to create a draft from the specification.

```bash
profile="$work/profile.yaml"
python scripts/security_profile.py init --spec "$spec" --output "$profile"
echo "$profile"
```

Open the printed `profile.yaml` path in an editor and search for `bindings:`. Each entry pairs a test with an operation. In the sample, find `test_id: AUTHZ-OBJ-001`.

- `method: GET` and `path: /orders/{orderId}` identify the operation.
- `actor: non_owner` and `decision: deny` propose denying access to a different user.
- `review_state: proposed` means the rule awaits human review.

**Leave the file unchanged on your first pass.** For your API, look for both the method and the path. If the operation is missing here too, the tool has no automatic proposal for it. Check `paths` in the specification and [supported tests](generating-tests.md) before confirming any rules.

<a id="step-4"></a>

## 4. Validate the Security Profile and identify missing information

First check the configuration format and its consistency with the specification.

```bash
python scripts/security_profile.py validate --spec "$spec" --profile "$profile"
```

When you see `"valid": true`, use the same configuration to check what is still missing. If validation fails, correct the reported fields and repeat `validate` before continuing.

```bash
python scripts/skill_workflow.py readiness --spec "$spec" --profile "$profile"
```

Expect these lines for the unedited orders draft.

```text
Bindings: ready=0, blocked=19, not_applicable=0
Pending binding reviews: 19
Distinct unverified fixtures: 20
```

All 19 test-to-operation mappings await review and none are ready. Fixtures are test data such as accounts and orders. Each unverified fixture counts once even when several checks use it. **A valid configuration can still contain unconfirmed rules and missing test data.**

The `Missing` line lists gaps across the profile. Use the table to decide what to check.

| Missing requirement | What to ask the API owner or test environment administrator |
| --- | --- |
| `binding_review` | Can only the buyer read this order, or is it shared within the company? Should denial return 403, 404 or either? |
| `actor_fixture` | Are there separate test accounts for the buyer and the other user with known roles and tenants? |
| `resource_fixture` | Can we use a test order owned by the buyer? |
| `isolated_environment`, `target_authorization` | Is the environment isolated? Who authorized testing and what scope did they approve? |
| `mutation_isolation_review` | Can you isolate data for changes or deletions? This does not apply to the order read in this example. |

**For the orders sample, expect `ready=0` here.** In the next step you will supply the rule and test data for just one of the 19 candidates, the single-order lookup.

**Stop here for your own API. Steps 5–8 are for the orders sample only.** Counts vary by specification. Record the operation and missing requirements and use the table to follow up. After confirming the facts, review the [configuration fields](security-profile.md) and [example profile](../../examples/security-profile.example.yaml), edit `profile.yaml` and repeat step 4. Once you confirm the prerequisites for your test, continue to [test generation for your API](generating-tests.md). Keep tokens and real IDs out of the file. Leave unknowns unresolved. Never change approval flags just to generate tests.

**Returning later?** Run `source .venv/bin/activate` at the repository root. Set `spec` to the specification path, `work` to your workspace and `profile` to the saved configuration path. Skip `init` and repeat step 4.

The workspace is temporary. Configuration and reports include operation paths. Store files you need in an approved private location.

<a id="order-demo"></a>

## 5. Set access rules and test data in the Security Profile

**Use only the bundled `examples/openapi/orders.yaml` and the sample API you start yourself.** The buyer may read order `order-1001` and a different user must receive 404. [Set up Postman CLI](installation.md) and proceed only if you have permission to run the local demo.

Keep your current terminal open as **B**. Open a second terminal, **A**, and work from the repository root in both.

### 5-1. Start the sample API in terminal A

```bash
source .venv/bin/activate
python examples/demo/server.py --mode secure-404 --port 8765
```

Wait for `Local demo: http://127.0.0.1:8765 (mode=secure-404)` and leave the server running. The `secure-404` mode returns 404 to the other user. If startup fails, check that port 8765 is free before continuing.

### 5-2. Copy your draft in terminal B

Choose **one** starting point.

**From step 4 on this page**, use the same `profile.yaml`.

```bash
draft="$profile"
```

**From the [AI agent guide](using-ai-agents.md)**, skip steps 1–4. Replace `draft-xxxxxxxx` with the folder name you checked.

```bash
draft=".postman-security/draft-xxxxxxxx/security-profile.yaml"
```

Both paths continue here. Make a copy in a new temporary directory and edit only the printed file. Your original draft stays unchanged.

```bash
source .venv/bin/activate
demo=$(mktemp -d)
cp "$draft" "$demo/profile.yaml" && echo "$demo/profile.yaml"
```

If no path appears, stop and check the source with `echo "$draft"`.

### 5-3. Open the copy in an editor and check the target and users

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

### 5-4. Allow the owner and deny the other user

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

<a id="step-6"></a>

## 6. Generate the Postman Collection

In terminal B, use the configuration you validated in step 5 and the orders specification to generate tests. This sends no API requests.

```bash
python scripts/generate_postman.py --spec examples/openapi/orders.yaml \
  --profile "$demo/profile.yaml" --output "$demo/package"
echo "$demo/package/security.collection.json"
```

- Expect `Generated scenarios: 1 (2 requests)`. If you came from step 4, the other 18 mappings should remain `blocked`. You reviewed only one.
- Open the printed file. Under `item`, find `AUTHZ-OBJ-001` and the two GET requests named `Owner baseline` and `Non-owner access`.

Continue to step 7 once you see **one scenario and two requests**. For zero requests, see [Empty Collection](#empty-collection).

<a id="step-7"></a>

## 7. Run the tests with Postman CLI

Check that the server you started in terminal A is still running.

```bash
curl --noproxy '*' -fsS http://127.0.0.1:8765/health
```

Proceed only if `service` is `postman-api-security-kit-demo` and `mode` is `secure-404`. If the request fails or the values differ, stop and check 5-1 before running any tests.

The generated `security.environment.json` has empty values. Keep populated copies private and outside Git. Use `--env-var` to supply the local address, two synthetic tokens, order number and owner-only marker for this run.

```bash
postman collection run "$demo/package/security.collection.json" \
  -e "$demo/package/security.environment.json" \
  --env-var "base_url=http://127.0.0.1:8765" \
  --env-var "actor_owner_token=demo-owner-token" \
  --env-var "actor_non_owner_token=demo-peer-token" \
  --env-var "fixture_owner_resource_id=order-1001" \
  --env-var "canary_owner_resource=DEMO-OWNER-CANARY-DO-NOT-SHARE" \
  --no-report-events --ignore-redirects
```

<a id="step-8"></a>

## 8. Check the test results

In terminal B, check the two GET responses and the `Pass` labels. Postman checks for the marker automatically.

- [ ] The owner receives `200 OK` and the response contains the owner-only marker.
- [ ] The other user receives `404 Not Found` without the marker.
- [ ] The `assertions` row shows 3 executed and 0 failed.

All three checks together establish the expected access behavior for this order and these two users. If the owner does not receive 200, check the order number and tokens. If the other user receives 403, check the server mode.

Press **Ctrl+C** in terminal A and look for `Stopped local demo`. Stop the server even if you leave the exercise early. The results appear in terminal B only. This command does not save a report.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `Cannot assess readiness` | Use `echo "$spec"` to check the path and try steps 1–2 with the sample in another terminal. If only your file fails, check the version, YAML syntax and references (`$ref`). If only step 4 fails, check that the profile matches your spec. |
| Output already exists | Do not repeat `init` on an edited file. To repeat step 6, replace `$demo/package` in both steps 6 and 7 with an unused path such as `$demo/package-2`. |
| `unbound` or `unsupported` | The former means no profile entry maps to this test definition. The latter means the generator cannot handle this case. Read `reason` and check [generation support](generating-tests.md). |
| `ready` or `generated` | `ready` describes declared prerequisites. `generated` means a test was created. Neither establishes permission to execute or a passing test. See [Interpreting results](interpreting-results.md). |

<a id="empty-collection"></a>

### Empty Collection

If you see `Generated scenarios: 0 (0 requests)` and `"item": []` in `security.collection.json`, no tests were generated. Before step 7, open `$demo/package/coverage-manifest.json`.

1. Under `"outcomes"`, find `"test_id": "AUTHZ-OBJ-001"` for `GET /orders/{orderId}`.
2. If `status` is `blocked`, read `unmet_requirements`. For `binding_review`, check the rule in step 5-4. For fixture gaps such as `actor_fixture:owner`, `target_authorization` or `isolated_environment`, check step 5-3. For other statuses, see the table above and `reason`.
3. Correct the copy, repeat validation in step 5-4 and generate into a fresh directory such as `$demo/package-2` in step 6. Leave anything you cannot verify unapproved.
4. Once you see **one scenario and two requests**, use the new directory for both the Collection and the environment file in step 7. If the count is still zero, check `coverage-manifest.json` in the new directory.

## Optional comparison with a different profile

Try the bundled example profile with the same orders specification. This command leaves your step 3 file unchanged.

```bash
python scripts/skill_workflow.py readiness --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml
```

This gives `blocked=1` and `Pending binding reviews: 0`. The example profile contains one reviewed mapping. Two users, one order, isolation and authorization remain unverified.

For individual gaps, add `--json` to the step 4 `readiness` command and inspect the zero-based `index` and `missing` in `profile.bindings`. You can also inspect each entry with `python scripts/profile_review.py status --spec "$spec" --profile "$profile"`.
