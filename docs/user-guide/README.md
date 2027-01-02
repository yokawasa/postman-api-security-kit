# User Guide

[Documentation](../README.md) · [Japanese](../ja/user-guide/README.md)

Learn how to plan authorization tests, create and review a Security Profile, generate Postman tests, and run tests against an explicitly authorized target.

## 1. Installation

Start with [Installation and requirements](installation.md). The offline workflow needs neither a Postman account nor target API credentials.

## 2. Choose a tutorial

| Goal | Tutorial | What you will learn |
| --- | --- | --- |
| Try one command | [Compare six offline examples](getting-started.md#compare-six-offline-examples) | See how missing controls change results with Python alone. |
| Try a working example | [Getting Started: Detect a BOLA Vulnerability](getting-started.md) | Generate and run tests against the synthetic localhost API. |
| Plan tests with an AI agent | [Using Claude Code or Codex](using-ai-agents.md) | Save answers, an unapproved Security Profile, a matrix and a readiness report in one session. |
| Use your own API specification | [Your Own OpenAPI Specification](your-openapi.md) | Inspect candidates offline, create a draft profile and identify missing information. |
| Run the orders draft | [Shared orders walkthrough](your-openapi.md#order-demo) | Generate two requests from the OpenAPI or agent draft and check the local results. |

## 3. API testing workflow

1. [Security Profile](security-profile.md) — define and review authorization rules and fixtures.
2. [Authorization Matrix](authorization-matrix.md) — compare decisions and find gaps before execution.
   - [Reuse Postman checks](postman-reuse.md) — review existing tests and time fixture preparation.
   - [Review authorization changes](authorization-regression.md) — identify lost checks and open questions in a pull request.
3. [Generating Tests](generating-tests.md) — create the Postman Collection, environment and coverage manifest.
4. [Running Tests](running-tests.md) — execute only with explicit authorization and verified prerequisites.
5. [Interpreting Results](interpreting-results.md) — compare [sample reports](interpreting-results.md#sample-reports) for a blocked binding, a passing run and a failing run.

## 4. Further guidance

- [Try a change review with your team](external-pilot.md) — read a sample in the browser and measure review effort privately.
- [Agent Skill reference](agent-skill.md) — discovery, supported policies, permissions and manual draft workflow.
- [Compare Claude Code and Codex](manual-evaluation.md) — optional, manual evaluation using the sample specification.
- [Additional authorization demos](../read-authorization-templates.md) — query-identifier BOLA and cross-tenant reads.
- [Troubleshooting](troubleshooting.md)

## Coverage

The [local sample API](../../examples/demo/server.py) deliberately supports both correct and broken object authorization. It uses synthetic identities, never external services. It is **not** a production service.

Seven GET templates cover object reads (`AUTHZ-OBJ-001`, `AUTHZ-OBJ-004`, `AUTHZ-TENANT-001`), tenant list scope (`AUTHZ-TENANT-003`), field visibility (`AUTHZ-PROP-005`, `AUTHZ-PROP-006`) and role access (`AUTHZ-FUNC-008`). The other 48 catalog entries remain declarative. Generation sends no requests. See [Running Tests](running-tests.md) and [Execution and Reporting](../execution-reporting.md).

For local development without a Postman CLI install, Python unit tests validate the sample API's secure/vulnerable behavior. To execute the generated Postman JavaScript, install the Postman CLI separately.
