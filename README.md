# postman-api-security-kit

An independent, experimental API security testing toolkit for Postman, focused on authorization and business logic vulnerabilities. This is not an official Postman product.

## Start here

- [User Guide](docs/user-guide/README.md)
- [Hands-on BOLA demo (secure and intentionally vulnerable)](docs/user-guide/getting-started.md)

## Phase 7 execution and CI

- [Postman CLI execution and reporting](docs/phase7-execution.md)
- [BOLA demo GitHub Actions](.github/workflows/bola-demo.yml)

## Design documents

- [Phase 1 taxonomy and framework registry](docs/phase1-security-taxonomy.md)
- [Phase 6 Postman Security Test Generator](docs/postman-generator.md)
- [Phase 5 Security Profile](docs/security-profile.md)
- [Phase 4 OpenAPI Applicability and Inference](docs/openapi-applicability.md)
- [Phase 3 Security Test Catalog (54 cases)](docs/security-test-catalog.md)
- [Phase 2 Catalog Authoring Guide](docs/catalog-authoring-guide.md)
- [Catalog JSON Schema](schema/catalog.schema.json)
- [Roadmap](docs/roadmap.md)
- [Extensible security testing architecture](docs/architecture.md) — includes a GitHub-rendered Mermaid diagram.
- [Editable architecture diagram (Mermaid source)](docs/architecture.mmd)

## Validate security knowledge

```bash
python -m pip install -r requirements-dev.txt
python scripts/validate_knowledge.py
python scripts/validate_catalog.py
python scripts/validate_test_mappings.py
python -m unittest discover -s tests -v
```

## Offline applicability planning

```bash
python scripts/plan_applicability.py --spec examples/openapi/orders.yaml --output /tmp/applicability.json
```

Reports are structural hints only; they do not execute requests or demonstrate security coverage.

## Offline Security Profile workflow

```bash
python scripts/security_profile.py init --spec examples/openapi/orders.yaml --output /tmp/security-profile.yaml
python scripts/security_profile.py validate --spec examples/openapi/orders.yaml --profile /tmp/security-profile.yaml
python scripts/security_profile.py refine --spec examples/openapi/orders.yaml --profile /tmp/security-profile.yaml --output /tmp/refined-plan.json
```

A generated profile contains **proposals**, not verified access permissions. No API requests are sent.

## Generated BOLA test scope

The [Postman generator](docs/postman-generator.md) supports one cross-user read scenario. A passing run establishes an owner baseline, a reviewed 403/404 denial, and that the configured canary was not found in the non-owner response body. It does **not** establish that no other data leaked. A 401 response fails because invalid authentication does not exercise object-level authorization.

## License

Apache License 2.0. See [LICENSE](LICENSE).

This is an independent, experimental open-source project for API security testing with Postman. It is not an official Postman product and is not officially supported by Postman.
