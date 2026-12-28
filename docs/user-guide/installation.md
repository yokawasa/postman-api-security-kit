# Set up the toolkit

[User Guide](README.md) · [Japanese](../ja/user-guide/installation.md)

Use Terminal on macOS or a Bash shell on Linux. You need Git and Python 3.12 or later. No Postman account or API key is needed for the offline steps.

## 1. Get the files

If you already have a checkout, open its root directory, where `requirements-dev.txt` lives. Otherwise run

```bash
git clone https://github.com/yokawasa/postman-api-security-kit.git
cd postman-api-security-kit
```

## Set up and check with one command

In a trusted checkout, use this shortcut instead of manual step 2. Installation may contact the package index. It reuses an existing `.venv` and may update its dependencies. If absent, it looks for Python 3.12 or later to create it.

```bash
python3 scripts/quickstart.py --install
```

For subsequent offline checks without installing anything, run

```bash
python3 scripts/quickstart.py
```

After `Offline checks passed`, run `source .venv/bin/activate` and continue to step 3. The checks cover dependencies, Skill layout, drafts, synthetic reads and reports. They do not contact a target API or evaluate agent responses. If a check fails, verify Python and dependencies below. The shortcut never recreates an existing virtual environment.

## 2. Install dependencies once

Check the first line below before proceeding. If the version is older than 3.12, select a newer interpreter for the first two commands. Skip the creation step if you already have a suitable `.venv`.

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
```

Expect `No broken requirements found.` Installing dependencies needs access to the package index. For each new terminal, return to the checkout and activate the environment.

```bash
source .venv/bin/activate
```

## 3. Check the sample offline

```bash
python scripts/skill_workflow.py inspect --spec examples/openapi/orders.yaml
```

Look for `"supported": true`, `GET` and `/orders/{orderId}`. The sample has a candidate operation. `"execution": "not_authorized"` is expected. If Python cannot import `yaml`, check that `python -m pip --version` points inside `.venv` and repeat step 2.

## Choose the next step

- [Try the localhost demo](getting-started.md). The server needs a free local port. Install and configure [Postman CLI](https://learning.postman.com/docs/postman-cli/postman-cli-overview/) separately for Collection execution.
- [Use an AI agent](using-ai-agents.md) with an installed, signed-in Claude Code or Codex client.
- [Inspect your own OpenAPI file](your-openapi.md) locally without a model or an API connection.

Run `deactivate` when finished. See [Troubleshooting](troubleshooting.md) for common errors.
