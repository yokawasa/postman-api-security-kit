# User Guide

[日本語](../ja/user-guide/README.md) · [Setup](installation.md) · [Troubleshooting](troubleshooting.md)

| I want to… | Start here | Expected outcome |
| --- | --- | --- |
| Try the sample | [Quick start](getting-started.md) | See when a local order read should succeed or fail. |
| Work with Claude Code or Codex | [Plan a test with an AI agent](using-ai-agents.md) | Answer policy questions and review unresolved assumptions. |
| Use my own specification | [Inspect OpenAPI offline](your-openapi.md) | Identify candidates and understand why generation may be blocked. |

## Further reading

- [Security Profile](security-profile.md) → [Test generation](generating-tests.md) → [Running tests](running-tests.md) → [Results](interpreting-results.md)
- [Agent Skill reference](../agent-skill-usage.md) · [Compare two clients](manual-evaluation.md) · [Phase 11 evaluation](../phase11-evaluation.md)

## Coverage

The [local sample API](../../examples/demo/server.py) deliberately supports both correct and broken object authorization. It uses synthetic identities, never external services. It is **not** a production service.

Current capability: the generator supports **AUTHZ-OBJ-001**, **AUTHZ-OBJ-004** and **AUTHZ-TENANT-001** as three standalone non-mutating GET authorization tests. Each uses an owner-baseline request followed by a denied non-owner or foreign-tenant request. The remaining 51 catalog entries are declarative definitions, not Postman implementations. Test generation does not execute requests. Postman CLI execution and CI reporting are documented in [Running Tests](running-tests.md) and [Execution and Reporting](../execution-reporting.md).

For local development without a Postman CLI install, Python unit tests validate the sample API's secure/vulnerable behavior. To execute the generated Postman JavaScript, install the Postman CLI separately.
