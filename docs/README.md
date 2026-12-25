# Documentation

Start with the [User Guide](user-guide/README.md) if you want to test an API. For technical details, use the topic-specific references below. The [development roadmap](roadmap.md) is retained for planning and historical context; the guides are organized by task rather than implementation milestone.

Other languages: [日本語](ja/README.md)

## Start using the project

- [Plan a test with Claude Code or Codex](user-guide/using-ai-agents.md)
- [Inspect your own OpenAPI file offline](user-guide/your-openapi.md)
- [Getting Started: detect BOLA locally](user-guide/getting-started.md)
- [Install requirements](user-guide/installation.md)
- [Configure a Security Profile](user-guide/security-profile.md)
- [Generate Postman tests](user-guide/generating-tests.md)
- [Run tests locally and in CI](user-guide/running-tests.md)
- [Understand results and coverage](user-guide/interpreting-results.md)
- [Troubleshooting](user-guide/troubleshooting.md)

## How it works

- [Architecture](architecture.md), [Agent Skill flow](architecture.mmd), and [framework-neutral architecture](framework-architecture.mmd)
- [Agent Skill usage, installation and evaluation](agent-skill-usage.md)
- [Phase 11 cross-agent evaluation protocol and matrix](phase11-evaluation.md)
- [Phase 11 quick quality review](phase11-quick-review.md)
- [Phase 11 Docker evaluation pilot](phase11-docker-evaluation.md)
- [Phase 11 dedicated Linux VM evaluation pilot](phase11-vm-evaluation.md)
- [Phase 11 Claude Code Bash boundary record](phase11-claude-bash-boundary.md)
- [Agent Skills architecture and trust boundaries](agent-skills-design.md)
- [Security Taxonomy and Framework Registry](security-taxonomy.md)
- [Security Test Catalog](security-test-catalog.md)
- [Catalog Authoring Guide](catalog-authoring-guide.md)
- [OpenAPI Applicability and Inference](openapi-applicability.md)
- [Security Profile format and validation](security-profile.md)
- [Postman Collection Generator](postman-generator.md)
- [Phase 10 query-identifier BOLA demo](phase10-query-bola.md)
- [Postman CLI Execution, signed approvals and reporting](execution-reporting.md)

## Machine-readable reference

- [Catalog entry JSON Schema](../schema/catalog.schema.json)
- [Security Profile JSON Schema](../schema/security-profile.schema.json)
- [Published test catalog index](../catalog/catalog.yaml)
- [Applicability inference rules](../generation/applicability.yaml)
- [Provisional framework-to-test mappings](../mappings/tests/)

## Development history

- [Roadmap and implementation milestones](roadmap.md)

**Current implementation limit:** only `AUTHZ-OBJ-001`, `AUTHZ-OBJ-004`, and `AUTHZ-TENANT-001` have standalone GET Postman execution templates. The other 51 catalog scenarios are definitions and do not represent executed test coverage.
