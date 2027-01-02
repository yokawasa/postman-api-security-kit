# DX-1 checkout CLI and first-use baseline

[DX-1](https://github.com/yokawasa/postman-api-security-kit/issues/81) introduces two read-only commands. See [installation](../user-guide/installation.md) for the sample. The Python package index already lists an unrelated name match (`pask` 0.0.1). Keep `scripts/pask.py` local to the checkout and revisit distribution naming in DX-10.

| Task | Proposed vocabulary | Availability |
| --- | --- | --- |
| Set up and resume | `init`, `status` | Planned project state in DX-2. Dependency setup stays in quickstart. |
| Inspect a spec | `inspect` | Available. Guided reads only. |
| Assess a spec or draft | `readiness` | Available. Optional profile. |
| Draft and review policy | `draft`, `review` | Planned. Both drafting paths share review. |
| Generate tests | `generate` | Planned |
| Execute with separate permission | `run` | Planned |
| Read evidence | `report` | Planned |
| Review changes | `diff` | Planned |

The JSON reports preserve the corresponding skill_workflow fields. Inspection adds `next_steps`. Check `supported` for guided scope and `profile.counts` for binding status when a profile is supplied. A ready binding grants no execution rights. Errors include `error`, `message` and `next_steps` with `--json`.

## First useful result

One automated run on macOS arm64 from a clean export of 0f12d74 with the DX-1 CLI and quickstart changes, no virtual environment and pip caching disabled. Git, Python and the checkout were already available. Setup used the package index. Help and inspection ran locally.

| Command | Wall time (seconds) |
| --- | ---: |
| `python3 scripts/quickstart.py --install` | 16.457 |
| `.venv/bin/python scripts/pask.py --help` | 0.026 |
| `.venv/bin/python scripts/pask.py inspect --spec examples/openapi/orders.yaml` | 0.145 |

Three commands, 16.628 seconds of process time to a single order read with an open access question. Direct interpreter paths avoid a separate activation command. This excludes checkout, prerequisite installation, reading, typing and policy review. It does not establish the human five-minute target.

Follow the [DevEx First pilot plan](https://github.com/yokawasa/postman-api-security-kit/issues/80) and [external pilot protocol](external-pilot.md). Start with synthetic data, compare each team's usual method and measure unaided first use, a policy change and fresh-reviewer handoff. Count actual manual commands and record setup, human effort and missed targets separately. Keep participant records private.
