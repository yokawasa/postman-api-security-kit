# Prepare a test for who can view an order with Claude Code or Codex

[User Guide](README.md) · [Japanese](../ja/user-guide/using-ai-agents.md)

Should customers see their own orders but get “Not Found” for someone else’s order? Use the sample orders API to decide **who should be able to view an order and what response each person should get**.

You will save a draft test configuration (the Security Profile) and supporting files that record your answers and the checks on that configuration. Steps 1–3 need one terminal and require no Postman installation or API connection.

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

## 3. Check the test configuration

Open the `.postman-security/draft-…/` folder the agent reported and make sure all four files are present.

```text
.postman-security/draft-xxxxxxxx/
├── answers.json
├── security-profile.yaml
├── authorization-matrix.md
└── readiness-report.md
```

Earlier drafts remain available. Git ignores these files. Keep sensitive data out of them.

**Open only the last two files.** Use the matrix to check that the rules match your answers and the report to check that the configuration passed validation. You can leave all files unchanged.

### 3-1. Check the order access rules against your answers

Open **`authorization-matrix.md`** and check the table.

- [ ] The table has exactly two data rows, both with `GET /orders/{orderId}` in the `Operation` column.
- [ ] The `Actor (role, tenant)` column lists `owner (user, tenant_a)` and `non_owner (user, tenant_a)` once each.
- [ ] In the owner row, `Current decision and checks` contains `allow` and `owner baseline 2xx`. The person who placed the order should be able to retrieve it.
- [ ] In the other user's row, the same column contains `deny` and `denial 404`, with 404 as the only denial code. This user should receive “Not Found”.

The `Operations without rules` section below the table lists operations without an access rule. This example covers only single-order lookup, so other operations such as listing orders (`GET /orders`) can remain there.

### 3-2. Check the validation result

Open **`readiness-report.md`** and check the opening text and the `Binding status` section.

- [ ] The opening text includes `Valid proposal`. The draft passed configuration validation.
- [ ] `ready = 0`. No test configuration is ready to run.
- [ ] `blocked = 1`. One test configuration still has outstanding prerequisites.
- [ ] `not_applicable = 0`. No test configuration was marked inapplicable.

**Expect `blocked = 1` in this example.** The two rows for the owner and the other user correspond to one test configuration. Running it still requires rule review, test accounts and order data, an isolated environment and permission to run.

### 3-3. Decide whether you are done

**You have completed the tutorial if all four files are present and every item in 3-1 and 3-2 matches.** You have saved the order access rules as a test configuration. No Postman Collection has been created and the API's actual behavior remains untested.

If a file is missing or a result differs, tell the agent in the same conversation which file is missing or what you expected. For example, if the denial codes also include 403, send this request.

> The matrix also lists 403. The other user should receive only 404. Within the same permissions as before, correct the answers, recreate the configuration and validate it. Save the files in a new folder under .postman-security/ and tell me the location and results. Do not change existing files or approvals, contact the API or run Postman.

Repeat step 3 in the new folder.

### Reference for the other two files

| File | Purpose |
| --- | --- |
| `answers.json` | Saved answers. In a later session, supply the same spec and the path to this file to recreate the configuration from those answers. This cannot restore direct edits to the configuration. |
| `security-profile.yaml` | The test configuration (Security Profile) used for test generation. `proposed` means it awaits human review. |

## 4. Choose your next step

**Pick one option. You can skip straight to B** to try the order rules you checked in step 3.

### A. Explore a prepared example

The [local demo](getting-started.md) compares correct access controls with faulty ones. It uses its own configuration, so you can leave your draft aside. Python-only examples are available if you do not have Postman CLI.

### B. Test order access with your draft (recommended)

Use the draft you checked in step 3 to request the same order as the owner and as another user. You can skip A. [Set up Postman CLI](installation.md) and proceed only if you have permission to contact the local sample API and run Postman CLI.

Exit the agent session. Run the following commands yourself in two terminals, both at the repository root.

#### B-1. Start the sample API in terminal A

```bash
source .venv/bin/activate
python examples/demo/server.py --mode secure-404 --port 8765
```

Wait for `Local demo: http://127.0.0.1:8765 (mode=secure-404)` and leave the server running. The `secure-404` mode returns 404 to the other user. If startup fails, check that port 8765 is free before continuing.

#### B-2. Generate the Postman Collection in terminal B

Replace `draft-xxxxxxxx` with the folder name you opened in step 3. The `draft` variable points to your input folder and `work` holds a new temporary output directory.

```bash
source .venv/bin/activate
draft=".postman-security/draft-xxxxxxxx"
work=$(mktemp -d)
echo "$work"
python examples/demo/prepare.py --port 8765 --order-draft "$draft" --output "$work/package"
```

`prepare.py` checks the sample API mode and generates tests from `$draft/security-profile.yaml`. It accepts only the unchanged draft from the step 2 example. Demo approvals apply to an in-memory copy. The original configuration and its step 3 status of `blocked = 1` stay unchanged.

Look for `Prepared 1 scenario(s), 2 requests`. The following files should now be in `$work/package`.

- `security.collection.json` contains the requests and checks for both users.
- `security.environment.json` contains the local address and synthetic account and order values.
- `coverage-manifest.json` records which tests were generated.

#### B-3. Run the tests in the same terminal B

This command calls Postman CLI to send the two requests. Use `--demo-local` only for the local demo.

```bash
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
```

Look for all three lines to confirm success.

```text
Execution: passed
Generated scenarios: 1 (2 requests)
JUnit assertions: 3 reported, 3 passed, 0 failed, 0 errors, 0 skipped
```

The checks verify that the owner can retrieve the order, the other user receives 404 and the response to that user contains no owner-only marker. The `unknown` line refers to catalog-level scenario counts. The execution summary is saved to `$work/results/security-execution.json`. See [Interpreting results](interpreting-results.md) for details.

#### B-4. Stop the server in terminal A

Press **Ctrl+C** in terminal A and look for `Stopped local demo`. Stop the server even if you leave the exercise early. To repeat the exercise with fresh output folders, start again at B-1.

### C. Test your project's API

[Analyze your OpenAPI file offline](your-openapi.md) and review the rules with the API owner. Verify test fixtures, isolation and permission separately before [generating a Postman Collection](generating-tests.md). Never reuse demo approvals or environment files.

## If you received only a plan

If your previous request prohibited commands or writes, change the scope in the same conversation.

> For this sample only, I lift my earlier ban on commands and new files within the limits below. Use my earlier answers to create a test configuration file and a table of order access rules. Check the command syntax in the Skill’s references/profile-review.md before running anything. On my computer, you may only inspect the specification (skill_workflow.py inspect) and create and validate the configuration (draft_review.py). Save files only in a new folder under .postman-security/. Show the location and results. Do not change existing files or approvals, contact the API or run Postman.

A prompt cannot enable unavailable client tools. Check [Skill discovery](agent-skill.md#skill-check) and permissions. If you prefer to keep the agent read-only but can create files locally, exit the session and run this single command in the same terminal.

```bash
python -B scripts/draft_review.py --spec examples/openapi/orders.yaml --path '/orders/{orderId}' --policy owner_only --owner user tenant_a --peer user tenant_a --deny 404
```

For a read-only conversation, explicitly request a plan without commands, writes or API calls. Expect no files. Leave unknown policies open and check [supported conditions](agent-skill.md) for tenant sharing. Use the [offline workflow](your-openapi.md) for private specs. [Manual client evaluation](manual-evaluation.md) has separate instructions.
