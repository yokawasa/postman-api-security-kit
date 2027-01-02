# 4. Running Security Tests

[User Guide](README.md) · [Japanese](../ja/user-guide/running-tests.md)

Continuing the walkthrough? Jump to the [orders sample](#order-demo).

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

<a id="order-demo"></a>

## Orders sample

After confirming one scenario and two requests in step 3, use the same terminal B.

Check that the server you started in terminal A is still running.

```bash
curl --noproxy '*' -fsS http://127.0.0.1:8765/health
```

Proceed only if `service` is `postman-api-security-kit-demo` and `mode` is `secure-404`. If the request fails or the values differ, stop and check 2-1 before running any tests.

The generated `security.environment.json` has empty values. Keep populated copies private and outside Git. Use `--env-var` to supply the local address, two synthetic tokens, order number and owner-only marker for this run.

```bash
postman collection run "$demo/package/security.collection.json" \
  -e "$demo/package/security.environment.json" \
  --env-var "base_url=http://127.0.0.1:8765" \
  --env-var "actor_owner_token=demo-owner-token" \
  --env-var "actor_non_owner_token=demo-peer-token" \
  --env-var "fixture_owner_resource_id=order-1001" \
  --env-var "canary_owner_resource=DEMO-OWNER-CANARY-DO-NOT-SHARE" \
  --no-report-events --ignore-redirects
```

[Check the results and stop the server in step 5](interpreting-results.md#order-demo).
