# Running Security Tests

[User Guide](README.md) · [Japanese](../ja/user-guide/running-tests.md)

For a real authorized test target, fill the generated Postman environment *outside version control* with an approved base URL, owner/non-owner tokens, a verified owner resource ID and a unique string present in the legitimate owner's response.

Current variable names for the BOLA template:

```text
base_url
actor_owner_token
actor_non_owner_token
fixture_owner_resource_id
canary_owner_resource
```

Run with [Postman CLI](https://learning.postman.com/docs/postman-cli/postman-cli-run-collection/):

```bash
postman collection run /tmp/my-security-tests/security.collection.json \
  -e /tmp/my-security-tests/security.environment.json
```

The owner baseline must pass first, then non-owner access must return the reviewed `403` or `404`. A `401` is deliberately **not** accepted as a BOLA result because invalid credentials do not establish object-level authorization.

For the **local-only demo**, use the populated environment prepared by [Getting Started](getting-started.md) and append `--no-report-events --ignore-redirects` to avoid reporting synthetic fixture traffic. The generator itself **never** sends requests.

For real targets, decide explicitly whether run reporting to Postman is appropriate. A signed-in CLI may include fixture or response data in reports. Add `--no-report-events` when reporting is not intended; only enable reporting with approval for the data and destination. Keep any local reports outside version control as well.

If Postman CLI is installed, the repository also contains an opt-in runtime smoke test against a disposable loopback server:

```bash
RUN_POSTMAN_SMOKE=1 python -m unittest discover -s tests -p test_postman_runtime.py -v
```

The smoke tests also prepare the actual demo package, verify that secure mode passes, and rerun the unchanged package against vulnerable mode to verify failure.

The default CI unit-test suite skips these integration tests unless explicitly enabled. The BOLA demo CI workflow separately runs the execution wrapper against secure and vulnerable modes.

## Automated execution reports

For real targets, use signed, target/package-bound execution approval in a protected runner as described in [Execution and Reporting](../execution-reporting.md). For the synthetic loopback demo only, use `python scripts/run_security_tests.py --demo-local --package /tmp/my-security-tests --output /tmp/my-security-results` to run Postman CLI and create a sanitized JSON summary plus a JUnit XML file. See [Execution and Reporting](../execution-reporting.md). Do not upload JUnit reports from real APIs to a public artifact store without checking their contents.
