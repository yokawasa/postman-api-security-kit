# Phase 6 — Postman Security Test Generator

## Implemented scope

The generator creates a **Postman Collection v2.1**, an **empty runtime environment template**, and a **coverage manifest** from an OpenAPI 3.x specification, a Security Profile, and the versioned Security Test Catalog.

The first executable template supports **AUTHZ-OBJ-001: Cross-user resource read** only, with a reviewed GET operation containing exactly one path resource identifier. All other catalog entries are explicitly listed as unbound, blocked, not applicable, or unsupported. An entry that is `ready` in Phase 5 is *not* automatically a supported Postman template.

The package is produced **offline**: this command never calls the API or reads credentials. Generation and actual execution are separate operations.

## Generate

```bash
python -m pip install -r requirements-dev.txt
python scripts/generate_postman.py \
  --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml \
  --output /tmp/api-security-generated
```

The checked-in example is intentionally **blocked** (target authorization and isolation flags are false). This produces an empty Collection and a manifest explaining why. Do not set these flags to true unless the target is explicitly authorized and a disposable environment has been verified.

An operator-provided profile with a `confirmed` `AUTHZ-OBJ-001` binding, valid deny policy, verified owner/non-owner actors, verified owner resource fixture, and the two target safety gates can generate the BOLA scenario. No other family silently falls back to a generic request.

The command refuses to overwrite an existing output directory. Use a new output path to preserve prior reports and generated artifacts.

## Test behavior

One BOLA scenario is a folder of **two ordered GET requests**:

1. The legitimate owner reads the resource. The baseline must return 2xx and the response body must contain a **caller-provided owner canary**.
2. A different user reads that same resource. Its response must have the operator-reviewed denial status (currently restricted to 401/403/404 for this template) and must not contain the owner canary.

The owner baseline avoids treating a missing fixture or invalid identifier as a successful security test. A failed baseline does not automatically stop subsequent requests, but its failing assertion must cause the collection run to fail. Passing these two assertions is not proof that no other protected field leaked; broader response and state oracles require additional templates.

All required runtime values are blank in the generated environment, with names such as:

```text
base_url
actor_owner_token
actor_non_owner_token
fixture_owner_resource_id
canary_owner_resource
```

Provide credentials, a valid owner object ID and an owner-visible response canary **only at runtime** using secure CI variables or a local environment not checked into Git. Verify that the canary appears in the authorized owner's response. Neither credentials nor real IDs are embedded in the catalog, profile or generated Collection.

## Running generated Collection

After configuring the generated environment for an **explicitly authorized isolated target**, the standard Postman CLI command is:

```bash
postman collection run /tmp/api-security-generated/security.collection.json \
  -e /tmp/api-security-generated/security.environment.json
```

The generated environment is intentionally empty and this command will fail until required values are supplied. The generator itself does not invoke Postman CLI. CI/CD execution and reporting are extended in Phase 7.

## Coverage manifest

`coverage-manifest.json` records the total catalog count, scenario count, generated **request count** (two per supported BOLA scenario), and an outcome for each test and binding, including reasons for not generating it. It does **not** report executed or passed tests and must not be used to claim guideline compliance.

## Security boundaries

Only non-mutating GET denial tests with a reviewed profile, explicit ownership, configured fixture aliases and allowed denial status codes are rendered. The output contains no real tokens, no request body mutations, no outbound calls by the generator, and no URL from the profile copied into the generated environment. Runtime pre-request scripts fail when required variables are missing.

Security Profile `verified` flags and `authorization_confirmed` are operator assertions. The generator checks their presence but cannot validate the operator's authorization or the truth of fixture ownership. Never run the package against public or production targets without separate authorization and suitable safeguards.

## Test and validate

```bash
python -m unittest discover -s tests -v
```

The CI job also checks that the output artifacts parse as JSON and that unsafe or unreviewed configurations do not result in executable requests.
