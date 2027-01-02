# 1-B. Draft a Security Profile from OpenAPI offline

[User Guide](README.md) · [Japanese](../ja/user-guide/your-openapi.md)

Use the orders sample or your own specification to identify candidate tests and missing information. These steps need no AI, Postman or running API. Already have an agent draft? Go to [shared step 2](reviewing-security-profile.md).

| Step | Task |
| --- | --- |
| 1 | [Choose an OpenAPI specification](#step-1) |
| 2 | [Identify candidate tests](#step-2) |
| 3 | [Create a draft Security Profile](#step-3) |
| 4 | [Validate the Security Profile and identify missing information](#step-4) |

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
python scripts/pask.py readiness --spec "$spec"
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
python scripts/pask.py readiness --spec "$spec" --profile "$profile"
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

**For the orders sample, expect `ready=0` here.**

<a id="order-demo"></a>

**Continue to [shared step 2 to review, edit and validate the Security Profile](reviewing-security-profile.md).** Keep this terminal open. Choose 1-B for the orders example or follow the instructions for your own API.

**Returning later?** Run `source .venv/bin/activate` at the repository root. Set `spec` to the specification path, `work` to your workspace and `profile` to the saved configuration path. Skip `init` and repeat [profile validation in step 4 on this page](#step-4).

The workspace is temporary. Configuration and reports include operation paths. Store files you need in an approved private location.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `Invalid arguments` | Check the options with `python scripts/pask.py readiness --help`. |
| `Offline analysis failed` | Check the local setup with `python3 scripts/quickstart.py`. |
| `Cannot read --spec` / `Invalid --spec input` | Check the path with `echo "$spec"`, then check read permissions, the OpenAPI version, YAML syntax and references (`$ref`). |
| `Cannot read --profile` / `Invalid --profile input` | Check the path with `echo "$profile"`, verify read permissions and repeat step 4 to validate the profile against the selected spec. |

## Optional comparison with a different profile

Try the bundled example profile with the same orders specification. This command leaves your step 3 file unchanged.

```bash
python scripts/pask.py readiness --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml
```

This gives `blocked=1` and `Pending binding reviews: 0`. The example profile contains one reviewed mapping. Two users, one order, isolation and authorization remain unverified.

For individual gaps, add `--json` to the step 4 `readiness` command and inspect the zero-based `index` and `missing` in `profile.bindings`. You can also inspect each entry with `python scripts/profile_review.py status --spec "$spec" --profile "$profile"`.
