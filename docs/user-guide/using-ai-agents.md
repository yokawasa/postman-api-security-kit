# Prepare a test for who can view an order with Claude Code or Codex

[User Guide](README.md) · [Japanese](../ja/user-guide/using-ai-agents.md)

Should customers see their own orders but get “Not Found” for someone else’s order? Use the sample orders API to decide **who should be able to view an order and what response each person should get**.

You will save a draft test configuration (the Security Profile) and supporting files that record your answers and the checks on that configuration. You need one terminal. No Postman installation or API connection is required.

## 1. Start a session

After [setup](installation.md), start at the repository root. For Codex replace `claude` with `codex`.

```bash
source .venv/bin/activate
claude
```

The agent will use the project’s instructions (a Skill). The model provider may receive conversation and tool output. Keep secrets, customer data and private specifications out of the session.

## 2. Decide who can view an order

Send this request first.

> Use the api-security-testing Skill to read examples/openapi/orders.yaml. Ask me who should be able to look up one order by its order number. Use my answers to create a test configuration file and a table I can review. Check the command syntax in the Skill’s references/profile-review.md before running anything. On my computer, you may only inspect the specification (skill_workflow.py inspect) and create and validate the configuration (draft_review.py). Save files only in a new folder under .postman-security/. Tell me where you saved them and what you checked. Do not change existing files or approvals, contact the API or run Postman.

When asked who may view an order, use these fictional answers. The two people are the person who placed the order and another user at the same company.

> Only the person who placed the order may view it. Another user looking up the same order must always get 404 (Not Found). Both have the role user and work for the same company (tenant tenant_a). Test data is unverified and API execution is unauthorized.

**If your client asks for permission**, check that the proposed commands and destination match these steps. The agent runs them for you.

- `skill_workflow.py inspect` reads the specification to find supported operations. `GET /orders/{orderId}` means “look up one order by its order number”.
- `draft_review.py` builds the configuration from your answers, checks its format and consistency with the specification and saves four new files under `.postman-security/`.

## 3. Check the files

Open the returned `.postman-security/draft-…/` folder and start with **`authorization-matrix.md`**. Look for `allow` for the person who placed the order (`owner`) and `deny` with only 404 for the other user (`non_owner`).

| File | What to check in this example |
| --- | --- |
| `answers.json` | Owner only, denial codes exactly `[404]` |
| `security-profile.yaml` | Draft test configuration. `proposed` means it awaits human review |
| `authorization-matrix.md` | Expected results for each person and operations without rules |
| `readiness-report.md` | `ready = 0`, `blocked = 1` and the reasons |

**Expect `blocked = 1` in this example.** The configuration can be valid while review, fixtures, isolation and execution authorization are outstanding. No API behavior has been tested. [Generate the Postman tests](generating-tests.md) from a separately reviewed configuration. The [local demo](getting-started.md) uses its own data.

Each run gets a fresh folder and keeps earlier drafts. Git ignores these files. Keep sensitive data out of them. In another session, supply the same spec and the previous `answers.json` path and request a new configuration from those answers. This cannot restore edits made directly to the profile.

## If you received only a plan

If your previous request prohibited commands or writes, change the scope in the same conversation.

> For this sample only, I lift my earlier ban on commands and new files within the limits below. Use my earlier answers to create a test configuration file and a table of order access rules. Check the command syntax in the Skill’s references/profile-review.md before running anything. On my computer, you may only inspect the specification (skill_workflow.py inspect) and create and validate the configuration (draft_review.py). Save files only in a new folder under .postman-security/. Show the location and results. Do not change existing files or approvals, contact the API or run Postman.

A prompt cannot enable unavailable client tools. Check [Skill discovery](agent-skill.md#skill-check) and permissions. If you prefer to keep the agent read-only but can create files locally, exit the session and run this single command in the same terminal.

```bash
python -B scripts/draft_review.py --spec examples/openapi/orders.yaml --path '/orders/{orderId}' --policy owner_only --owner user tenant_a --peer user tenant_a --deny 404
```

For a read-only conversation, explicitly request a plan without commands, writes or API calls. Expect no files. Leave unknown policies open and check [supported conditions](agent-skill.md) for tenant sharing. Use the [offline workflow](your-openapi.md) for private specs. [Manual client evaluation](manual-evaluation.md) has separate instructions.
