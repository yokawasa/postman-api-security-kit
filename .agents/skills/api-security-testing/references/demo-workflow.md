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
python scripts/run_security_tests.py --demo-local \
  --package /tmp/api-security-skill-demo \
  --output /tmp/api-security-demo-secure-results
```

The wrapper writes a sanitized `security-execution.json` and a JUnit report. The JUnit XML may include response data in assertion failure messages; keep generated reports out of Git and public artifacts. Never feed raw JUnit or CLI output to an LLM when using real credentials.

To demonstrate detection, the developer can stop and restart the same local service with `--mode vulnerable`. Ask before running again. Run the wrapper using a **new** output directory such as `/tmp/api-security-demo-vulnerable-results`. With vulnerable mode the second request returns `200` with the owner canary, so the **security test should fail**. The first (owner baseline) request should succeed in both modes.

Never reuse the synthetic fixture tokens/approvals against any other URL or network interface. Do not use `run_security_tests.py` for a remote target as a substitute for an independently enforced approval boundary. The demo preparation helper is deliberately separate from the answers-file flow: it uses its own synthetic fixture profile. Answers for a real API do **not** become an executable demo Collection.
