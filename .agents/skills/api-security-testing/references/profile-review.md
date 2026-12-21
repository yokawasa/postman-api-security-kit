# Proposed Security Profile and readiness

Use `scripts/skill_workflow.py propose` to create a **new** YAML draft. The helper accepts only supported `AUTHZ-OBJ-001` GET candidates, explicit owner-only intent, distinct role/tenant *labels* and documented denial status 403/404.

Run `scripts/security_profile.py validate` and `refine` before explaining any result. The proposer leaves every actor/resource fixture as `missing`, the binding as `proposed`, and target authorization/isolation as `false`. This is intentional, not an error.

Present the review summary:

- Operation to check, e.g. `GET /orders/{orderId}`.
- Owner role, peer role and tenant labels; who is **expected** to be denied.
- Reviewed denial status choices, and unknown data that still prevents execution.
- Confirmation that no credentials, real object IDs or API requests were used.

Do not write `confirmed`, `verified` or `authorization_confirmed: true` as a workaround. Existing real-target approval is only a user-entered Boolean and not tamper-resistant. Phase 9 will address stronger human provenance and execution gates; until then use only the synthetic loopback demo for guided execution.

Proposed profiles must never overwrite an existing reviewed file. Choose a new output path; do not use CLI flags to force overwrite.

Phase 9 adds `scripts/profile_review.py status` for structured, machine-readable unmet requirements and `merge-proposals` for new-file-only, non-destructive merging. Existing confirmed bindings, target flags and verified fixtures cannot be upgraded or replaced by an untrusted proposal. The Ed25519 approval mechanism is a runner-side check; **a trusted signing key and isolated executor are still required** to enforce human approval against an unrestricted agent. The agent must not choose the `--trusted-public-key` or `--nonce-store` values; only an independently controlled executor can supply these trust anchors. Do not run real-target tests from the agent's shell.
