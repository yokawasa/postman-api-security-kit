# postman-api-security-kit

Turn API authorization rules into repeatable Postman tests. Describe who may read a record, review the expected decisions and check whether your API enforces them.

This independent open-source toolkit combines OpenAPI, a framework-neutral security test catalog and a reviewed Security Profile to generate and run targeted tests. Seven of 55 catalog entries have executable GET templates. They cover cross-user path and query reads, cross-tenant object access with optional sharing, tenant list filtering, field visibility in detail and list responses, and role-restricted reports. Assertion totals alone cannot establish which rules passed.

You can also review an existing Postman Collection offline, link candidate checks to rules and record fixture preparation time. Compare two OpenAPI and profile revisions to spot changed decisions, operations without rules and lost checks. These offline reports describe plans and gaps. Only execution can establish observed behavior.

## Getting Started

**[User Guide](docs/user-guide/README.md)** — install the toolkit, try the local sample API, save a draft and review reports with Claude Code or Codex, work with your own OpenAPI specification, or try a five-minute change review in your browser.

The API Security Testing Agent Skill guides offline analysis and the creation of **unapproved** Security Profile drafts. The Skill supports execution of the synthetic localhost demo only, after separate user approval. A generated test or successful local exercise does not establish authorization to test a real API.

## Documentation

[Documentation index](docs/README.md) — technical references, architecture, development roadmap, and evaluation evidence.

## Development checks

```bash
python scripts/validate_knowledge.py
python scripts/validate_catalog.py
python scripts/validate_test_mappings.py
python -m unittest discover -s tests -v
```

## License and support

Apache License 2.0. See [LICENSE](LICENSE). This is an independent community project, not an official or officially supported Postman product. Only test APIs you are explicitly authorized to assess.
