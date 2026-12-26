# Documentation

## User Guide

**[User Guide](user-guide/README.md)** — the entry point for installation, tutorials, API testing workflows, and troubleshooting.

Other languages: [Japanese documentation](ja/README.md).

## Technical references

- [Architecture](architecture.md), [Agent Skill flow](architecture.mmd), and [framework-neutral architecture](framework-architecture.mmd)
- [Agent Skills architecture and trust boundaries](agent-skills-design.md)
- [Security Taxonomy and Framework Registry](security-taxonomy.md)
- [Security Test Catalog](security-test-catalog.md)
- [Catalog Authoring Guide](catalog-authoring-guide.md)
- [OpenAPI Applicability and Inference](openapi-applicability.md)
- [Security Profile format and validation](security-profile.md)
- [Postman Collection Generator](postman-generator.md)
- [Query-identifier BOLA and cross-tenant authorization templates](phase10-query-bola.md)
- [Postman CLI Execution, signed approvals and reporting](execution-reporting.md)

## Machine-readable reference

- [Catalog entry JSON Schema](../schema/catalog.schema.json)
- [Security Profile JSON Schema](../schema/security-profile.schema.json)
- [Published test catalog index](../catalog/catalog.yaml)
- [Applicability inference rules](../generation/applicability.yaml)
- [Provisional framework-to-test mappings](../mappings/tests/)

## Development and evaluation

- [Roadmap and implementation milestones](roadmap.md)
- [Cross-agent evaluation protocol and matrix](phase11-evaluation.md)
- [Quick quality review procedure](phase11-quick-review.md) and [pilot observations](phase11-quick-evaluation.md)
- [Staged evaluation plan](phase11-staged-evaluation.md) and [response model evidence](phase11-model-evidence.md)
- [Docker evaluation pilot](phase11-docker-evaluation.md)
- [Dedicated Linux VM evaluation pilot](phase11-vm-evaluation.md)
- [Claude Code Bash boundary record](phase11-claude-bash-boundary.md) and [read-only evaluation runner](phase11-readonly-runner.md)
- [Interrupted Track C pilot and findings](phase11-track-c-pilot.md)
- [Historical Phase 8 evaluation reference](agent-skill-usage.md)

**Current implementation limit:** only `AUTHZ-OBJ-001`, `AUTHZ-OBJ-004`, and `AUTHZ-TENANT-001` have standalone GET Postman execution templates. The other 51 catalog scenarios are definitions and do not represent executed test coverage.
