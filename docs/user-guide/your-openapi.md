# Find authorization test candidates and missing information in an OpenAPI file

[User Guide](README.md) · [Japanese](../ja/user-guide/your-openapi.md)

Imagine an API that retrieves an order by number. Its specification may say how to request an order without saying whether anyone besides the buyer may read it.

Use this guide to **find operations worth testing** and **identify what you need to confirm before generating tests**. For example, testing whether another user is denied access requires knowing who owns the order, who may read it and what response to expect on denial.

Everything runs against local files. No AI client, Postman installation or running API is needed. **You have finished the orders example when you can explain why it generated zero tests.** To exercise a running API, try the [local demo](getting-started.md).

## 1. Choose a specification and workspace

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

## 2. Find the operation you want to test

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

## 3. Save the candidates in a configuration file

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

## 4. Check validity and readiness separately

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

## 5. Try generating tests and inspect the results

See how much of a Postman Collection the current configuration can produce. This sends no requests to the API. **For each repeat, change the first line to use a new directory, for example `package="$work/package-2"`.**

```bash
package="$work/package"
python scripts/generate_postman.py --spec "$spec" --profile "$profile" --output "$package"
echo "$package"
```

For the orders example, `Generated scenarios: 0 (0 requests)` means generation completed. The summary shows 19 mappings awaiting confirmation (`blocked=19`) and 36 definitions without a mapping (`unbound=36`).

Open **`coverage-manifest.json`** in the printed folder using your editor.

1. Find `"outcomes"`, then search within it for `"test_id": "AUTHZ-OBJ-001"`. The same ID appears earlier in the list of supported tests.
2. Check that `operation` identifies `GET /orders/{orderId}`.
3. Read `unmet_requirements` below `"status": "blocked"` to see what prevented generation.

| Missing requirement | What to ask the API owner or test environment administrator |
| --- | --- |
| `binding_review` | Can only the buyer read this order, or is it shared within the company? Should denial return 403, 404 or either? |
| `actor_fixture:owner`, `actor_fixture:non_owner` | Are there separate test accounts for the buyer and the other user with known roles and tenants? |
| `resource_fixture:owner_resource` | Can we use a test order owned by the buyer? |
| `isolated_environment`, `target_authorization` | Is the environment isolated? Who authorized testing and what scope did they approve? |

For your own API, match the step 3 `test_id`, method and path together. One test can apply to several operations.

In the orders example, `security.collection.json` contains `"item": []`. The `security.environment.json` file holds runtime values and starts empty. Leave both files unchanged. Keep any populated copy private and outside Git.

## 6. Decide whether you are done and what comes next

**For the orders example**, finish when you can check all three items.

- [ ] You found the single-order lookup and the proposed check denying access to another user.
- [ ] You verified that `profile.yaml` is valid while the rule remains `proposed`.
- [ ] You can explain one reason the Collection is empty using `unmet_requirements`.

**For your own API**, counts will differ. Record the operation and missing requirements and use the table to follow up. After confirming the facts, review the [configuration fields](security-profile.md) and [example profile](../../examples/security-profile.example.yaml), edit `profile.yaml` and resume at step 4. Keep tokens and real IDs out of the file. Leave unknowns unresolved. Never change approval flags just to generate tests.

**Returning later?** Run `source .venv/bin/activate` at the repository root. Set `spec` to the specification path, `work` to your workspace and `profile` to the saved configuration path. Skip `init`, validate in step 4 and use a new output path in step 5.

The workspace is temporary. Configuration and reports include operation paths. Store files you need in an approved private location.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `Cannot assess readiness` | Use `echo "$spec"` to check the path and try steps 1–2 with the sample in another terminal. If only your file fails, check the version, YAML syntax and references (`$ref`). If only step 4 fails, check that the profile matches your spec. |
| Output already exists | Do not repeat `init` on an edited file. In step 5 change the first line to an unused name such as `package="$work/package-2"` when regenerating. |
| `unbound` or `unsupported` | The former means no profile entry maps to this test definition. The latter means the generator cannot handle this case. Read `reason` and check [generation support](generating-tests.md). |
| `ready` or `generated` | `ready` describes declared prerequisites. `generated` means a test was created. Neither establishes permission to execute or a passing test. See [Interpreting results](interpreting-results.md). |

## Optional comparison with a different profile

Try the bundled example profile with the same orders specification. This command leaves your step 3 file unchanged.

```bash
python scripts/skill_workflow.py readiness --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml
```

This gives `blocked=1` and `Pending binding reviews: 0`. The example profile contains one reviewed mapping. Two users, one order, isolation and authorization remain unverified.

For individual gaps, add `--json` to the step 4 `readiness` command and inspect the zero-based `index` and `missing` in `profile.bindings`. You can also inspect each entry with `python scripts/profile_review.py status --spec "$spec" --profile "$profile"`.
