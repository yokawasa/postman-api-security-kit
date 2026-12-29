# postman-api-security-kit

Turn API authorization rules into repeatable Postman tests. Describe who may read a record, review the expected decisions and check whether your API enforces them.

This independent open-source toolkit combines an OpenAPI specification, a framework-neutral security test catalog, and an explicit Security Profile to generate and run targeted tests. Currently, three non-mutating GET authorization scenarios have executable Postman templates (cross-user path BOLA, cross-user query BOLA and cross-tenant object read). The other 51 catalog cases are definitions only. The cross-tenant template checks owner access and foreign-user denial. Same-tenant sharing remains untested. Assertion totals alone cannot establish which rules passed.

## Getting Started

**[User Guide](docs/user-guide/README.md)** — install the toolkit, try the local sample API, plan tests with Claude Code or Codex, or work with your own OpenAPI specification.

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
