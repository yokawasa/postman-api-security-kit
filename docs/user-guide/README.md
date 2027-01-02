# User Guide

[Documentation](../README.md) · [Japanese](../ja/user-guide/README.md)

This tool turns authorization rules that OpenAPI alone cannot establish into runnable Postman security tests. Record those rules in a **Security Profile**.

For example, an API may let you fetch an order by number. The profile records whether only the buyer may read it, whether another user should receive 404 and which users and order to use for the test.

Start with [installation and requirements](installation.md).

[Start a focused review and resume later](project.md)

## 1. Choose how to create a Security Profile

**Choose either 1-A or 1-B.** Both guides use the bundled orders example.

| Comparison | 1-A · AI agent | 1-B · Offline OpenAPI analysis |
| --- | --- | --- |
| Guide | [Draft with an agent](using-ai-agents.md) | [Draft with the CLI](your-openapi.md) |
| Interaction | Talk to Claude Code or Codex | Run terminal commands |
| Candidate tests | The agent helps select from inspection results | The tool extracts candidates from the specification |
| Authorization rules | The agent asks questions and records your answers | You edit YAML |
| Output | Draft Security Profile, answers, authorization matrix and readiness report | Draft Security Profile |
| AI required | Yes | No |

Choose **1-A** to discuss an owner-only read rule or **1-B** to inspect multiple candidates without sending your specification to an external service.

## 2–5. Continue from either draft

A person reviews the draft in both workflows. In the orders example, check that a second user cannot read the buyer’s order.

| Step | Task | What to check |
| --- | --- | --- |
| 2 | [Review, edit and validate the Security Profile](reviewing-security-profile.md) | Who may read what? Have you verified test data and permission to run? |
| 3 | [Generate the Postman Collection](generating-tests.md) | Does it contain the expected requests? |
| 4 | [Run the tests with Postman CLI](running-tests.md) | Did both users receive responses in the authorized environment? |
| 5 | [Check the results](interpreting-results.md) | Do the responses and returned data match the rules? |

## Try a prepared example

| Goal | Tutorial | What you will learn |
| --- | --- | --- |
| Try one command | [Compare six offline examples](getting-started.md#compare-six-offline-examples) | See how missing controls change results with Python alone. |
| Try a working example | [Getting Started: Detect a BOLA Vulnerability](getting-started.md) | Generate and run tests against the synthetic localhost API. |

## Configuration and change review

- [Security Profile](security-profile.md) — define and review authorization rules and fixtures.
- [Authorization Matrix](authorization-matrix.md) — compare decisions and find gaps before execution.
- [Reuse Postman checks](postman-reuse.md) — review existing tests and time fixture preparation.
- [Review authorization changes](authorization-regression.md) — identify lost checks and open questions in a pull request.

## Further guidance

- [Try a change review with your team](external-pilot.md) — read a sample in the browser and measure review effort privately.
- [Agent Skill reference](agent-skill.md) — discovery, supported policies, permissions and manual draft workflow.
- [Compare Claude Code and Codex](manual-evaluation.md) — optional, manual evaluation using the sample specification.
- [Additional authorization demos](../read-authorization-templates.md) — query-identifier BOLA and cross-tenant reads.
- [Troubleshooting](troubleshooting.md)

## Coverage

The [local sample API](../../examples/demo/server.py) deliberately supports both correct and broken object authorization. It uses synthetic identities, never external services. It is **not** a production service.

Seven GET templates cover object reads (`AUTHZ-OBJ-001`, `AUTHZ-OBJ-004`, `AUTHZ-TENANT-001`), tenant list scope (`AUTHZ-TENANT-003`), field visibility (`AUTHZ-PROP-005`, `AUTHZ-PROP-006`) and role access (`AUTHZ-FUNC-008`). The other 48 catalog entries remain declarative. Generation sends no requests. See [Running Tests](running-tests.md) and [Execution and Reporting](../execution-reporting.md).

For local development without a Postman CLI install, Python unit tests validate the sample API's secure/vulnerable behavior. To execute the generated Postman JavaScript, install the Postman CLI separately.
