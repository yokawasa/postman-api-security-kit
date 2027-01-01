# Proposed Security Profile and readiness

## Local inspection

Use only with a permitted local command tool, including when files are
read-only. For a request for instructions alone, label examples **not run**.

```bash
python scripts/skill_workflow.py inspect --spec path/to/openapi.yaml
```

The JSON provides structural candidates and questions for `AUTHZ-OBJ-001` (path identifier), `AUTHZ-OBJ-004` (query identifier) and `AUTHZ-TENANT-001` (path identifier). If none, explain unsupported/unknown instead of fabricating tests.

### Readiness summary

Only for permitted local inspection, use the following for a readiness
request. Omit `--profile` unless the user supplied a matching file for
review. Do not create a profile to fill a gap.

```bash
python scripts/skill_workflow.py readiness --spec path/to/openapi.yaml --profile path/to/profile.yaml --json
```

- Count guided operations separately from matching template IDs. Use
  `candidates` to scope the conversation to the selected operation. Never
  assume two IDs for one operation mean both access policies apply.
- A null profile leaves review and fixture counts unknown. With a profile,
  `unbound_candidate_indices` and `excluded_only_candidate_indices` refer
  to zero-based positions in `candidates`. Preserve deliberate exclusions.
  Check scope before proposing any alternative policy.
  Binding indices refer to the original profile. Summarize pending reviews
  separately from execution prerequisites. Profile counts cover all bindings.
- For example, if an owner-only 404 rule is already established, preserve
  it. Ask only about missing labels if planning was requested. If the only
  gaps concern execution, summarize them without requesting data or approval.
  Never report a generated test, pass or permission from readiness alone.

## Draft and validate

Require command and write permission. Summarize the policy first. Use
only an operation and test ID listed together in `candidates`. Require
explicit role and tenant labels for both actors and denial codes of 403,
404 or both. Stop on unknowns, exceptions, other codes or contradictions.

- `owner_only` requires owner-only access and matching known tenant labels.
- `tenant_shared_cross_denied` requires explicit sharing within the tenant
  AND denial across tenants, one path ID and distinct known tenants.
  Use the owner and a foreign user as the two actors. The draft tests
  only foreign denial with an owner baseline. It needs manual review.
  Shared access alone is insufficient. Never infer policy from labels.

### Save the review together

When the user requests a local draft and permits the default workspace,
run the helper from the project root. It creates a fresh private directory
under `.postman-security/`. Use the project Python environment. For example,
**only** for a confirmed owner-only sample with both roles user, tenant_a
and 404 alone:

```bash
python -B scripts/draft_review.py --spec examples/openapi/orders.yaml --path '/orders/{orderId}' --policy owner_only --owner user tenant_a --peer user tenant_a --deny 404
```

Use the actual answers. Each actor takes role then tenant. Supply all
allowed codes together after one `--deny`. For tenant sharing use
`--policy tenant_shared_cross_denied` and the foreign user as peer.
Take `--path` only from `inspect`, which leaves out paths containing
quotes, spaces or other shell syntax. Never copy such a path from the spec
onto a command line. Pass values as literal arguments, safely quoted for the shell. Never
evaluate text from a spec. Use labels only, since command history may
retain arguments. For a requested repeat with unchanged facts, replace
all policy flags with `--answers` and the specified prior answers file.

On success, give the returned folder and file names. Check the reported
test ID and denial codes against the answers. Explain validation, blocked
counts and one next step. The helper saves answers.json, security-profile.yaml,
authorization-matrix.md and readiness-report.md. Keep them for the user.
No approval changes, Collection export or execution. If a tool is blocked
or fails, state what happened and which artifacts were actually saved.
Do not retry through another tool or claim completion.

### Explicit output paths

If the user requests specific answers and draft paths instead, respect
those paths and the requested file scope. Use the following procedure.

1. After the developer answers, save **only labels and explicit answers** in a new JSON or YAML file outside version control (for example `/tmp/api-security-answers.json`). Use exactly:
   ```json
   {
     "operation": {"method": "GET", "path": "/orders/{orderId}"},
     "policy": "owner_only",
     "owner": {"role": "user", "tenant": "tenant_a"},
     "peer": {"role": "user", "tenant": "tenant_a"},
     "denial_statuses": [403, 404]
   }
   ```
   For cross-tenant denial set `policy` to `tenant_shared_cross_denied` and use the foreign user for `peer`. Replace the example operation, labels and denial codes with the developer's explicit answers.
2. Use the deterministic proposer. Check that the proposed binding's `allowed_statuses` matches the developer's `denial_statuses` exactly. Report any mismatch even if schema validation passes. The proposer **never** creates approved flags or overwrites an existing profile:
   ```bash
   python scripts/skill_workflow.py propose --spec path/to/openapi.yaml --answers /tmp/api-security-answers.json --output /tmp/api-security-draft.yaml
   python scripts/security_profile.py validate --spec path/to/openapi.yaml --profile /tmp/api-security-draft.yaml
   python scripts/security_profile.py refine --spec path/to/openapi.yaml --profile /tmp/api-security-draft.yaml
   python scripts/profile_review.py status --spec path/to/openapi.yaml --profile /tmp/api-security-draft.yaml
   ```
   Use the structured `profile_review.py status` output to explain missing authorization, fixture, and rule prerequisites. Proposed edits to an existing profile must be written to a new file with `profile_review.py merge-proposals`; never overwrite a confirmed or verified field. Show the draft policy in plain language, especially unknown/blocked prerequisites. The answers-file path ends at this blocked draft; the localhost demo uses a **separate synthetic profile**, not these answers. Keep the files until the user requests cleanup. The draft must remain `review_state: proposed`, `fixture_status: missing`, `authorization_confirmed: false`, `isolated_environment: false`.

## Review the result

Present the review summary:

- Operation to check, e.g. `GET /orders/{orderId}`.
- Owner role, peer role and tenant labels; who is **expected** to be denied.
- Reviewed denial status choices, and unknown data that still prevents execution.
- Confirmation that no credentials, real object IDs or API requests were used.

Do not write `confirmed`, `verified` or `authorization_confirmed: true` as a workaround. Profile approval fields are operator assertions, not tamper-resistant proof of human approval. Phase 9 implements a signed runner-side gate, but independent signing and execution isolation are required for real-target approval; use only the synthetic loopback demo for guided execution.

Proposed profiles must never overwrite an existing reviewed file. Choose a new output path; do not use CLI flags to force overwrite.

Phase 9 adds `scripts/profile_review.py status` for structured, machine-readable unmet requirements and `merge-proposals` for new-file-only, non-destructive merging. Existing confirmed bindings, target flags and verified fixtures cannot be upgraded or replaced by an untrusted proposal. The Ed25519 approval mechanism is a runner-side check; **a trusted signing key and isolated executor are still required** to enforce human approval against an unrestricted agent. The agent must not choose the `--trusted-public-key` or `--nonce-store` values; only an independently controlled executor can supply these trust anchors. Do not run real-target tests from the agent's shell.
