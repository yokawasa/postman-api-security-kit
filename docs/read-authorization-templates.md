# GET authorization templates for read access

The Postman generator supports seven read-only checks. Choose the template that matches the identifier and the access rule.

- `AUTHZ-OBJ-001`: GET an owner resource via a **path** identifier, e.g. `/orders/{orderId}`.
- `AUTHZ-OBJ-004`: GET an owner resource via a **query** identifier, e.g. `/orders/by-id?orderId=123`.
- `AUTHZ-TENANT-001`: GET an object from a **different tenant**, using an explicit, reviewed cross-tenant policy and owner/foreign-tenant identities.

- `AUTHZ-TENANT-003` checks a [complete, unfiltered GET](user-guide/generating-tests.md) against the reviewed tenant and exact visible ID set.
- `AUTHZ-PROP-005` and `AUTHZ-PROP-006` compare owner and reader fields on one record or every record in a complete list.
- `AUTHZ-FUNC-008` checks that an administrator can read a tenant report and an ordinary member is denied without receiving its marker.

The generator also records `generation_traceability` with each test ID, confirmed profile binding, Collection request and assertion name. This reports **generated** checks, not which checks ran or passed. The other 48 catalog tests are declarative only. This does **not** add PATCH/DELETE, write-side property checks, privileged mutations, comprehensive tenant-isolation coverage or stateful business-flow testing. None of the generated code contains live credentials, and generation does not make HTTP requests.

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

The intentionally vulnerable demo returns 200 with owner data to the peer, so the security test must fail. The CI workflow checks both modes for the three single-object variants. The optional Postman smoke suite also exercises list scope.

## Cross-tenant GET scenario

The additional synthetic tenant-isolation test validates `GET /tenant-orders/{orderId}` using a legitimate owner from tenant A and a distinct valid user from tenant B. The Security Profile declares that cross-tenant access must be denied.

Start the same loopback demo in secure mode, then run in a separate terminal:

```bash
python examples/demo/prepare.py --tenant-id --port 8765 --output /tmp/tenant-read-package
python scripts/run_security_tests.py --demo-local \
  --package /tmp/tenant-read-package --output /tmp/tenant-read-secure
```

With `--mode secure`, the owner baseline returns 200 and the tenant-B user receives 403; the test passes. Restart the demo in `--mode vulnerable` and run against a **new** output directory; the foreign tenant sees the protected canary, so the test fails. Both flows are exercised in CI. The template tests the declared cross-tenant denial policy for one pair of identities and one object, not general tenant semantics. The secure demo allows the same-tenant peer; the default test checks only owner access and foreign-tenant denial. The [shared read demo](user-guide/generating-tests.md) adds the peer and a case where the server wrongly denies access.

The separate [tenant OpenAPI](../examples/openapi/orders-tenant.yaml) and [tenant Security Profile](../examples/security-profile-tenant.example.yaml) are provided for offline generation. Their target approval and fixture verification flags remain **false/unverified by default**. A developer must explicitly verify tenant relationships; being in a different tenant is not inferred merely from a parameter name.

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

Only one explicit safe query parameter matching the identifier rules can be selected; multiple candidate query identifiers are marked unsupported. Runtime fixture IDs must consist only of ASCII letters, digits, and `._~-` (excluding the complete values `.` and `..`); this prevents delimiters or dot segments from changing the requested URL. The runner rejects unsafe IDs before launching Postman, and the template also checks them in its pre-request script. A status code alone is insufficient: the positive owner baseline and data-disclosure canary are required. This template does not assess all sensitive response fields or full API security.
