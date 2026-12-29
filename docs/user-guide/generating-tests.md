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
