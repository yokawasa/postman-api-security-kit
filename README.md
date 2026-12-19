# postman-api-security-kit

An independent, experimental API security testing toolkit for Postman, focused on authorization and business logic vulnerabilities. This is not an official Postman product.

## Design documents

- [Phase 1 taxonomy and framework registry](docs/phase1-security-taxonomy.md)
- [MVP roadmap](docs/mvp-roadmap.md)
- [Extensible security testing architecture](docs/architecture.md) — includes a GitHub-rendered Mermaid diagram.
- [Editable architecture diagram (Mermaid source)](docs/architecture.mmd)

## Validate Phase 1 data

```bash
python -m pip install -r requirements-dev.txt
python scripts/validate_knowledge.py
python -m unittest discover -s tests -v
```

## License

Apache License 2.0. See [LICENSE](LICENSE).

This is an independent, experimental open-source project for API security testing with Postman. It is not an official Postman product and is not officially supported by Postman.
