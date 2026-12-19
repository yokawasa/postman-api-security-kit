# Postman CLI Execution and Reporting

The execution runner runs an **already generated** Postman v2.1 Collection with the real Postman CLI, and keeps execution evidence separate from the generated coverage manifest.

## Execute an authorized package

After setting environment variables in a *local, untracked* generated environment, and verifying that the target is authorized and isolated:

```bash
python scripts/run_security_tests.py \
  --package /tmp/my-security-tests \
  --output /tmp/my-security-results
```

Postman CLI must be installed on `PATH`; the runner invokes:

```text
postman collection run <collection.json> -e <environment.json> --no-report-events --ignore-redirects -r junit --reporter-junit-export <report.xml>
```

The runner never echoes the CLI's raw stdout or stderr: these may contain response data. It writes `postman-junit.xml` and a sanitized `security-execution.json` summary. The JUnit report may itself contain sensitive values in error messages: protect or discard it according to your data handling policy. Use CI secret storage for real tokens and avoid committing a populated environment.

The runner refuses an empty generated Collection or missing required runtime environment values. It refuses to overwrite an existing output directory. It exits 0 only when the CLI succeeds and all emitted JUnit assertions pass. Failure to launch the CLI, a missing or empty JUnit report, a nonzero CLI exit, and any failed/skipped assertion result in nonzero exit.

## Separate denominators

The generated package's `coverage-manifest.json` records **generated catalog scenarios**. This is **not** the number of successfully executed tests.

The execution summary reports independently:

| Item | Meaning |
| --- | --- |
| `catalog_total` | All defined catalog attack tests (currently 54) |
| `generated_scenarios` | Scenarios compiled into Postman Collections (currently one BOLA template) |
| `generated_requests` | Requests in the generated Collection (two for current BOLA) |
| `executed_assertions` | JUnit test-case results (total, passed, failed, skipped, errors) |
| `execution_status` | passed, failed or incomplete; not a security grade |
| `coverage.executed_scenarios` | `null`: aggregate JUnit cannot reliably identify all executed catalog scenarios |

No overall "security coverage percentage" is inferred from `passed/total` assertions. That statistic only describes the **observed assertions**. Additional per-request/test-ID traceability will be required before reporting scenario execution coverage.

## Local end-to-end demo

Follow [Getting Started](user-guide/getting-started.md). The CI workflow [BOLA demo](../.github/workflows/bola-demo.yml) installs Postman CLI, starts the secure loopback API, prepares a synthetic Collection, and checks that the run passes. It then restarts the server in vulnerable mode and verifies that **the test fails**. Both outcomes are expected.

```bash
python examples/demo/server.py --mode secure --port 8765
# In another terminal:
python examples/demo/prepare.py --port 8765 --output /tmp/bola-package
python scripts/run_security_tests.py --package /tmp/bola-package --output /tmp/bola-secure-results
```

Stop the server, restart with `--mode vulnerable`, then run the same package with a **different** report output directory. A nonzero exit now demonstrates that the BOLA assertions detected the intentionally exposed owner canary.

No external API is used, no real credentials are involved, and no cloud-reporting events are sent by the runner. Installation of the Postman CLI in CI requires outbound access to the package registry, but the **security test requests** only reach `127.0.0.1`.

## Roadmap

The reporting and CI foundation is in place; only AUTHZ-OBJ-001 has a rendering template. The other 53 catalog scenarios remain unimplemented for execution. Expand renderers and per-test traceability before claiming broader coverage. Test failure is evidence of the particular observed security invariant, not proof that every form of authorization weakness was detected.

## Current validation boundaries

The runner warns before execution to recheck the environment target and Collection requests. This is an operator check, not a target allowlist or an integrity guarantee: editing a generated package can change the destination. Run only trusted packages against explicitly authorized targets.

Runtime environment requirements currently belong to the single BOLA template. Before adding templates, move their requirements into a versioned manifest contract and validate request counts and per-scenario assertion evidence. The current runner checks scenario counts but cannot prove that every expected assertion ran; even an all-pass report is limited to emitted assertions.

JUnit input is capped at 10 MiB. Launch and timeout failures retain their diagnostic reason alongside report parsing errors. Console diagnostics show the CLI exit code and report error without printing raw CLI output. Filesystem errors return exit code 2.

The demo workflow pins Postman CLI to 1.102.0. GitHub Actions still use major-version tags; immutable action revisions remain a supply-chain follow-up.
