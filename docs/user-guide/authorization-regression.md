# Review authorization changes in a pull request

[User Guide](README.md) · [Japanese](../ja/user-guide/authorization-regression.md)

After [installation](installation.md), run this offline example from the repository root. It creates a temporary revision with a new operation and removes the tenant check while keeping all three access decisions.

```bash
work=$(mktemp -d)
spec=examples/openapi/orders-tenant.yaml
profile=examples/security-profile-tenant.example.yaml
cp "$spec" "$work/new.yaml"
printf '\n  /summary:\n    get:\n      responses: {"200": {description: OK}}\n' >> "$work/new.yaml"
sed '/^bindings:/,$d' "$profile" > "$work/new-profile.yaml"
echo 'bindings: []' >> "$work/new-profile.yaml"
python scripts/authorization_regression.py \
  --previous-spec "$spec" --previous-profile "$profile" \
  --spec "$work/new.yaml" --profile "$work/new-profile.yaml"
```

Expect one new operation without rules and two lost planned checks (owner baseline and denial). Both were blocked before removal. The peer already lacked a check. Ask who may read the summary, what replaces the removed checks and why. Record the rationale and any follow-up owner in the PR.

## Read your own diff

Supply the base files as the previous pair and the proposed files as the current pair. Both must pass validation with the same installed generator. Use `--format json` for automation. Findings exit successfully. Invalid inputs stop the comparison and the message names the failing input. Exit code 3 means that the current pair passed and only the previous pair failed. The validation job then reports a skipped comparison.

- Match operations by method and path, then rows by resource and actor. Renames appear as removal and addition. One declared rule, even an unknown decision, takes an operation off the missing-rule list. Review individual gaps too.
- Check changes to inherited or explicit OpenAPI security requirements, including scope names. Review scheme definitions, response contracts and implementation changes separately. This is a planning diff of [matrix rows](authorization-matrix.md). It cannot establish runtime behavior.
- A lost check is a supported template leg removed from a row or a generated leg that becomes blocked or unsupported. When checks change, `no checks` means that side has no planned check for the row. `blockers none` means the listed checks have no reported unmet prerequisites. Neither establishes a passing result. Changed expectations appear side by side. An existing question means the same row had the same gap category. Check the source diff for notes, fixture references and oracle text.
- Optionally add `--previous-collection` and `--previous-review` with the original export and [reviewed worksheet](postman-reuse.md). Only prior reuse selections on changed rows appear. Recheck those positions in the original Collection. Review the new export independently. The tool does not compare scripts or transfer approvals.

This repository's validation job compares the base and proposed merge for the tenant example. If a base file is absent at the configured path, the job records a skip. For renamed files, supply the old paths for the previous pair. Try the [browser exercise](external-pilot.md) to practice reading the report. Publish only reviewed public inputs to the job summary. Reports contain operation paths, actor and resource labels, roles, tenant labels and field names. Keep private comparisons local.
