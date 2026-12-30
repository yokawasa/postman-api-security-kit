# Postman Security Test Generator

## Implemented scope

The generator creates a **Postman Collection v2.1**, an **empty runtime environment template**, and a **coverage manifest** from an OpenAPI 3.x specification, a Security Profile, and the versioned Security Test Catalog.

The seven executable GET templates include **AUTHZ-OBJ-001** (cross-user, one path identifier), **AUTHZ-OBJ-004** (cross-user, one unambiguous query identifier), **AUTHZ-TENANT-001** (cross-tenant read via path identifier), **AUTHZ-TENANT-003** (filtered list), **AUTHZ-PROP-005** and **AUTHZ-PROP-006** (detail and list field visibility), plus **AUTHZ-FUNC-008** (role-restricted report). Other catalog entries are explicitly listed as unbound, blocked, not applicable, or unsupported. An entry that is `ready` in the Security Profile is *not* automatically a supported Postman template.

The package is produced **offline**: this command never calls the API or reads credentials. Query-ID generation uses only explicitly declared OpenAPI query parameters, rejects ambiguous query identifiers, and never assumes owner-only permissions from the parameter name. Generation and actual execution are separate operations.

## Generate

```bash
python -m pip install -r requirements-dev.txt
python scripts/generate_postman.py \
  --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml \
  --output /tmp/api-security-generated
```

The checked-in example is intentionally **blocked** (target authorization and isolation flags are false). This produces an empty Collection and a manifest explaining why. Do not set these flags to true unless the target is explicitly authorized and a disposable environment has been verified.

An operator-provided profile with a `confirmed` `AUTHZ-OBJ-001`, `AUTHZ-OBJ-004`, or `AUTHZ-TENANT-001` binding, valid deny policy, verified owner/non-owner actors, verified owner resource fixture, and the two target safety gates can generate the BOLA scenario. No other family silently falls back to a generic request.

The command refuses to overwrite an existing output directory. Use a new output path to preserve prior reports and generated artifacts.

Artifacts are serialized in a staging directory, then the destination is created exclusively before files are moved into it. A concurrently created destination is preserved. Publication of the three files is not an atomic directory rename; consume the package only after the command succeeds. The destination intentionally uses mode 0700 on POSIX systems. CI steps running as another user must explicitly arrange appropriate ownership or access after generation.

## Test behavior

For a [tenant list](user-guide/generating-tests.md), a single GET checks the complete set of visible records. For an object read, the default scenario contains two ordered GET requests. A reviewed shared reader adds a third request.

1. The legitimate owner reads the resource. The baseline must return 2xx and the response body must contain a **caller-provided owner canary**.
2. A different user reads that same resource. Its response must have the operator-reviewed denial status (restricted to 403/404 for this template) and must not contain the owner canary.

A ready binding whose allowed statuses include 401 is reported as `unsupported`, not rendered. At runtime, 401 fails the denial assertion: an invalid or expired attacker credential must not count as an object-authorization pass. Both accounts still require valid, separately verified runtime credentials; this template does not include a non-owner liveness request.

The owner baseline avoids treating a missing fixture or invalid identifier as a successful security test. A failed baseline does not automatically stop subsequent requests, but its failing assertion must cause the collection run to fail. Passing the three assertions means that the baseline succeeded, the denial status matched, and the canary was not found in the response body. It is not proof that no other protected field leaked; broader response and state oracles require additional templates.

All required runtime values are blank in the generated environment, with names such as:

```text
base_url
actor_owner_token
actor_non_owner_token
fixture_owner_resource_id
canary_owner_resource
```

Provide credentials, a valid owner object ID and an owner-visible response canary **only at runtime** using secure CI variables or a local environment not checked into Git. Fixture IDs must contain only ASCII letters, digits, and `._~-` (excluding `.` and `..` as complete values); identifiers requiring URL encoding are not yet supported. Verify that the canary appears in the authorized owner's response. Neither credentials nor real IDs are embedded in the catalog, profile or generated Collection.

## Running generated Collection

After configuring the generated environment for an **explicitly authorized isolated target**, the standard Postman CLI command is:

```bash
postman collection run /tmp/api-security-generated/security.collection.json \
  -e /tmp/api-security-generated/security.environment.json
```

The generated environment is intentionally empty and this command will fail until required values are supplied. The generator itself does not invoke Postman CLI. CI/CD execution and reporting are described in [Execution and Reporting](./execution-reporting.md).

## Coverage manifest

`coverage-manifest.json` records the total catalog count, scenario count, generated **request count** (one for tenant list scope, two for role checks, field visibility or a default object read or three with a shared reader), and an outcome for each test and binding, including reasons for not generating it. The `generation_traceability` section links each confirmed binding to its generated Collection requests and assertion names without claiming execution. It does **not** report executed or passed tests and must not be used to claim guideline compliance.

## Security boundaries

All seven templates require a reviewed binding and verified fixtures. The output contains no real tokens, no request body mutations, no outbound calls by the generator, and no URL from the profile copied into the generated environment. Runtime pre-request scripts fail when required variables are missing.

Security Profile `verified` flags and `authorization_confirmed` are operator assertions. The generator checks their presence but cannot validate the operator's authorization or the truth of fixture ownership. Never run the package against public or production targets without separate authorization and suitable safeguards.

## Test and validate

```bash
python -m unittest discover -s tests -v
```

The CI job also checks that the output artifacts parse as JSON and that unsafe or unreviewed configurations do not result in executable requests.

With Postman CLI installed, run the opt-in runtime smoke test:

```bash
RUN_POSTMAN_SMOKE=1 python -m unittest discover -s tests -p test_postman_runtime.py -v
```

This executes the generated JavaScript against a disposable server bound only to `127.0.0.1`, using fake tokens and fixture data. It checks owner-before-non-owner ordering, 403/404 success, 401 failure, canary disclosure, invalid owner/baseline fixtures, and missing runtime variables. Reporting events are disabled with `--no-report-events`. The test skips in the default suite; it requires an installed CLI supporting that option and permission to bind a loopback port. It does not replace standalone Collection v2.1 JSON Schema validation.
