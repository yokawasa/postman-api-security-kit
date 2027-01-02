# Resume a private policy review

[User Guide](README.md) · [Japanese](../ja/user-guide/project.md)

After [setup](installation.md), run these commands from a trusted checkout. Use sanitized files and symbolic labels only. Keep credentials and real identifiers out of paths and answers.

```bash
.venv/bin/python scripts/pask.py init --spec examples/openapi/orders.yaml
.venv/bin/python scripts/pask.py draft
.venv/bin/python scripts/pask.py review
```

Enter `owner_only`, `user`, `team`, `user`, `team`, `404` on separate lines for the synthetic order. For [agent answers](using-ai-agents.md), replace the second command with `draft --answers "$answers"` using the same CLI prefix. Both use the same proposal and validation. Use `draft --inventory` instead for [manual YAML review](your-openapi.md) of all structural matches. Work on a separate copy for manual edits.

Read the matrix, including operations without rules. Choose `confirm`, or `edit` to replace exact denial codes. Check the diff and type `save` to create a separate validated copy. Use `skip` or `unresolved` to revisit later. Anything else cancels. Missing or contradictory facts require clarification. Review confirms policy only. Follow [shared review](reviewing-security-profile.md) for fixtures, isolation and independent authorization.

In a fresh terminal at the same root run `.venv/bin/python scripts/pask.py status`. Inspect the printed paths for the draft, reviewed copy, matrix and readiness. Keep the entire `.postman-security/` directory private and ignored. Commit only sanitized policy copies and specs after review. Status returns 1 for changed or missing files and 2 for invalid state. Restore original files or start separately. To reset, move the entire private directory to a secure backup before initialization. Never discard previous snapshots. Use one project per working directory.

## Seven synthetic reads

Use a separate directory per example, with absolute paths to the interpreter, script and spec. In other repositories add `.postman-security/` to `.gitignore` first. Choose the spec from `examples/openapi/`. Each row gives the draft options and successive answers. Confirm the displayed policy only if it matches. These examples remain blocked on fixture and target review.

| Spec | Draft options | Answers in order |
| --- | --- | --- |
| orders.yaml | none | owner_only, user, team, user, team, 404 |
| orders-query.yaml | none | owner_only, user, team, user, team, 404 |
| orders-tenant.yaml | optional `--shared-reader-role reader` | tenant_shared_cross_denied, user, a, user, b, 404 |
| tenant-list.yaml | `--policy tenant_list` | a, user, yes |
| field-visibility.yaml | `--policy fields_detail` | 1, a, owner, reader, id description, unitCost, yes |
| field-visibility.yaml | `--policy fields_list` | 0, a, owner, reader, id description, unitCost, yes |
| role-read.yaml | `--policy admin_only` | a, 404, yes |

For a Codex or Claude Code smoke test, ask each client to walk through a row offline, ask for each missing fact, show the operation and expected access and pause before confirmation. Compare the saved matrix and exact statuses with manual entry. Agents can use the same interactive CLI. The structured answers file supports the first three rows only. Automated CLI tests cover all seven. Neither live client walkthrough was measured.
