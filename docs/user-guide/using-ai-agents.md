# Create an authorization draft with Claude Code or Codex

[User Guide](README.md) · [Japanese](../ja/user-guide/using-ai-agents.md)

Use the included orders API to **save a Security Profile and an authorization matrix** from your answers. You need one terminal. No Postman installation or running API is required.

## 1. Start a session

After [setup](installation.md), start at the repository root. For Codex replace `claude` with `codex`.

```bash
source .venv/bin/activate
claude
```

Allow Skill use, reading the sample, the local steps below and new files under `.postman-security/` in your client. Check the commands and destination when prompted. The model provider may receive conversation and tool output. Keep secrets, customer data and private specifications out of the session.

## 2. Send this request first

> Use the api-security-testing Skill to draft a check for GET /orders/{orderId} in examples/openapi/orders.yaml. I authorize local inspect and draft_review.py commands, creation of new files under .postman-security/ and validation. Ask only for missing policy facts. Once you have the answers, save the files and report the location and validation result. Do not overwrite files, change approvals, contact the API or run Postman.

When asked who can read an order, give these fictional answers. You can also include them in the first request.

> Only the owner may read it. Both users have role user and tenant tenant_a. A different user must receive 404 only. Fixtures are unverified and API execution is unauthorized.

## 3. Check the files

Open the returned `.postman-security/draft-…/` directory in your editor. Each run gets a fresh directory and keeps earlier drafts. Git ignores these files. Keep sensitive data out of them.

| File | What to check in this example |
| --- | --- |
| `answers.json` | Owner only, denial codes exactly `[404]` |
| `security-profile.yaml` | `AUTHZ-OBJ-001` is `proposed` with no approval |
| `authorization-matrix.md` | Owner allowed, other user denied and other operations without rules listed |
| `readiness-report.md` | `ready = 0`, `blocked = 1` and the reasons |

**A valid draft still needs review.** Binding review, fixtures, isolation and execution authorization are outstanding. No Collection is saved. Use separately reviewed settings for [generation](generating-tests.md). The [local demo](getting-started.md) uses its own data.

In another session, supply the same spec and the previous `answers.json` path and request a new draft from those answers. This cannot restore edits made directly to the profile.

## If you received only a plan

If your previous request prohibited commands or writes, change the scope in the same conversation.

> For this sample I now permit local inspect and draft_review.py commands, new files under .postman-security/ and validation. Reuse my answers, ask only for missing facts and save the draft. The restrictions on API traffic, Postman execution and approval changes remain in effect.

A prompt cannot enable unavailable client tools. Check [Skill discovery](agent-skill.md#skill-check) and permissions. If you prefer to keep the agent read-only but can create files locally, exit the session and run this single command in the same terminal.

```bash
python -B scripts/draft_review.py --spec examples/openapi/orders.yaml --path '/orders/{orderId}' --policy owner_only --owner user tenant_a --peer user tenant_a --deny 404
```

For a read-only conversation, explicitly request a plan without commands, writes or API calls. Expect no files. Leave unknown policies open and check [supported conditions](agent-skill.md) for tenant sharing. Use the [offline workflow](your-openapi.md) for private specs. [Manual client evaluation](manual-evaluation.md) has separate instructions.
