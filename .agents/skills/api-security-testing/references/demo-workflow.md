# Synthetic localhost BOLA demo

The repository includes a disposable local API in `examples/demo/server.py`. It binds only to `127.0.0.1` and recognizes fake tokens.

Only if the user requests it, **start** the server in secure mode:
```bash
python examples/demo/server.py --mode secure --port 8765
```
In a separate terminal prepare the demo package:
```bash
python examples/demo/prepare.py --port 8765 --output /tmp/api-security-skill-demo
```
The helper checks a static local health payload. This **is not authentication**; use only the local server the developer started.

Ask the developer **separately** whether to execute the Postman Collection against that specific localhost demo. Only after an explicit yes:
```bash
postman collection run /tmp/api-security-skill-demo/security.collection.json \
  -e /tmp/api-security-skill-demo/security.environment.json \
  --no-report-events --ignore-redirects
```

To demonstrate detection, the developer can stop and restart the same local service with `--mode vulnerable`. Ask before running again. With vulnerable mode the second request returns `200` with the owner canary, so the **security test should fail**. The first (owner baseline) request should succeed in both modes.

Never reuse the synthetic fixture tokens/approvals against any other URL or network interface. Do not use `run_security_tests.py` for a remote target as a substitute for an independently enforced approval boundary.
