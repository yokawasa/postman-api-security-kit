# postman-api-security-kit

An independent open-source API security testing toolkit using Postman, focused on authorization and business-logic vulnerabilities. **Not an official Postman product.**

The project combines an OpenAPI specification, a framework-neutral security test catalog, and an explicit Security Profile to generate and run targeted tests. Currently, three non-mutating GET authorization scenarios have executable Postman templates (cross-user path BOLA, cross-user query BOLA and cross-tenant object read). The other 51 catalog cases remain declarative definitions, **not** runnable tests.

## Choose a starting point

[Setup](docs/user-guide/installation.md) · [初期設定](docs/ja/user-guide/installation.md)

| Goal | English | 日本語 |
| --- | --- | --- |
| Try the local sample API | [Quick start](docs/user-guide/getting-started.md) | [クイックスタート](docs/ja/user-guide/getting-started.md) |
| Plan a test with Claude Code or Codex | [Using AI agents](docs/user-guide/using-ai-agents.md) | [AI と対話する](docs/ja/user-guide/using-ai-agents.md) |
| Check a private specification offline | [Your own OpenAPI](docs/user-guide/your-openapi.md) | [自分の OpenAPI を使う](docs/ja/user-guide/your-openapi.md) |

## Agent Skill (early implementation)

[API Security Testing Agent Skill](docs/agent-skill-usage.md) guides Claude Code or Codex through OpenAPI candidates and **unapproved** Security Profile drafts. Only the synthetic localhost demo may be run through the Skill; remote approval enforcement and verified cross-agent model evaluations are pending. The [Phase 11 evaluation protocol and matrix](docs/phase11-evaluation.md) defines the live acceptance criteria.

[Evaluate the Skill yourself](docs/user-guide/manual-evaluation.md) · [日本語の評価手順](docs/ja/user-guide/manual-evaluation.md)

For query identifiers and cross-tenant reads, see the [additional localhost demos](docs/phase10-query-bola.md).

## Documentation

- **[Documentation index](docs/README.md)** — all guides and technical references
- [User Guide](docs/user-guide/README.md) — setup, configuration, generation, execution, troubleshooting
- [Security Test Catalog](docs/security-test-catalog.md) — what is defined and currently supported
- [Security Profile](docs/security-profile.md) — ownership, access policy and fixture rules
- [OpenAPI Applicability](docs/openapi-applicability.md) — structural matching and limitations
- [Postman Generator](docs/postman-generator.md) — generated Collection and environment
- [Execution and Reporting](docs/execution-reporting.md) — CLI execution, CI and coverage semantics
- [Architecture](docs/architecture.md) — system components and boundaries
- [Project introduction (Japanese only)](https://yokawasa.github.io/postman-api-security-kit/) — illustrated project overview for the project users
- [Development Roadmap](docs/roadmap.md) — implementation history and future work

## Development checks

```bash
python scripts/validate_knowledge.py
python scripts/validate_catalog.py
python scripts/validate_test_mappings.py
python -m unittest discover -s tests -v
```

## License and support

Apache License 2.0. See [LICENSE](LICENSE). This is an independent community project, not an official or officially supported Postman product. Only test APIs you are explicitly authorized to assess.
