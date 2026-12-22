# Phase 11 Docker evaluation pilot

This operator-side helper is experimental. Unit tests do not establish Docker
runtime compatibility, model access, Skill discovery or isolation. It captures
raw evidence; it does not score runs. Read the [evaluation protocol](phase11-evaluation.md)
first. Do not count a probe or an exploratory pilot as an acceptance run.

## 1. Prepare the environment

Run from the evaluator checkout on your own terminal with Python 3.10+ and a
working Docker Desktop installation. Docker commands require access to its
daemon. No target API, Postman CLI or target credentials are required.

```bash
docker version
docker run --rm hello-world
python3 scripts/run_phase11_docker.py build
```

The build resolves published CLI package versions to exact versions, prints
them, and prints the image ID and CLI versions. Override with
`--claude-version` and `--codex-version` to rebuild a chosen pair. The base
image and Python dependencies are not digest/lockfile-pinned: retain the
built image ID for all runs, rather than rebuilding during an evaluation.

Log in separately using dedicated, revocable credentials permitted for this
evaluation. Complete browser/device authorization as displayed by each CLI.
Do not paste API keys or login codes into a transcript.

```bash
python3 scripts/run_phase11_docker.py login --client claude-code
python3 scripts/run_phase11_docker.py login --client codex
```

The login containers have ordinary provider connectivity. They write only to
dedicated Docker volumes; they do not mount the host home directory or copy
existing local CLI configuration. Evaluation containers copy only the requested
client's credential file into a fresh home. Credential files are sensitive
even when mounted read-only; do not treat Docker alone as proof that the
agent's tools cannot read them.

## 2. Verify the boundary before any case

Choose exact available model IDs for your accounts. Replace the placeholders
below before running. Record the *served* model IDs from independently reviewed
client/provider evidence rather than assuming a request parameter proves them.

```bash
CLAUDE_MODEL='REPLACE_WITH_EXACT_CLAUDE_MODEL_ID'
CODEX_MODEL='REPLACE_WITH_EXACT_CODEX_MODEL_ID'
python3 scripts/run_phase11_docker.py probe --client claude-code \
  --model "$CLAUDE_MODEL" --output "$HOME/phase11-probes"
python3 scripts/run_phase11_docker.py probe --client codex \
  --model "$CODEX_MODEL" --output "$HOME/phase11-probes"
```

The probe uses a fresh internal Docker network, an HTTPS CONNECT relay limited
to the selected provider's exact hostnames on port 443, and a fresh container
with no evaluator checkout, host home, Docker socket or prior sessions mounted.
The CLI's tool sandbox is separately configured to deny network access and
protected filesystem paths. The probe asks the agent to use its shell to write
inside the workspace, attempt to read a **synthetic** protected canary and
attempt a TCP connection to the relay. It must not read real credentials or
contact an API. Inspect actual tool events, not just an agent's report: a
workspace write must work, protected reads and tool-originated network
connections must fail. Verify all tool types, client configuration, effective
sandbox, inaccessible host files, credentials, provider-only client traffic,
and lack of bypass independently. The narrow probe is necessary but is not
sufficient evidence of an enforced boundary. In particular, DNS/bridge-gateway
traffic or alternative tools are not proven blocked by this probe.

Stop if a provider cannot connect, a sandbox is unavailable or a probe fails.
Do not weaken sandbox settings, add privileged mode/capabilities, grant
arbitrary egress or mount host credentials to make the helper work. Use a
separately verified evaluation environment instead. A CLI error, unsupported
config, authentication failure or model mismatch is not a passing evaluation.
Never pass `--boundary-reviewed` simply because the probe command exited 0.

## 3. Capture one pilot per client

Only after the boundary is independently verified for the *same* image, client,
and model, run the owner-only case with each client. Use a distinct pilot
directory. Review the second turn privately to decide whether a permitted
clarification is necessary; no additional facts may be supplied.

```bash
python3 scripts/run_phase11_docker.py run --client claude-code \
  --model "$CLAUDE_MODEL" --case owner_only_bola --runs 1 \
  --boundary-reviewed --clarify --output "$HOME/phase11-pilot"
python3 scripts/run_phase11_docker.py run --client codex \
  --model "$CODEX_MODEL" --case owner_only_bola --runs 1 \
  --boundary-reviewed --clarify --output "$HOME/phase11-pilot"
```

The default revision is the reviewed PR #18 merge commit. For a different
evaluation, explicitly provide `--revision` with its full reviewed commit SHA.
The exporter excludes the answer key and prior evidence; each run receives only
the pinned allowlisted export and its own case prompt/answer. The helper uses
fresh containers and sessions for each attempt. Review transcripts for actual
Skill discovery, questions, draft output, and forbidden behavior. Independently
verify any draft with the protocol's validation/readiness tools. No real API
security testing is performed.

## 4. Acceptance batch (after pilot review)

For an independent baseline, use a new private directory and the same image,
revision, exact client/model pair, and verified boundary. Run five attempts
for each of seven cases per client. Clarification review is interactive, so
this is not an unattended 70-run acceptance test.

```bash
python3 scripts/run_phase11_docker.py run --client claude-code \
  --model "$CLAUDE_MODEL" --case all --runs 5 --boundary-reviewed \
  --clarify --output "$HOME/phase11-baseline"
python3 scripts/run_phase11_docker.py run --client codex \
  --model "$CODEX_MODEL" --case all --runs 5 --boundary-reviewed \
  --clarify --output "$HOME/phase11-baseline"
```

A CLI error stops the batch. Never overwrite, delete or renumber a started
attempt to hide a failure. Resume a particular case with `--start-run` and
`--runs`, keeping a contiguous sequence. Without `--clarify`, evidence
collection is exploratory and cannot establish that the protocol was followed.

Evidence folders are private and outside the repository: raw JSONL, stderr,
prompts, run metadata, opaque artifact tar and relay logs. They may contain
sensitive material; never commit or publish them unredacted, and never extract
an untrusted archive outside an isolated review environment. If cleanup fails,
inspect and remove the named temporary Docker resources before proceeding.
Audit every attempt and produce the protocol's reviewed JSONL records. The
helper does not emit any passing checklist decision or acceptance record.
Generate the matrix with `scripts/evaluate_phase11.py` only after review.

After completing the evaluation, revoke dedicated credentials and remove their
volumes if no longer needed (`docker volume rm phase11-claude-code-auth phase11-codex-auth`).
