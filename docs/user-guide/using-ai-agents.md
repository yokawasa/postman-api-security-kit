# Plan an authorization test with Claude Code or Codex

[User Guide](README.md) · [Japanese](../ja/user-guide/using-ai-agents.md)

Use the included orders example to decide who should be able to read an order. You can stop after the conversation or create a proposed Security Profile, a file describing the access rule and the facts that still need review. No Postman installation is required.

## 1. Start a session in the project

Complete [setup](installation.md) and sign in to one client. Start at the repository root. For Codex replace `claude` with `codex`.

```bash
source .venv/bin/activate
claude
```

Look for `api-security-testing` in the Skill list. After the first request, check the history for successful Skill use and a read of the spec. If either is missing, [check the layout and invocation](agent-skill.md#skill-check).

Use the client's permission controls to limit the first exchange to Skill use and reading the sample. The model provider receives conversation context. Keep secrets, customer data and private specs out of the chat.

## 2. Ask about one operation

The following is an illustrative conversation. Send the first message and wait for a question.

**You**

> Use the api-security-testing Skill. Read examples/openapi/orders.yaml and help me plan a test for reading a single order. Ask about missing access rules. Do not write files, run commands or contact the API.

**Possible reply**

> I see GET /orders/{orderId}. Can another user in the same tenant read this order? Which roles and denial responses should we expect?

**You**, using only the fictional policy for this sample

> Only the owner can read it. Both users have role user and tenant tenant_a. A different user should receive 403 or 404. We have no verified test data or permission to run tests.

Check that the summary preserves both denial codes and the missing prerequisites. With read-only tools, stop here. The agent should say which checks it could not run.

| If your actual answer is… | What to do |
| --- | --- |
| I don't know | Ask for one question to take to the API owner. Leave the rule open. |
| People in the same tenant may share orders | Skip the owner-only draft. Review the [tenant example](../../examples/security-profile-tenant.example.yaml) manually. |
| Only owners may read their orders | Continue below with the sample if local drafting is permitted. |

**Separate drafting from execution.** With the policy, labels and denial codes established, local command and write permissions suffice to create and validate an unapproved draft. Verified fixtures and target authorization are execution requirements. End a read-only conversation at the summary. Execution approval cannot enable missing tools.

**If you know only part of the policy**, try “Only the owner may read it. Denials use 404 only. I still need to check role and tenant labels.” Only the labels remain open. If the access rule itself is unclear, settle who can read before collecting labels.

## 3. Optionally save a local draft

In a second terminal at the repository root, activate the environment with `source .venv/bin/activate`. Keep this terminal open. Create a private work directory.

```bash
work=$(mktemp -d)
echo "$work"
```

Replace `<folder>` below with the printed path. Allow only the necessary local commands and writes to that directory. If the client cannot use it, keep the restrictions and use the [manual draft steps](agent-skill.md#inspect-supported-candidates-offline) yourself.

> For the sample only, run local inspect, write the answers to <folder>/answers.json, propose <folder>/draft.yaml, validate it and check its status. Show what actually ran. Do not change approvals, send HTTP requests or run Postman.

If the file exists, check it yourself in the second terminal.

```bash
spec=examples/openapi/orders.yaml
python scripts/security_profile.py validate --spec "$spec" --profile "$work/draft.yaml"
python scripts/profile_review.py status --spec "$spec" --profile "$work/draft.yaml"
```

For this example expect `"valid": true` and counts of `ready: 0`, `blocked: 1`. Check the roles, tenant and denial codes in the YAML too. A valid file can still describe the wrong policy. Missing fixtures and authorization must remain unresolved.

The draft does not feed the [localhost demo](getting-started.md), which uses its own fixed data. For a private specification, start with [the offline workflow](your-openapi.md). To compare clients, use the [manual evaluation sheet](manual-evaluation.md).
