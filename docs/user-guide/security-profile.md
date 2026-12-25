# Security Profile for Real APIs

[User Guide](README.md) · [Japanese](../ja/user-guide/security-profile.md)

OpenAPI generally tells us **which API operations exist**, not **who owns data or should be denied**. A Security Profile supplies actors, roles, tenants, resource ownership, intended authorization decisions, workflow metadata and fixture aliases. The [schema](../../schema/security-profile.schema.json) and [design notes](../security-profile.md) define the format.

```bash
python scripts/security_profile.py init --spec your-openapi.yaml --output /tmp/your-profile.yaml
```

The generated profile is deliberately unapproved: `authorization_confirmed: false`, `isolated_environment: false`, and fixture statuses `missing`. Review each binding, provide a real policy for the operation, and use **only an environment you are authorized to test**. Never change these flags merely to make generation succeed.

A valid BOLA binding needs a real *owner* and a *non-owner* with separate valid credentials, a known owner resource, an explicit `deny` rule and a reviewed denial status (`403` or `404` for the current generator). Mark the fixture statuses `verified` only after the actual fixture relationships are confirmed. Store **credential references**, not access tokens or live object IDs, in your source-controlled configuration.

```bash
python scripts/security_profile.py validate --spec your-openapi.yaml --profile /tmp/your-profile.yaml
python scripts/security_profile.py refine --spec your-openapi.yaml --profile /tmp/your-profile.yaml --output /tmp/refined-plan.json
```

`ready` means **metadata prerequisites are declared**, not that any request was executed or that the authorization checks passed. See [Generating Tests](generating-tests.md).

For the synthetic walkthrough, use [Getting Started](getting-started.md) rather than manually changing approval flags.
