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
- [GET authorization templates for objects, lists, fields and roles](read-authorization-templates.md)
- [Postman CLI Execution, signed approvals and reporting](execution-reporting.md)

## Machine-readable reference

- [Catalog entry JSON Schema](../schema/catalog.schema.json)
- [Security Profile JSON Schema](../schema/security-profile.schema.json)
- [Published test catalog index](../catalog/catalog.yaml)
- [Applicability inference rules](../generation/applicability.yaml)
- [Provisional framework-to-test mappings](../mappings/tests/)

## Development and evaluation

- [Product roadmap](roadmap.md) and implementation history
- [Compare planning with and without the kit](evaluation/comparison.md)
- [Evaluation](evaluation/README.md) — agent studies, acceptance criteria and isolated environments
- [External team pilot](evaluation/external-pilot.md) — independent scoring, recurring effort and adoption decisions
- [Find a renamed document](evaluation/document-moves.md)

**Current implementation limit:** `AUTHZ-OBJ-001`, `AUTHZ-OBJ-004`, `AUTHZ-TENANT-001`, `AUTHZ-TENANT-003`, `AUTHZ-PROP-005`, `AUTHZ-PROP-006` and `AUTHZ-FUNC-008` have standalone GET Postman execution templates. The other 48 catalog scenarios are definitions and do not represent executed test coverage.
