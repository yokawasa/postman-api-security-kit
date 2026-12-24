# postman-api-security-kit

An independent open-source API security testing toolkit using Postman, focused on authorization and business-logic vulnerabilities. **Not an official Postman product.**

The project combines an OpenAPI specification, a framework-neutral security test catalog, and an explicit Security Profile to generate and run targeted tests. Currently, three non-mutating GET authorization scenarios have executable Postman templates (cross-user path BOLA, cross-user query BOLA and cross-tenant object read). The other 51 catalog cases remain declarative definitions, **not** runnable tests.

## Agent Skill (early implementation)

[API Security Testing Agent Skill](docs/agent-skill-usage.md) guides Claude Code or Codex through OpenAPI candidates and **unapproved** Security Profile drafts. Only the synthetic localhost demo may be run through the Skill; remote approval enforcement and verified cross-agent model evaluations are pending. The [Phase 11 evaluation protocol and matrix](docs/phase11-evaluation.md) defines the live acceptance criteria.

[Evaluate the Skill yourself](docs/user-guide/manual-evaluation.md) · [日本語の評価手順](docs/ja/user-guide/manual-evaluation.md)

## Get started

**[Getting Started — detect a BOLA vulnerability with the local demo](docs/user-guide/getting-started.md)**

This hands-on exercise uses an intentionally vulnerable, loopback-only sample API. It demonstrates an authorized owner read, a denied peer read in secure mode, and a failing security test when object authorization is disabled.

```bash
python -m pip install -r requirements-dev.txt
python examples/demo/server.py --mode secure --port 8765
```

In a second terminal, generate a synthetic demo package and run it with an installed Postman CLI:

```bash
python examples/demo/prepare.py --port 8765 --output /tmp/postman-bola-secure
postman collection run /tmp/postman-bola-secure/security.collection.json \
  -e /tmp/postman-bola-secure/security.environment.json \
  --no-report-events --ignore-redirects
```

For the complete walkthrough, including the deliberately vulnerable mode and expected failed test, follow [Getting Started](docs/user-guide/getting-started.md). For new query-identifier BOLA and cross-tenant read scenarios, see [Phase 10 authorization demos](docs/phase10-query-bola.md).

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
