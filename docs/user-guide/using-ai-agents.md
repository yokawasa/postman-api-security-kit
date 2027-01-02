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

#### B-2. Copy the draft in terminal B

Replace `draft-xxxxxxxx` with the folder name you opened in step 3. Keep using terminal B until it is time to stop the server.

```bash
source .venv/bin/activate
draft=".postman-security/draft-xxxxxxxx"
work=$(mktemp -d)
cp "$draft/security-profile.yaml" "$work/profile.yaml"
echo "$work/profile.yaml"
```

#### B-3. Edit the copy for the demo

Open the printed `profile.yaml` path in your editor. **Edit only the copy.** The original draft and step 3 report stay unchanged.

Check the [sample API definition](../../examples/demo/server.py) to verify that `owner` owns `order-1001` and that `demo-owner-token` and `demo-peer-token` represent different users. Make these changes only for the isolated demo you started after verifying permission and test data. Never reuse these values for a real API.

1. Set the destination by replacing the entire `target` section.

```yaml
target:
  base_url: http://127.0.0.1:8765
  authorization_confirmed: true
  isolated_environment: true
  notes: Local demo only.
```

2. Change `fixture_status: missing` to `fixture_status: verified` in three places, under `owner` and `non_owner` in `actors` and under `owner_resource` in `resources`.
3. Set the access rule you reviewed in step 3 and the expected outcome (`oracle`). In `bindings`, replace the lines from `review_state: proposed` through `reason` with the following block. Keep the two leading spaces and the 404-only denial.

```yaml
  review_state: confirmed
  oracle: Only the owner can read the order.
  isolation_verified: true
  allowed_statuses:
  - 404
  reason: Reviewed for this local demo only.
```

Save and check that only the changes above appear. An exit code of 1 from `diff` means the files differ.

```bash
diff -u "$draft/security-profile.yaml" "$work/profile.yaml"
```

#### B-4. Generate the Postman Collection

Generate tests from the API specification and the edited profile. This step sends no requests.

```bash
python scripts/generate_postman.py --spec examples/openapi/orders.yaml \
  --profile "$work/profile.yaml" --output "$work/package"
```

Look for `Generated scenarios: 1 (2 requests)`. If the count is zero, stop and check `$work/package/coverage-manifest.json` for the reason. Restart at B-2 to use a fresh output directory.

#### B-5. Run the Collection with Postman CLI

Check that the server you started in terminal A is still running.

```bash
curl --noproxy '*' -fsS http://127.0.0.1:8765/health
```

Proceed only if `service` is `postman-api-security-kit-demo` and `mode` is `secure-404`. If the request fails or the values differ, stop and check B-1 before running any tests.

Open `$work/package/security.collection.json` and check the two GET requests for the same order, one for each user. The generated environment file has empty values. Use `--env-var` to supply the local address, two synthetic tokens, order number and owner-only marker for this run.

```bash
postman collection run "$work/package/security.collection.json" \
  -e "$work/package/security.environment.json" \
  --env-var "base_url=http://127.0.0.1:8765" \
  --env-var "actor_owner_token=demo-owner-token" \
  --env-var "actor_non_owner_token=demo-peer-token" \
  --env-var "fixture_owner_resource_id=order-1001" \
  --env-var "canary_owner_resource=DEMO-OWNER-CANARY-DO-NOT-SHARE" \
  --no-report-events --ignore-redirects
```

Expect `200 OK` for the owner and `404 Not Found` for the other user. The `assertions` row should show 3 executed and 0 failed. These checks confirm that only the owner retrieved the order and that the other response contained no owner-only marker.

#### B-6. Stop the server in terminal A

Press **Ctrl+C** in terminal A and look for `Stopped local demo`. Stop the server even if you leave the exercise early. The results appear in terminal B only. This command does not save a report.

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
