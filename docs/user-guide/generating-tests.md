# Generating Tests

[User Guide](README.md) · [Japanese](../ja/user-guide/generating-tests.md)

For an authorized API with an operator-reviewed Security Profile:

```bash
python scripts/generate_postman.py \
  --spec your-openapi.yaml \
  --profile /tmp/your-profile.yaml \
  --output /tmp/my-security-tests
```

The generator writes a Postman Collection v2.1, a **blank** environment template, and a coverage manifest. It refuses to overwrite an existing directory; use a new destination each time.

**Why is `item: []` empty?** The example `examples/security-profile.example.yaml` is intentionally blocked. A profile must have target authorization, isolated environment, verified fixtures, explicit authorization rules and a confirmed binding before the supported BOLA scenario can be generated.

Inspect the cause using:

```bash
python - <<'PY'
import json
p = json.load(open("/tmp/my-security-tests/coverage-manifest.json"))
for row in p["outcomes"]:
    if row["test_id"] == "AUTHZ-OBJ-001":
        print(json.dumps(row, indent=2))
PY
```

Only `AUTHZ-OBJ-001` (cross-user path), `AUTHZ-OBJ-004` (cross-user query), and `AUTHZ-TENANT-001` (cross-tenant path read) currently have executable GET templates. The other 51 catalog scenarios remain descriptions; the manifest reports them as unbound or unsupported. The generated **environment template contains no secrets, base URL, or fixture IDs**.

To see a **populated, runnable localhost-only example**, follow [Getting Started](getting-started.md) or the [query BOLA and cross-tenant demos](../read-authorization-templates.md). Do not copy its demo-only approval settings into a real-world profile.

## Check a shared read

For the [tenant example](../../examples/security-profile-tenant.example.yaml), add `shared_reader: same_tenant_peer` to the `AUTHZ-TENANT-001` binding in a local copy. Review this change with the API owner. Use only when the owner and peer have explicit `allow` rules for the same object and operation, and the peer may see the fixture marker. Verify three separate identities and their tenant assignments. Different tokens alone cannot prove different identities. The bundled runner refuses to start when tokens repeat. A direct Postman run does not: the script reports an error, but the requests are still sent and assertions can show as passed. Treat any script error as a failed run. Leaving out the field preserves the two-request test.

For the synthetic demo, start the [local server](getting-started.md) in secure mode. Run these commands in another terminal. The demo sets the field for you.

```bash
work=$(mktemp -d)
python examples/demo/prepare.py --shared-read --port 8765 --output "$work/package"
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
python scripts/coverage_report.py --package "$work/package" --execution "$work/results/security-execution.json"
```

Expect four passing assertions for three rules. Restart the server on the same port with `--mode overrestricted` and repeat the commands with a new work directory. The runner exits with status 1. Read the report even after that failure. Only the peer should fail. With `--mode vulnerable`, only foreign access denial should fail. A failed owner baseline leaves both other results unknown.
