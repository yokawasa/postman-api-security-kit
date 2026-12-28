# Getting Started: Detect a BOLA Vulnerability

[User Guide](README.md) · [Japanese](../ja/user-guide/getting-started.md)

This hands-on example uses a **loopback-only**, synthetic API. You will see an authorized owner read succeed, a different user denied in secure mode, and the same user improperly allowed in vulnerable mode.

## Compare six offline examples

With Python 3.12 or later, run this command at the repository root. It uses only the standard library and synthetic data in memory. No server or sign-in is needed.

```bash
python3 examples/demo/read_patterns.py
```

Each `OK` means the protected results matched the policy and the comparison showed the expected difference. These examples provide no evidence about your API and do not count as Postman executions.

| Case | Expected behavior | Difference to catch |
| --- | --- | --- |
| `parent` (BOLA) | A line belongs to just one order | Another order shows the same line |
| `owner` (BOLA) | Only the owner sees the receipt | A peer also sees it |
| `field` (BOPLA) | Members see only the order ID | An internal note is included |
| `role` (BFLA) | Only auditors see the summary | A member also sees it |
| `tenant` | Each tenant sees all and only its orders | One foreign order appears |
| `approval` | Only approved receipts are published | A pending receipt appears |

To inspect one case, substitute any case name above for `field`.

```bash
python3 examples/demo/read_patterns.py --case field
```

Read each pair in the order shown by `Inputs`. For `field`, staff is on the left and the member on the right. Compare the right side of `Protected` and `Comparison` for `internal_note`. Exit code 0 means all selected examples behaved as expected. An unexpected result returns 1. Stop here or continue with the separate local API tutorial below.

## Prerequisites

Complete [setup](installation.md) and activate the environment at the repository root. Use a free local port (8765 below). Steps 3 and 4 need a configured Postman CLI. You can also [check the sample with Python alone](#without-postman-cli).

## Step 1: Start the safe example API

In **terminal A**, run:

```bash
python examples/demo/server.py --mode secure --port 8765
```

The API listens only on `127.0.0.1`, never `0.0.0.0`. Keep it running while using terminal B.

To inspect the local service:

```bash
curl -sS http://127.0.0.1:8765/health
curl -i -H 'Authorization: Bearer demo-owner-token' http://127.0.0.1:8765/orders/order-1001
curl -i -H 'Authorization: Bearer demo-peer-token' http://127.0.0.1:8765/orders/order-1001
```

The owner gets `200` with `DEMO-OWNER-CANARY-DO-NOT-SHARE`; the peer gets `403`. These are **fake credentials** used only by this example.

## Step 2: Generate the security tests

In **terminal B**, from the repository root:

```bash
source .venv/bin/activate
demo=$(mktemp -d)
echo "$demo"
python examples/demo/prepare.py --port 8765 --output "$demo/package"
```

This helper checks the local demo's service identifier and mode at `/health`, constructs a **demo-only** reviewed Security Profile from the synthetic fixtures, and invokes the **same production generator** used for real APIs. It creates:

```text
$demo/package/
├── security.collection.json
├── security.environment.json
└── coverage-manifest.json
```

Expect **1 generated scenario / 2 requests**. Other catalog tests remain unbound and are listed in the manifest. The environment file contains only fixed synthetic demo values; do not substitute real credentials or commit it.

Keep terminal B open. The remaining commands use its `$demo` variable.

## Step 3: Execute with Postman CLI

```bash
postman collection run "$demo/package/security.collection.json" \
  -e "$demo/package/security.environment.json" \
  --no-report-events --ignore-redirects
```

Expected secure behavior: the owner baseline returns `200` with the canary, the non-owner request returns `403` without it, and all three assertions pass (owner baseline, denial status, and canary absence).

## Step 4: Detect intentional BOLA

Stop terminal A with Ctrl+C, then restart it in **vulnerable** mode on the same port:

```bash
python examples/demo/server.py --mode vulnerable --port 8765
```

Reuse the already-generated Collection and environment. Run the Postman CLI command from Step 3 again. This time the second request improperly returns `200` and discloses the canary. The generated Postman assertions should **fail**, and the Collection run should return a nonzero exit code.

This is intentional. Do **not** interpret a failing security test as a failed demonstration: it means the test detected the seeded BOLA flaw.

## Step 5: Review results

```bash
python -m json.tool "$demo/package/coverage-manifest.json"
```

The manifest records what was **generated**; it does not show actual run results. See [Interpreting Results](interpreting-results.md).

## Without Postman CLI

```bash
python -m unittest discover -s tests -p test_demo_api.py -v
```

This checks the local API's 200/403/401 behavior, vulnerable 200 disclosure and package creation, **not** the generated Postman JavaScript. The separate opt-in `RUN_POSTMAN_SMOKE=1` test (see [Running Tests](running-tests.md)) exercises that JavaScript if the CLI is installed.

## Safety

This example intentionally includes a security vulnerability. The server binds only to `127.0.0.1`, uses no database or real credentials, and must not be deployed or exposed on a shared network. The helper only connects directly to `127.0.0.1`, ignores proxy environment variables, rejects redirects, and checks the expected service identifier and mode. This static health payload is a sanity check, not authentication: another local process could imitate it. Only prepare against the demo process you started.

## Finish

Press `Ctrl+C` in terminal A to stop the server. Next, [work with an AI agent](using-ai-agents.md) or [inspect your own OpenAPI file](your-openapi.md).
