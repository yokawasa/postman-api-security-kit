# 5. Interpreting Results

[User Guide](README.md) · [Japanese](../ja/user-guide/interpreting-results.md)

Continuing the walkthrough? Jump to the [orders sample](#order-demo).

Do not mix up **generated**, **executed**, and **passed**.

`coverage-manifest.json` records the number of catalog tests, how many **scenarios** have generated Postman requests, and per-test reasons for `blocked`, `unbound`, `unsupported`, `not_applicable` or `generated`. It is **not** a security scan report and contains no runtime pass/fail results.

In the local BOLA example, you should see one generated scenario consisting of two requests. The secure server returns `200` for the legitimate owner and `403` for the peer. The vulnerable server returns `200` with an owner-only canary for the peer and the **generated test should fail**.

A passed test supports only this narrowly defined claim: the owner baseline returned 2xx and included its known canary; the peer received the reviewed deny status; and the peer response lacked that canary. It does **not** prove that no other sensitive information leaked, that every endpoint is secure, or that OWASP requirements are fully satisfied.

A `no_structural_match` planning status does not imply that a test is not applicable. A `ready` Profile status does not imply that the Postman template is implemented. CI execution produces reports; framework-specific execution coverage remains unavailable.

## Sample reports

Compare outputs for the same order endpoint without installing anything. Start with **Execution** in Markdown. For automated reporting, look at `execution` in JSON.

| Example | Generated requests | `execution.status` | Assertions | Files |
| --- | ---: | --- | --- | --- |
| Missing prerequisites | 0 | `unknown` | Not run | [HTML](../../examples/coverage/blocked.html) · [Markdown](../../examples/coverage/blocked.md) · [JSON](../../examples/coverage/blocked.json) |
| Demo denies access | 2 | `passed` | 3 passed, 0 failed | [HTML](../../examples/coverage/passed.html) · [Markdown](../../examples/coverage/passed.md) · [JSON](../../examples/coverage/passed.json) |
| Demo incorrectly allows access | 2 | `failed` | 1 passed, 2 failed | [HTML](../../examples/coverage/failed.html) · [Markdown](../../examples/coverage/failed.md) · [JSON](../../examples/coverage/failed.json) |

The commands below produce the first example. In that example, `bindings[0].status` is `blocked`. See `bindings[0].missing` for the prerequisites. The other two rows come from the [demo CI run](https://github.com/yokawasa/postman-api-security-kit/actions/runs/52240199096) against two configurations of the same local server. The two failures count assertions. Both runs leave each field in `scenario_results` set to `null` because individual scenario outcomes are unknown.

## Read the coverage report

After [setup](installation.md), run this example at the repository root. The bundled profile deliberately lacks execution approval. You can inspect the blockers without starting Postman or contacting the API.

```bash
work=$(mktemp -d)
python scripts/generate_postman.py --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml --output "$work/package"
python scripts/coverage_report.py --package "$work/package"
python scripts/coverage_report.py --package "$work/package" --format json > "$work/coverage.json"
python scripts/coverage_report.py --package "$work/package" --format html > "$work/coverage.html"
```

**For a browser view**, open `$work/coverage.html`. On GitHub, use **Download raw file** on an HTML sample and open it locally. Each report works offline without JavaScript. The chart shows assertion totals when available. Bindings start open. Select a heading to collapse or reopen its details. Leave the bindings you want to print open.

Markdown goes to stdout and JSON to `$work/coverage.json`. Expect one blocked binding and zero generated requests. A structural candidate is a distinct definition with at least one matching operation. Template support counts definitions too. A single definition can have multiple operation bindings. Do not add these rows together.

- To check an original draft, add `--answers ANSWERS --spec SPEC --profile DRAFT` together. The report displays the supplied policy only if the answers reproduce the unapproved draft and generated artifacts. Omit these options for edited or approved profiles.
- For a package already run through the wrapper, add `--execution PATH/TO/security-execution.json`. A digest of the manifest and Collection detects mismatches. It cannot distinguish runs or targets using identical artifacts or authenticate a report. Older artifacts without the required fields are rejected. Never rerun without permission to fill a gap.
- Exit zero means the report was built. Check `execution.status` in JSON for the run verdict. The report never reads the environment file. Keep reports private because they include operation paths and other metadata.
- `bindings[0]` identifies the first profile binding. Folder and request positions are also zero-based.

## Rule evidence

Find the same `rule_id` in the authorization matrix and the coverage report. It identifies an operation, resource alias and actor alias within a profile lineage. Renaming any of these changes the ID. Reordering rules or editing a decision preserves it. Keep these identifiers private. Catalog IDs identify test definitions separately.

`rule_evidence.confirmed` counts declared rules with a matching confirmed binding, including blocked checks. A declared owner allow rule can match its baseline. Rules without such a binding remain visible as unconfirmed. In the default `--tenant-id` demo, the same-tenant peer remains unknown.

`fully_observed` includes both passes and failures. Only rules with results for every planned check count toward this total. A known failure still appears as `failed` when another check is missing. A failed owner baseline leaves the denial unknown. Missing, duplicate, skipped or unrecognized JUnit results prevent attribution for the run. The samples above replay aggregate counts only, so their rule results remain unknown. Inspect `bindings[].requests[].outcomes` in JSON for matched assertion results.

## Execution summary

After running the generated Collection with `scripts/run_security_tests.py`, inspect `security-execution.json`. The summary distinguishes generated scenario counts from JUnit assertion counts; it deliberately leaves executed **scenario** coverage unknown because JUnit alone does not prove per-test-ID completion. See [Execution and Reporting](../execution-reporting.md).

| Status | Meaning / next action |
| --- | --- |
| `unbound` | No explicit profile binding; clarify the operation and intended policy. |
| `blocked` | Review or fixture prerequisites missing; resolve them, never force approval flags. |
| `unsupported` | Catalog definition has no applicable renderer; consider a separately reviewed manual test. |
| `not_applicable` | This reviewed binding does not apply; not a runtime result. |
| `generated` | Requests exist; no execution is implied. |
| Failed/error assertion | Investigate observed behavior and baseline/fixture validity; not every failure is a confirmed vulnerability. |
| Skipped or no report | No verified result; resolve the execution issue before retesting. |

The CLI prints defined catalog tests, generated scenarios and requests, and reported JUnit assertion results separately. Executed/passed catalog scenarios remain unknown; do not substitute assertion counts for these values. No report means unknown, not zero failures. See [Agent Skill evaluation](../evaluation/acceptance-protocol.md) for a separate matrix about agent behavior, not API security coverage.

<a id="order-demo"></a>

## Orders sample

In terminal B, check the two GET responses and the `Pass` labels. Postman checks for the marker automatically.

- [ ] The owner receives `200 OK` and the response contains the owner-only marker.
- [ ] The other user receives `404 Not Found` without the marker.
- [ ] The `assertions` row shows 3 executed and 0 failed.

All three checks together establish the expected access behavior for this order and these two users. If the owner does not receive 200, check the order number and tokens. If the other user receives 403, check the server mode.

Press **Ctrl+C** in terminal A and look for `Stopped local demo`. Stop the server even if you leave the exercise early. The results appear in terminal B only. This command does not save a report.
