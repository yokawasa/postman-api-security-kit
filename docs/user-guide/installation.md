# Installation and Requirements

Use Python 3.12+ from the project root:

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

This installs development-time YAML and JSON Schema libraries. The generator runs offline and requires no Postman account to **generate** Collections. To execute Postman Collections, install and configure [Postman CLI](https://learning.postman.com/docs/postman-cli/postman-cli-overview/) separately.

The loopback demo requires a local TCP port and uses only the Python standard library for its server. No Docker, cloud account, database, or external API key is necessary.

See [Getting Started](getting-started.md) for the first complete exercise. For real APIs, use [Security Profile](security-profile.md); the demo credentials and flags must never be reused.
