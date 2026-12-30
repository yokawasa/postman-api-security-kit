# Troubleshooting

[User Guide](README.md) · [Japanese](../ja/user-guide/troubleshooting.md)

| Symptom | Likely cause | Next step |
| --- | --- | --- |
| Collection contains `"item": []` | The profile is unapproved or its fixture metadata is incomplete | Inspect `coverage-manifest.json` and `unmet_requirements`; use the local demo for a generated example |
| `blocked` status | Target authorization, actor/resource fixture verification or policy review is missing | Complete the appropriate Security Profile review; do not set flags blindly |
| `unsupported` status | The scenario is cataloged but does not have a generator template | Check `supported_test_ids` (currently AUTHZ-OBJ-001, AUTHZ-OBJ-004, AUTHZ-TENANT-001, AUTHZ-TENANT-003, AUTHZ-PROP-005, AUTHZ-PROP-006 and AUTHZ-FUNC-008) |
| Output directory already exists | Generator refuses to overwrite existing reports | Choose a new output directory |
| Demo preparation says server unavailable | Local demo is not running or port differs | Start `python examples/demo/server.py --mode secure --port 8765` in another terminal |
| Demo preparation says wrong service | Another process occupies the port | Stop it, or use `--port` consistently for server and prepare |
| Owner baseline fails | Wrong owner token/object ID, missing canary, or API response mismatch | Validate owner fixture and expected canary first |
| Non-owner returns 401 | Token is missing/invalid; BOLA was not actually tested | Use a valid non-owner credential, then retest |
| Postman test fails in vulnerable mode | Expected seeded BOLA vulnerability | Check second response for 200 and leaked canary |
| `postman: command not found` | Postman CLI not installed or not on PATH | Follow Postman CLI installation guidance |
| Generic profile generator produces no runnable tests | It deliberately cannot infer authorization intent | Follow [Security Profile](security-profile.md) and inspect the manifest |

All demo networking must stay on `127.0.0.1`; never expose the intentional vulnerability to public networks.
