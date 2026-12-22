ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ARG CLAUDE_VERSION
ARG CODEX_VERSION
RUN test -n "$CLAUDE_VERSION" && test -n "$CODEX_VERSION" \
 && node --use-env-proxy --version \
 && apt-get update && apt-get install -y --no-install-recommends ca-certificates python3 python3-venv git bubblewrap socat \
 && rm -rf /var/lib/apt/lists/* \
 && npm install -g "@anthropic-ai/claude-code@$CLAUDE_VERSION" "@openai/codex@$CODEX_VERSION" \
 && python3 -m venv /opt/eval-python
COPY requirements-dev.txt /opt/phase11/requirements-dev.txt
RUN /opt/eval-python/bin/pip install --no-cache-dir -r /opt/phase11/requirements-dev.txt \
 && mkdir -p /workspace /auth /etc/claude-code /etc/codex /home/node/.claude /home/node/.codex \
 && chown -R node:node /workspace /auth /home/node/.claude /home/node/.codex
COPY claude-managed.json /etc/claude-code/managed-settings.json
COPY codex-requirements.toml /etc/codex/requirements.toml
COPY codex-config.toml /etc/codex/config.toml
COPY egress.py /opt/phase11/egress.py
ENV PATH="/opt/eval-python/bin:$PATH" HOME=/home/node
USER node
WORKDIR /workspace
CMD ["sleep", "infinity"]
