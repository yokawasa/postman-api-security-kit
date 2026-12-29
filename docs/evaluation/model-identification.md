# Identify the model that served a response

[Evaluation index](README.md)

Keep all turn files private. For each successful turn of the same session,
compare the requested model with response metadata before proceeding.
Use a fresh evidence reference per session. Keep an index from that opaque
reference to all turn records, raw digests, the session and the human review.
Reconcile the turns against the original logs. A digest alone does not
authenticate the provider, prove isolation or establish a backend snapshot.

## Claude Code 2.1.356

The [Claude SDK message reference](https://code.claude.com/docs/en/agent-sdk/typescript#sdkassistantmessage)
describes the assistant message returned by the API. The extractor checks every
assistant message's model, a consistent session, a successful terminal result
and a single matching modelUsage entry. It rejects fallback, synthetic and
ambiguous responses. Initialization settings alone are insufficient.

Run in the private operator environment for each turn. Use a fresh output file
and retain the original even if the command fails.

```bash
umask 077
set -C
python3 scripts/phase11_model_evidence.py --client claude-code --model "$MODEL" \
  < "$TURN_JSONL" > "$NEW_MODEL_RECORD"
```

Exit 2 means unavailable. Discard any empty derived file. For a resumed turn
verify the session against the first turn separately. Nothing here authorizes
collection. Do not export session IDs, prompts, account information or raw logs.

## Codex CLI 0.179.0

The pinned [non-interactive JSON stream](https://developers.openai.com/codex/noninteractive/)
provides thread, item and turn events. The observed completion events carry
usage without a response model ID. The extractor deliberately returns 2 for
Codex. Neither the requested model, local session configuration, model catalog
nor the absence of a reroute event proves which model served the response.
Do not count track B until an independently reviewed source links every
response to an exact model ID. Keep the same isolation and provider-only
network controls. Never log request headers or inspect credentials.
