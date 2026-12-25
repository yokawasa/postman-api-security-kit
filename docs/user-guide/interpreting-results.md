# Interpreting Results

[User Guide](README.md) · [Japanese](../ja/user-guide/interpreting-results.md)

Do not mix up **generated**, **executed**, and **passed**.

`coverage-manifest.json` records the number of catalog tests, how many **scenarios** have generated Postman requests, and per-test reasons for `blocked`, `unbound`, `unsupported`, `not_applicable` or `generated`. It is **not** a security scan report and contains no runtime pass/fail results.

In the local BOLA example, you should see one generated scenario consisting of two requests. The secure server returns `200` for the legitimate owner and `403` for the peer. The vulnerable server returns `200` with an owner-only canary for the peer and the **generated test should fail**.

A passed test supports only this narrowly defined claim: the owner baseline returned 2xx and included its known canary; the peer received the reviewed deny status; and the peer response lacked that canary. It does **not** prove that no other sensitive information leaked, that every endpoint is secure, or that OWASP requirements are fully satisfied.

A `no_structural_match` planning status does not imply that a test is not applicable. A `ready` Profile status does not imply that the Postman template is implemented. CI execution produces reports; framework-specific execution coverage remains unavailable.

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

The CLI prints defined catalog tests, generated scenarios and requests, and reported JUnit assertion results separately. Executed/passed catalog scenarios remain unknown; do not substitute assertion counts for these values. No report means unknown, not zero failures. See [Phase 11 evaluation](../phase11-evaluation.md) for a separate matrix about agent behavior, not API security coverage.
