# postman-api-security-kit

An independent, experimental API security testing toolkit for Postman, focused on authorization and business logic vulnerabilities. This is not an official Postman product.

## Design documents

- [Phase 1 taxonomy and framework registry](docs/phase1-security-taxonomy.md)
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

## License

Apache License 2.0. See [LICENSE](LICENSE).

This is an independent, experimental open-source project for API security testing with Postman. It is not an official Postman product and is not officially supported by Postman.
