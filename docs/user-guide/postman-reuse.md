# Reuse existing Postman checks

[User Guide](README.md) · [Japanese](../ja/user-guide/postman-reuse.md)

After [installation](installation.md), try the [synthetic Collection](../../examples/postman/tenant-checks.json) from the repository root. No Postman CLI, credentials or server are needed. The tool reads local files and never runs scripts, resolves variables or sends requests.

## Find candidates

```bash
work=$(mktemp -d)
review_tenant_checks() {
  python scripts/review_postman.py --spec examples/openapi/orders-tenant.yaml \
    --profile examples/security-profile-tenant.example.yaml \
    --collection examples/postman/tenant-checks.json "$@"
}
review_tenant_checks --save "$work/review.json"
echo "$work/review.json"
```

One owner check appears against all three rules for the same operation. None is selected. The second request has no test script. Positions are one-based. `root.1.1#1` means the first event on the first item inside the first folder. An inherited event uses its own folder or Collection position. Inspect the original export at those positions.

The tool compares method and path against OpenAPI, preferring literal routes over whole-segment parameters. It ignores host and query, accepts a leading base variable, DNS host or localhost with an optional port and skips ambiguous matches. Use matching path prefixes. Prefer full HTTP URLs. Without a scheme, a DNS name needs three or more labels or an explicit port. A dotted relative prefix can resemble a host, so check the original path. A variable scheme (`{{protocol}}://`), consecutive leading variables (`{{base_url}}{{prefix}}/`) and a single-label host other than `localhost` (`api:8080/`) do not match. A nonempty enabled test script is only a hint. It might contain comments, setup or irrelevant assertions. The tool cannot infer the acting account, live URL, result or assertion semantics.

## Record a decision

Open the worksheet locally. For each candidate, check the actor, credentials source, tenant, resource, expected status and data assertions against the [authorization matrix](authorization-matrix.md). Change only `review` and fixture `seconds`. In this example, choose `reuse` for the owner and `reject` for the other two. Leave uncertain pairs `pending`. An unknown policy needs clarification first.

```bash
review_tenant_checks --review "$work/review.json"
```

Expect one of three rules selected after those edits. Multiple selected checks count once per rule. Use `--format json` for reporting. Only worksheets created with `--save` are review inputs. Changed source bytes require a fresh worksheet so moved requests and policy edits cannot silently inherit decisions. This consistency check provides no signature or approval. Changing `fixture_status` changes the profile too, so finish timing and review before you edit it.

## Measure preparation time

The checklist lists each profile actor and resource once, including shared and unbound entries. Record whole seconds spent preparing or rechecking each fixture, or use the timer below. Press Enter to start and finish each task, or type `s` to skip before starting. Use synthetic data for practice. Never type credentials at a prompt.

```bash
review_tenant_checks --review "$work/review.json" --time --save "$work/timed.json"
review_tenant_checks --review "$work/timed.json" --format json
```

Timing requires a new `--save` path. If interrupted at a prompt, completed times are saved. Resume with `--time`, `--review` pointing to that file and another new `--save` path. Only untimed tasks are prompted. Zero is recorded time and `null` means unmeasured. Compare totals for the same fixtures with the same timing boundaries and no missing measurements. Keep approval waits and execution time separate. Omit `--collection` from the initial command for a fixture-only checklist.

For your project, substitute your OpenAPI file, reviewed profile and private Collection v2.1 JSON export. Split large inputs above 50,000 candidate pairs. Keep the files private. Reports include profile labels and operation paths, positions and input fingerprints. Collection names, bodies, URLs, scripts and headers are omitted. Neither timing nor selection changes fixture status, test generation or coverage. [Independent execution approval](running-tests.md) still applies.
