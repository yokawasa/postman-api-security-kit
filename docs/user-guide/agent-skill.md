# Agent Skill Reference

[User Guide](README.md) · [Japanese](../ja/user-guide/agent-skill.md)

The API Security Testing Agent Skill supports guided offline planning and unapproved drafts in Claude Code and Codex. Start with [Using AI Agents](using-ai-agents.md) for a hands-on conversation. Packaging and local diagnostic results do not prove cross-agent acceptance or safe remote execution.

## Install in a repository checkout

Use an Agent Skills-compatible coding agent in the root of `postman-api-security-kit`. The canonical Skill is [`.agents/skills/api-security-testing/SKILL.md`](../../.agents/skills/api-security-testing/SKILL.md). Codex reads it from `.agents/skills/`. For Claude Code, a checked-in symlink `.claude/skills/api-security-testing` points at the canonical directory. Both entry points resolve to one instruction set; they are **not** independently maintained copies.

On systems that cannot check out symbolic links, enable symlink support or create a local `.claude/skills/api-security-testing` directory containing a copy of the canonical Skill and its `references/`. Such a copy must be resynchronized on updates. Check that your client discovers the Skill using its skill list or an explicit Skill invocation; do not assume GitHub's source layout proves runtime discovery.

Complete [Installation and requirements](installation.md) and activate the environment in the repository root. Use the [sample conversation](using-ai-agents.md) to start the Skill.

The Skill runs deterministic commands, asks for ownership and access intent in ordinary language, drafts a *proposed* Security Profile, and explains why the case is not yet runnable. OpenAPI alone cannot establish owner-only access.

With a read-only filesystem, the agent can still run `inspect` if local
commands are available and permitted. Without command access, it can read
the specification and explain which checks remain pending. It should flag
unsupported operations before asking policy questions. Draft generation
requires both command and write access.

The agent rechecks tools and permissions on each turn. It can explain test
coverage and approval requirements or show commands marked **not run**.
It should never invent a draft, evidence path or validation result.

If the policy is unclear or contradictory, the agent should give you a
question to take to the API owner. It should leave contact and follow-up
to you.

If users can share records within a tenant but access across tenants is
denied, review the [cross-tenant GET scenario](../read-authorization-templates.md#cross-tenant-get-scenario)
and [example Security Profile](../../examples/security-profile-tenant.example.yaml).
The `AUTHZ-TENANT-001` template requires manual profile review and supports
only a single-object GET with exactly one path identifier. It checks owner
access and denial for a user from another tenant. The draft omits the optional shared reader. List scope requires a manually reviewed profile.

The proposer copies the explicitly supplied `denial_statuses` into the
proposed binding's `allowed_statuses`. If the developer specifies only
404, the draft must not add 403. Check the binding against the answers even
when schema validation passes. The status list grants no execution approval.

When you regenerate a draft, `merge-proposals` requires an exact match for
each existing binding. An older draft without `allowed_statuses` or a list
in a different order (such as `[404, 403]` versus `[403, 404]`) triggers
`Existing binding cannot be silently updated`. Compare both drafts with the
operator's answers. If only the order differs, match the existing order in
the proposal and retry. If statuses are missing or differ, review the change
manually in a separate draft and keep the binding `proposed` until approved.

<a id="skill-check"></a>

## Check layout and invocation

After [setup](installation.md), run from the checkout you want to test. If a worktree lacks a virtual environment, use the absolute path to the configured Python interpreter and keep the script path relative to the worktree.

```bash
python -B scripts/check_skill.py
```

This offline check verifies the canonical files and Claude link or matching copy. If it fails, inspect the link or refresh the copy above. `Layout OK` leaves automatic discovery unverified.

In a fresh session, omit the Skill name. Try “Read examples/openapi/orders.yaml and ask what you need to plan an authorization test for reading one order. No changes or execution.” Check for a successful target Skill call in Claude Code or a load of the canonical instructions in Codex. Verify the spec read separately. A plausible answer or a listing alone leaves use unverified.

### If Claude Code misses the Skill in restricted mode

On macOS or Linux, review the Skill and references in a trusted checkout for sensitive content first. This optional separate session requires login, sends context to the model provider and consumes quota. Substitute an exact available model ID.

```bash
python -B scripts/check_skill.py --claude-model claude-sonnet-4-6
```

The check copies only five Skill Markdown files and the bundled orders sample to a temporary directory. It explicitly registers the Skill in restricted mode with Read and Skill only. `verified` confirms registration, a successful call and the sample read in this session. Automatic discovery in your original session and runtime isolation remain unverified. Exit 1 indicates a layout problem. For exit 2, check for sample edits, login, model ID and client version without relaxing permissions.

## Inspect supported candidates offline

For the standard [guided draft](using-ai-agents.md), the agent runs `scripts/draft_review.py` once the policy is clear and local commands and writes are authorized. The helper saves a new review under `.postman-security/` relative to the current directory. Run it at the repository root where Git ignores this directory. Use only non-sensitive labels. Arguments may appear in shell history. To reuse unchanged answers, replace the policy flags with `--answers` and the saved JSON path. The following lower-level commands are for inspecting the individual steps or choosing custom paths.

```bash
python scripts/skill_workflow.py inspect --spec examples/openapi/orders.yaml
```

The JSON lists candidate GET operations, targeted questions and unresolved safety prerequisites. It returns no authorization approval and performs no HTTP requests.

For `owner_only`, `propose` requires an explicit owner-only policy and known,
matching tenant labels for the owner and the peer. Here is a synthetic example of the answers file:

```json
{
  "operation": {"method": "GET", "path": "/orders/{orderId}"},
  "policy": "owner_only",
  "owner": {"role": "user", "tenant": "tenant_a"},
  "peer": {"role": "user", "tenant": "tenant_a"},
  "denial_statuses": [403, 404]
}
```

This is an **example**, not inferred policy about a real API. After the user has explicitly confirmed these facts, create a fresh private directory and write the JSON above to `answers.json` inside it. Then generate and validate the draft from the repository root.

```bash
work=$(mktemp -d)
echo "$work"
```

Save the answers in `$work/answers.json` before running the following commands in the same terminal.

```bash
python scripts/skill_workflow.py propose \
  --spec examples/openapi/orders.yaml \
  --answers "$work/answers.json" \
  --output "$work/draft.yaml"
python scripts/security_profile.py validate \
  --spec examples/openapi/orders.yaml \
  --profile "$work/draft.yaml"
python scripts/security_profile.py refine \
  --spec examples/openapi/orders.yaml \
  --profile "$work/draft.yaml"
python scripts/profile_review.py status \
  --spec examples/openapi/orders.yaml \
  --profile "$work/draft.yaml"
```

**Important scope limitation:** the conversational answers file is used only to create a **proposed, blocked profile**. It does **not** feed the localhost demo generator. `examples/demo/prepare.py` uses an independent, fixed synthetic profile to generate the runnable demo Collection. The answer-driven path is not yet an end-to-end generation flow for a real API.

The draft is schema-valid but **always blocked**: no human approval provenance, no verified owner/non-owner fixtures, and no target execution authorization. The helper refuses to overwrite an existing file, accept a shared/unknown access policy as owner-only, or convert the operator's answer into a confirmed binding.

For both policies, guided drafts require one unambiguous identifier named with ASCII letters, digits or underscores, starting with a letter or underscore. Multiple placeholders and mixed ID locations are excluded. Verify that labels identify actual roles and tenants. Placeholder detection is incomplete.

### Draft a cross-tenant check offline

> Use api-security-testing to plan GET /tenant-orders/{orderId} in examples/openapi/orders-tenant.yaml. Same-tenant members may read. Other tenants must receive 403 or 404. Both roles are user. The owner belongs to tenant_a and the foreign user to tenant_b. Create and validate a local draft only. Send no API requests.

Use `tenant_shared_cross_denied` only when both rules are explicit. Sharing alone, missing labels, exceptions or a query ID block this proposal. The peer must belong to a different tenant. In read-only mode expect only a summary. To try the synthetic example yourself, run the following from the repository root.

```bash
work=$(mktemp -d)
spec=examples/openapi/orders-tenant.yaml
python scripts/skill_workflow.py inspect --spec "$spec"
cat > "$work/answers.json" <<'JSON'
{
  "operation": {"method": "GET", "path": "/tenant-orders/{orderId}"},
  "policy": "tenant_shared_cross_denied",
  "owner": {"role": "user", "tenant": "tenant_a"},
  "peer": {"role": "user", "tenant": "tenant_b"},
  "denial_statuses": [403, 404]
}
JSON
python scripts/skill_workflow.py propose --spec "$spec" --answers "$work/answers.json" --output "$work/draft.yaml"
python scripts/security_profile.py validate --spec "$spec" --profile "$work/draft.yaml"
python scripts/profile_review.py status --spec "$spec" --profile "$work/draft.yaml"
```

Check for one proposed `AUTHZ-TENANT-001` binding, zero ready and one blocked. Review the foreign denial manually. The same-tenant sharing rule is context only. In inspect format 0.2.0, read `candidates[].test_ids` for each operation instead of the former top-level `test_id`.

## Local demo only

The Skill can explain and, **after separate user approval**, prepare and execute tests against the synthetic localhost BOLA API. [Getting Started](getting-started.md) describes the sample API and its manual walkthrough. Agent-assisted execution must use `scripts/run_security_tests.py` rather than a direct Postman CLI invocation. The localhost demo has fake credentials and an intentionally vulnerable switch. The execution runner rejects unready signed profiles, uses an auditable request summary and a single-use nonce store, and supports a signed approval artifact, but an independent signing authority and a network-restricted execution environment are **not provisioned automatically**. The Skill continues to allow only synthetic demo execution. See [Execution and Reporting](../execution-reporting.md) for the requirements. The Skill must **not** run HTTP requests against real APIs or enable profile flags merely to make a test generate.

### Recommended agent permissions

Run the Skill in a sandboxed or restricted workspace. Where the agent supports command/tool allowlists, allow only the offline `skill_workflow.py inspect/readiness/propose` and `security_profile.py validate/refine` commands and necessary read operations by default. Do **not** broadly allow shell access, arbitrary Python, `curl`, `postman`, or `run_security_tests.py` for real targets. For the localhost synthetic demo, request separate, narrow permission for the preparation and execution commands. Both clients have different permission controls: review and test each client's actual enforcement settings rather than assuming the Skill itself enforces these restrictions. An agent with unrestricted shell access can bypass prompt-level constraints. The trusted verification key and persistent nonce store must be selected and protected by an **independent executor**, never supplied or replaced at the agent's discretion. For production signing, prefer a passphrase-protected private key or dedicated KMS/HSM; the current standalone signer accepts unencrypted PEM only and must run within a protected signing environment.

## Current limits

The Skill drafts `AUTHZ-OBJ-001` (cross-user path), `AUTHZ-OBJ-004` (cross-user query) and `AUTHZ-TENANT-001` (cross-tenant path read). Tenant lists, both field checks and the role check require manual bindings. Cross-tenant profiles require manual review. Custom authorization policies are unsupported. Skill instructions do not constitute human-approval enforcement. [Agent Skill design and trust boundaries](../agent-skills-design.md) describe the independent approval architecture.

## Troubleshooting and manual configuration

If the client cannot find the Skill, verify the repository root, canonical file, Claude symlink and actual client discovery before asking it to proceed. If the tool is unavailable, install requirements outside the agent session and retry [offline inspection](#inspect-supported-candidates-offline). An unknown or contradictory rule is not a reason to guess. For cross-tenant access, see the [cross-tenant GET scenario](../read-authorization-templates.md#cross-tenant-get-scenario). For advanced custom policies, use the [manual Security Profile guide](security-profile.md) and [generation guide](generating-tests.md); review each rule and fixture independently. Check [Results](interpreting-results.md) and [Troubleshooting](troubleshooting.md) for why a generated or skipped case may not have executed.

<a id="phase-11-evaluation"></a>

## Agent Skill evaluation

For an optional hands-on comparison of the clients, see [manual evaluation](manual-evaluation.md). Manual checks do not establish formal acceptance. Formal evaluation criteria and evidence are separate developer documentation in the [documentation index](../README.md).
