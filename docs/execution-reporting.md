# Postman CLI Execution and Reporting

The execution runner runs an **already generated** Postman v2.1 Collection with the real Postman CLI, and keeps execution evidence separate from the generated coverage manifest.

## Signed approvals and the execution trust boundary

The runner now **refuses real-target execution by default**. Set up the required package and environment, then create an **unsigned approval request** without contacting the API:

```bash
python scripts/execution_approval.py request --package /tmp/my-security-tests \
  --profile /tmp/reviewed-security-profile.yaml \
  --spec your-openapi.yaml --output /tmp/approval-request.json
```

A human operator must review the **exact** Postman Collection, Security Profile, target origin, fixture isolation and approved actions. Generate a signing key **only in the isolated operator environment**, for example with OpenSSL:

```bash
openssl genpkey -algorithm Ed25519 -out /secure/operator-private.pem
openssl pkey -in /secure/operator-private.pem -pubout -out /protected/operator-public.pem
```

Create `/trusted/executor-nonces` as a persistent directory owned by the executor with mode `0700`. Do not permit the agent to choose or change its path. The example paths represent **different protected machines or permission domains**, not accessible paths in the agent's workspace. Deliver only the public key to the trusted executor. Signing keys must never be generated or used by an agent.

In a **separate, human-controlled signing environment**, inaccessible to the AI agent and its shell/filesystem, sign the reviewed request using an **Ed25519 private key**:

```bash
python scripts/execution_approval.py sign --request /tmp/approval-request.json \
  --private-key /secure/operator-private.pem \
  --output /tmp/signed-approval.json
```

The private key must **never** be placed in the repository, agent workspace, container, accessible environment variables or chat. Provision a trusted public verification key **independently** in the protected execution environment. Then run:

```bash
python scripts/run_security_tests.py \
  --package /tmp/my-security-tests \
  --profile /tmp/reviewed-security-profile.yaml \
  --spec your-openapi.yaml \
  --nonce-store /trusted/executor-nonces \
  --approval /tmp/signed-approval.json \
  --trusted-public-key /protected/operator-public.pem \
  --output /tmp/my-security-results
```

The approval request refuses blocked profiles, includes a human-readable method/path and assertion-count summary (not raw script text), and should be reviewed alongside the actual Collection before signing. The signature binds the exact bytes of the **reviewed OpenAPI and Security Profile**, Collection, populated environment and generation manifest to the approved target origin, GET-only operation class, fixture scope and expiration (10 minutes by default, up to 30 minutes). The runner atomically consumes each nonce in a persistent, private `--nonce-store` directory; a second use is refused. **The nonce is consumed before launching Postman, so an infrastructure failure or a failed test also requires a new signed approval.** This only prevents replay when the directory is controlled by the independent executor, is not cleared between runs, and cannot be altered or replaced by the agent. Any change invalidates the approval. An expired or forged approval blocks the Postman launch.

**Critical limitation:** signature verification is enforced **inside this runner**, not at the network layer. An agent with unrestricted shell access can invoke `postman` directly, choose its own trusted public key, or otherwise bypass the runner. Merely passing `--trusted-public-key` from an agent-controlled shell is **not independent human approval**. For real targets, run the verifier and Postman CLI in a separately permissioned execution service or CI worker where the agent **cannot control the trusted key or bypass the verifier**. This implementation establishes a signed artifact format and runner check; a fully isolated executor, replay protection and identity-bound approval issuance remain integration work. Do not claim it protects against a fully compromised execution environment.

For the synthetic sample API only, the explicit `--demo-local` switch permits unsigned loopback execution with synthetic token checks. It does not grant authorization for any real API, even on localhost:

```bash
python scripts/run_security_tests.py --demo-local \
  --package /tmp/bola-package --output /tmp/bola-secure-results
```

The signed approval also does not validate whether the configured tokens are genuinely authorized identities or whether the target's network redirects, DNS, proxies or scripts can reach other origins. Restrict runner network egress to the approved target in the isolated execution environment.

## Structured Security Profile checks

Use `python scripts/profile_review.py status --spec your-openapi.yaml --profile /tmp/your-profile.yaml` for a machine-readable per-test list of `blocked/ready` states and missing prerequisites. The `ready` status is **declarative**, not evidence of verified human consent. The optional `merge-proposals` action creates a **new file only**, preserving existing reviewed bindings, verified fixture data and target flags; it rejects conflicting changes rather than silently updating policy. Changes to `target` or `workflows` are explicitly rejected rather than silently ignored.

Postman CLI must be installed on `PATH`; the runner invokes:

```text
postman collection run <collection.json> -e <environment.json> --no-report-events --ignore-redirects -r junit --reporter-junit-export <report.xml>
```

The runner never echoes the CLI's raw stdout or stderr: these may contain response data. It writes `postman-junit.xml` and a sanitized `security-execution.json` summary. The JUnit report may itself contain sensitive values in error messages: protect or discard it according to your data handling policy. Use CI secret storage for real tokens and avoid committing a populated environment.

The runner refuses an empty generated Collection, missing or disabled required runtime environment values, duplicate environment keys, or unsafe fixture identifiers. Use the generated environment keys, which follow the fixture aliases in the reviewed profile. Fixture IDs must contain only ASCII letters, digits, and `._~-` (excluding `.` and `..` as complete values). It refuses to overwrite an existing output directory. It exits 0 only when the CLI succeeds and all emitted JUnit assertions pass. Failure to launch the CLI, a missing or empty JUnit report, a nonzero CLI exit, and any failed/skipped assertion result in nonzero exit.

## Separate denominators

The generated package's `coverage-manifest.json` records **generated catalog scenarios**. This is **not** the number of successfully executed tests.

The execution summary reports independently:

| Item | Meaning |
| --- | --- |
| `catalog_total` | All defined catalog attack tests (currently 55) |
| `generated_scenarios` | Scenarios compiled into Postman Collections (seven standalone GET templates currently supported) |
| `generated_requests` | Requests in the generated Collection (one for tenant list scope, two for role checks, field visibility or BOLA, or three with a `shared_reader`) |
| `executed_assertions` | JUnit test-case results (total, passed, failed, skipped, errors) |
| `execution_status` | passed, failed or incomplete; not a security grade |
| `assertion_outcomes` | Optional pass/fail values in Collection request and assertion order. The runner requires unique, complete JUnit suite and case matches, consistent suite counts and a matching CLI exit code. |
| `attribution_note` | Present when usable assertion counts could not be attributed to requests. It does not change `execution_status`. |
| `coverage.executed_scenarios` | `null`: aggregate JUnit cannot reliably identify all executed catalog scenarios |

The CLI prints these separate counts and the unknown scenario-level execution status. Missing JUnit is an unknown result, not zero failed assertions; skipped assertions are not verified. No overall "security coverage percentage" is inferred from `passed/total` assertions. That statistic only describes the **observed assertions**. Additional per-request/test-ID traceability will be required before reporting scenario execution coverage.

## Local end-to-end demo

Follow [Getting Started](user-guide/getting-started.md). The CI workflow [BOLA demo](../.github/workflows/bola-demo.yml) installs Postman CLI, starts the secure loopback API, prepares synthetic Collections for path BOLA, query BOLA and cross-tenant read, and checks that each run passes. It then restarts the server in vulnerable mode and verifies that **the test fails**. Both outcomes are expected.

```bash
python examples/demo/server.py --mode secure --port 8765
# In another terminal:
python examples/demo/prepare.py --port 8765 --output /tmp/bola-package
python scripts/run_security_tests.py --demo-local --package /tmp/bola-package --output /tmp/bola-secure-results
```

Stop the server, restart with `--mode vulnerable`, then run the same package with a **different** report output directory. A nonzero exit now demonstrates that the BOLA assertions detected the intentionally exposed owner canary.

No external API is used, no real credentials are involved, and no cloud-reporting events are sent by the runner. Installation of the Postman CLI in CI requires outbound access to the package registry, but the **security test requests** only reach `127.0.0.1`.

## Roadmap

The runner supports AUTHZ-OBJ-001, AUTHZ-OBJ-004, AUTHZ-TENANT-001, AUTHZ-TENANT-003, AUTHZ-PROP-005, AUTHZ-PROP-006 and AUTHZ-FUNC-008. The other 48 catalog scenarios remain unimplemented for execution. Expand renderers and per-test traceability before claiming broader coverage. Test failure is evidence of the particular observed security invariant, not proof that every form of authorization weakness was detected.

## Current validation boundaries

The runner verifies signatures, reviewed profile readiness and exact package hashes for its signed-approval mode; it stages approved packages into private temporary files before executing. An operator check remains necessary: signature validation cannot establish authorization authenticity if the private key or trusted verifier is accessible to the agent, nor can the runner prevent direct CLI invocation outside a protected executor.

The runner derives runtime requirements from the generated Collection’s per-request declarations, including the union of variables for all emitted scenarios. This does not widen the single-scenario limit of signed approvals or demo mode. Before adding more families, move these requirements into a versioned, per-scenario manifest contract and validate request counts and per-scenario assertion evidence. The current runner checks scenario counts but cannot prove that every expected assertion ran; even an all-pass report is limited to emitted assertions.

JUnit input is capped at 10 MiB. Launch and timeout failures retain their diagnostic reason alongside report parsing errors. Console diagnostics show the CLI exit code and report error without printing raw CLI output. Filesystem errors return exit code 2.

The demo workflow pins Postman CLI to 1.102.0. GitHub Actions still use major-version tags; immutable action revisions remain a supply-chain follow-up.
