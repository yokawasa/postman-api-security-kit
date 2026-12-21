# Phase 10 — Query-Identifier BOLA GET Demo

This first Phase 10 increment expands the deterministic Postman generator from one to **two** supported, non-mutating test IDs:

- `AUTHZ-OBJ-001`: GET an owner resource via a **path** identifier, e.g. `/orders/{orderId}`.
- `AUTHZ-OBJ-004`: GET an owner resource via a **query** identifier, e.g. `/orders/by-id?orderId=123`.

The generator also records `generation_traceability` with each test ID, confirmed profile binding, Collection request and assertion name. This reports **generated** checks, not which checks ran or passed. The other 52 catalog tests are declarative only. This does **not** add PATCH/DELETE, BOPLA/BFLA, multi-tenant isolation or stateful business-flow testing. None of the generated code contains live credentials, and generation does not make HTTP requests.

## Safe demonstration

Install development dependencies and Postman CLI. Start the intentionally isolated sample API:

```bash
python examples/demo/server.py --mode secure --port 8765
```

In another terminal, create a query-ID Collection with **synthetic fixtures only**:

```bash
python examples/demo/prepare.py --query-id --port 8765 --output /tmp/bola-query-package
python scripts/run_security_tests.py --demo-local \
  --package /tmp/bola-query-package --output /tmp/bola-query-secure
```

The Collection sends two GET requests to `/orders/by-id?orderId={{fixture_owner_resource_id}}`. The owner baseline must return 2xx and include the synthetic canary; the authenticated non-owner must receive a reviewed 403/404 and **must not** receive the canary. Secure mode passes.

Stop the server and restart it as:

```bash
python examples/demo/server.py --mode vulnerable --port 8765
```

Run the **same generated package** using a fresh output path:

```bash
python scripts/run_security_tests.py --demo-local \
  --package /tmp/bola-query-package --output /tmp/bola-query-vulnerable
```

The intentionally vulnerable demo returns 200 with owner data to the peer, so the security test must fail. The CI workflow checks both modes for both BOLA variants.

## Offline generation for your own OpenAPI

```bash
python scripts/generate_postman.py \
  --spec examples/openapi/orders-query.yaml \
  --profile examples/security-profile-query.example.yaml \
  --output /tmp/bola-query-unapproved
```

The checked-in example is deliberately **unapproved**. The generated Collection is empty and the manifest explains why. The operator must separately confirm the ownership policy, documented 403/404 denials, distinct working credentials, isolated test resources and target authorization before producing runnable requests.

The Agent Skill can run `scripts/skill_workflow.py inspect --spec examples/openapi/orders-query.yaml` and draft a proposed `AUTHZ-OBJ-004` Security Profile. It does not promote drafts to confirmed, nor does it independently authorize real-target execution.

**Current execution limitation:** Signed approvals support one isolated, reviewed standalone GET BOLA case per package and still require a trusted signing authority and an independently controlled execution environment. Avoid any network tests against unapproved systems. See [Execution and Reporting](execution-reporting.md).

## Deliberate limitations

Only one explicit safe query parameter matching the identifier rules can be selected; multiple candidate query identifiers are marked unsupported. A status code alone is insufficient: the positive owner baseline and data-disclosure canary are required. This template does not assess all sensitive response fields or full API security.
