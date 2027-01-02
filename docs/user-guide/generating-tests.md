# 3. Generating Tests

[User Guide](README.md) · [Japanese](../ja/user-guide/generating-tests.md)

Continuing the walkthrough? Jump to the [orders sample](#order-demo).

For an authorized API with an operator-reviewed Security Profile:

```bash
python scripts/generate_postman.py \
  --spec your-openapi.yaml \
  --profile /tmp/your-profile.yaml \
  --output /tmp/my-security-tests
```

For your API, substitute your specification, reviewed copy and a fresh output path above. Once the intended tests are generated and execution is authorized, [continue to step 4](running-tests.md).

The generator writes a Postman Collection v2.1, a **blank** environment template, and a coverage manifest. It refuses to overwrite an existing directory; use a new destination each time.

**Why is `item: []` empty?** The example `examples/security-profile.example.yaml` is intentionally blocked. A profile must have target authorization, isolated environment, verified fixtures, explicit authorization rules and a confirmed binding before the supported BOLA scenario can be generated.

Inspect the cause using:

```bash
python - <<'PY'
import json
p = json.load(open("/tmp/my-security-tests/coverage-manifest.json"))
for row in p["outcomes"]:
    if row["test_id"] == "AUTHZ-OBJ-001":
        print(json.dumps(row, indent=2))
PY
```

The generator supports seven GET templates. The other 48 catalog scenarios remain declarative. The generated environment contains no credentials, base URL or fixture IDs.

To see a **populated, runnable localhost-only example**, follow [Getting Started](getting-started.md) or the [query BOLA and cross-tenant demos](../read-authorization-templates.md). Do not copy its demo-only approval settings into a real-world profile.

## Check a shared read

For the [tenant example](../../examples/security-profile-tenant.example.yaml), add `shared_reader: same_tenant_peer` to the `AUTHZ-TENANT-001` binding in a local copy. Review this change with the API owner. Use only when the owner and peer have explicit `allow` rules for the same object and operation, and the peer may see the fixture marker. Verify three separate identities and their tenant assignments. Different tokens alone cannot prove different identities. The bundled runner refuses to start when tokens repeat. A direct Postman run does not: the script reports an error, but the requests are still sent and assertions can show as passed. Treat any script error as a failed run. Leaving out the field preserves the two-request test.

For the synthetic demo, start the [local server](getting-started.md) in secure mode. Run these commands in another terminal. The demo sets the field for you.

```bash
work=$(mktemp -d)
python examples/demo/prepare.py --shared-read --port 8765 --output "$work/package"
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
python scripts/coverage_report.py --package "$work/package" --execution "$work/results/security-execution.json"
```

Expect four passing assertions for three rules. Restart the server on the same port with `--mode overrestricted` and repeat the commands with a new work directory. The runner exits with status 1. Read the report even after that failure. Only the peer should fail. With `--mode vulnerable`, only foreign access denial should fail. A failed owner baseline leaves both other results unknown.

## Check the scope of a tenant list

Start the [local demo](getting-started.md) in secure mode. From a second terminal, request the complete list without sending a tenant filter.

```bash
work=$(mktemp -d)
python examples/demo/prepare.py --list-scope --port 8765 --output "$work/package"
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
python scripts/coverage_report.py --package "$work/package" --execution "$work/results/security-execution.json"
```

Expect one GET and three passing assertions. Restart in `--mode vulnerable` and repeat in a fresh directory. A foreign order fails the tenant and ID checks. In `--mode overrestricted`, a missing order fails only the ID check. Both failures give exit code 1. Run the report command even then.

For your API, compare the [contract](../../examples/openapi/tenant-list.yaml) and [unapproved profile](../../examples/security-profile-list.example.yaml). Use `AUTHZ-TENANT-003` with `filtered` on both the rule and binding. Use a static bearer GET returning a complete JSON array of objects with string `id` and `tenantId`. Only an optional `tenantId` query parameter is supported. For a route without this parameter, document the structural override after manual review. Skip paginated, wrapped and empty lists.

Independently verify the actor, seed records in at least two tenants and confirm isolation before setting `isolation_verified`. Supply the expected tenant in `list_orders_tenant` and all visible IDs in `list_orders_ids` as a JSON string such as `["a","b"]` in the private runtime environment. The names use the resource fixture alias. Derive expectations from the fixtures independently of the response. Order is irrelevant. Duplicates, missing records and unexpected IDs fail. [Independent approval](running-tests.md) is required for real targets.

A non-200 response or a body that is not a JSON array fails the run and leaves list scope unknown. With multiple filtered bindings, use the generated variable names. They include the rule ID suffix to separate expectations.

## Check field visibility

Start the [local demo](getting-started.md) in secure mode. In another terminal run the detail check, then repeat with `--fields list` in a fresh directory.

```bash
work=$(mktemp -d)
python examples/demo/prepare.py --fields detail --port 8765 --output "$work/package"
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
python scripts/coverage_report.py --package "$work/package" --execution "$work/results/security-execution.json"
```

Both GETs must return 200 and the same expected records. The owner must see populated visible and protected fields. The reader must receive exactly `id` and `description` on every record. Expect four passing assertions. Restart with `--mode vulnerable` (a protected key remains with a null value) or `--mode overrestricted` (missing description). Both exit with code 1 and fail the reader rule. Run the report even after failure. An invalid baseline leaves reader visibility unknown. With a valid baseline, a protected key in any returned 200 record fails the rule even if IDs differ. Other record mismatches leave visibility unknown.

Compare the [contract](../../examples/openapi/field-visibility.yaml) and unapproved [detail](../../examples/security-profile-field-detail.example.yaml) and [list](../../examples/security-profile-field-list.example.yaml) profiles. Verify two distinct same-tenant accounts and isolated fixtures before setting `isolation_verified`. Supply separate tokens and an independently known `fixture_orders_id` or a nonempty JSON array of unique strings in `list_orders_ids`. Use a bearer GET with one final path ID or a complete array without parameters. A hand-written `AUTHZ-PROP-006` binding also needs `structural_override: true` and a `structural_override_reason` of at least 20 characters, because the catalog entry expects a query identifier. Review the route before adding them, as in the list example. Only top-level scalar fields are checked. Nested filtering, masking and value equality are outside scope. Real targets require [independent approval](running-tests.md).

Use the exact names in the generated `security.environment.json`. Adding a second filtered binding for the same field template gives each fixture variable a rule-specific suffix before `_id` or `_ids`. Update existing runtime inputs accordingly. If you tried the three-assertion field preview, regenerate the package and rerun it with fresh approval before reporting. Its results lack the separate protected-key check.

## Check role restrictions

Start the [local demo](getting-started.md) in secure mode. Run these commands in a second terminal.

```bash
work=$(mktemp -d)
python examples/demo/prepare.py --role-read --port 8765 --output "$work/package"
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
python scripts/coverage_report.py --package "$work/package" --execution "$work/results/security-execution.json"
```

Both accounts request the same report. The administrator must receive 200 with the expected string in `canary`. The member must receive 403 without the marker. Expect three passing assertions. Restart with `--mode vulnerable` to see the member rule fail, or `--mode overrestricted` to see the administrator fail and member access remain unknown. Repeat in a fresh directory and run the report even after exit code 1.

For a manually reviewed `AUTHZ-FUNC-008` binding, compare the [contract](../../examples/openapi/role-read.yaml) and [unapproved profile](../../examples/security-profile-role.example.yaml). Use a static bearer GET without parameters or a body. Verify the two active accounts, their admin and member roles, and the isolated report in one tenant before setting `isolation_verified`. Supply separate tokens and an independently seeded, unique synthetic `canary_report` in the private environment. Use the generated names for multiple reports. Accept only documented 403 or 404 denials. A marker check cannot detect unrelated data leaks or prove that a credential is active. Real targets require [independent approval](running-tests.md).

<a id="order-demo"></a>

## Orders sample

Use the [copy validated in step 2](reviewing-security-profile.md#order-demo).

In terminal B, use the configuration you validated in step 2 and the orders specification to generate tests. This sends no API requests.

```bash
python scripts/generate_postman.py --spec examples/openapi/orders.yaml \
  --profile "$demo/profile.yaml" --output "$demo/package"
echo "$demo/package/security.collection.json"
```

- Expect `Generated scenarios: 1 (2 requests)`. If you used 1-B, the other 18 mappings should remain `blocked`. You reviewed only one.
- Open the printed file. Under `item`, find `AUTHZ-OBJ-001` and the two GET requests named `Owner baseline` and `Non-owner access`.

[Continue to step 4](running-tests.md#order-demo) once you see **one scenario and two requests**. For zero requests, see [Empty Collection](#empty-collection).

### Troubleshooting

| Symptom | What to do |
| --- | --- |
| Output already exists | Do not repeat `init` on an edited file. To repeat step 3, replace `$demo/package` in both steps 3 and 4 with an unused path such as `$demo/package-2`. |
| `unbound` | No profile entry maps to this test definition. If you intended to include it, check for its test ID in the Security Profile’s `bindings`. |
| `unsupported` | The generator cannot handle this case. Read `reason` for the operation in `coverage-manifest.json` and compare the stated limitation with your specification. |
| `ready` or `generated` | `ready` describes declared prerequisites. `generated` means a test was created. Neither establishes permission to execute or a passing test. See [Interpreting results](interpreting-results.md). |

<a id="empty-collection"></a>

### Empty Collection

If you see `Generated scenarios: 0 (0 requests)` and `"item": []` in `security.collection.json`, no tests were generated. Before step 4, open `$demo/package/coverage-manifest.json`.

1. Under `"outcomes"`, find `"test_id": "AUTHZ-OBJ-001"` for `GET /orders/{orderId}`.
2. If `status` is `blocked`, read `unmet_requirements`. For `binding_review`, check the rule in step 2-4. For fixture gaps such as `actor_fixture:owner`, `target_authorization` or `isolated_environment`, check step 2-3. For other statuses, see the table above and `reason`.
3. Correct the copy, repeat validation in step 2-4 and generate into a fresh directory such as `$demo/package-2` in step 3. Leave anything you cannot verify unapproved.
4. Once you see **one scenario and two requests**, use the new directory for both the Collection and the environment file in step 4. If the count is still zero, check `coverage-manifest.json` in the new directory.
