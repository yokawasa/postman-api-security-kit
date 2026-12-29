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
| Plan tests with an AI agent | [Using Claude Code or Codex](using-ai-agents.md) | Clarify access rules and optionally create an unapproved Security Profile draft. |
| Use your own API specification | [Your Own OpenAPI Specification](your-openapi.md) | Inspect candidates offline, initialize a profile, and preview test generation. |

## 3. API testing workflow

1. [Security Profile](security-profile.md) — define and review authorization rules and fixtures.
2. [Authorization Matrix](authorization-matrix.md) — compare decisions and find gaps before execution.
3. [Generating Tests](generating-tests.md) — create the Postman Collection, environment and coverage manifest.
4. [Running Tests](running-tests.md) — execute only with explicit authorization and verified prerequisites.
5. [Interpreting Results](interpreting-results.md) — compare [sample reports](interpreting-results.md#sample-reports) for a blocked binding, a passing run and a failing run.

## 4. Further guidance

- [Agent Skill reference](agent-skill.md) — discovery, supported policies, permissions and manual draft workflow.
- [Compare Claude Code and Codex](manual-evaluation.md) — optional, manual evaluation using the sample specification.
- [Additional authorization demos](../read-authorization-templates.md) — query-identifier BOLA and cross-tenant reads.
- [Troubleshooting](troubleshooting.md)

## Coverage

The [local sample API](../../examples/demo/server.py) deliberately supports both correct and broken object authorization. It uses synthetic identities, never external services. It is **not** a production service.

Current capability: the generator supports **AUTHZ-OBJ-001**, **AUTHZ-OBJ-004** and **AUTHZ-TENANT-001** as three standalone non-mutating GET authorization tests. Each uses an owner-baseline request followed by a denied non-owner or foreign-tenant request. The remaining 51 catalog entries are declarative definitions, not Postman implementations. Test generation does not execute requests. Postman CLI execution and CI reporting are documented in [Running Tests](running-tests.md) and [Execution and Reporting](../execution-reporting.md).

For local development without a Postman CLI install, Python unit tests validate the sample API's secure/vulnerable behavior. To execute the generated Postman JavaScript, install the Postman CLI separately.
