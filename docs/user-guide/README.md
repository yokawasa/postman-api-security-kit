# User Guide

Other languages: [日本語](../ja/user-guide/README.md)

[Try the Agent Skill with Claude Code and Codex](manual-evaluation.md) · Three sample conversations and a results table.

To use the early Claude Code/Codex integration, see the [Agent Skill guide](../agent-skill-usage.md). See the [Phase 11 evaluation protocol and matrix](../phase11-evaluation.md); live cross-client model evaluation is pending.

The User Guide takes API developers from a local demo to their own authorized API tests. Start with [Getting Started](getting-started.md), then use [Security Profile](security-profile.md), [Test Generation](generating-tests.md), [Running Tests](running-tests.md), [Results](interpreting-results.md), and [Troubleshooting](troubleshooting.md).

The [local sample API](../../examples/demo/server.py) deliberately supports both correct and broken object authorization. It uses synthetic identities, never external services. It is **not** a production service.

Current capability: the generator supports **AUTHZ-OBJ-001**, **AUTHZ-OBJ-004** and **AUTHZ-TENANT-001** as three standalone non-mutating GET authorization tests. Each uses an owner-baseline request followed by a denied non-owner or foreign-tenant request. The remaining 51 catalog entries are declarative definitions, not Postman implementations. Test generation does not execute requests. Postman CLI execution and CI reporting are documented in [Running Tests](running-tests.md) and [Execution and Reporting](../execution-reporting.md).

For local development without a Postman CLI install, Python unit tests validate the sample API's secure/vulnerable behavior. To execute the generated Postman JavaScript, install the Postman CLI separately.
