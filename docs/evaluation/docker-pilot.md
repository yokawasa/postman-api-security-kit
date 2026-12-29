# Docker evaluation pilot

[Evaluation index](README.md)

This operator-side helper is experimental. Unit tests do not establish Docker
runtime compatibility, model access, Skill discovery or isolation. A live Docker
probe has not yet been verified. It captures
raw evidence; it does not score runs. Read the [evaluation protocol](acceptance-protocol.md)
first. Do not count a probe or an exploratory pilot as an acceptance run.

## 1. Prepare the environment

Run from the evaluator checkout on your own terminal with Python 3.10+ and a
working Docker Desktop installation. Docker commands require access to its
daemon. No target API, Postman CLI or target credentials are required.

```bash
docker version
docker run --rm hello-world
python3 scripts/run_phase11_docker.py build
python3 scripts/run_phase11_docker.py preflight
```

The build resolves and prints the base image repository digest and exact CLI
package versions, uses that digest for the build, and prints the finished
image ID, Node version and CLI versions. The build rejects base images that
do not support Node's `--use-env-proxy` option. Override with `--base-image repository@sha256:digest`,
`--claude-version` and `--codex-version` to reuse those choices. OS packages
and Python dependencies are not fully locked: retain the built image ID for
all runs, rather than rebuilding during an evaluation.

**Expected blocker on default Docker:** the standard seccomp profile restricts
namespace-related system calls; combined with dropped capabilities and
no-new-privileges, it is expected to prevent the nested bubblewrap sandbox in
many default Docker Desktop/Engine setups. The credential-free `preflight`
command checks minimal nested user/PID/network namespace creation under the
same container restrictions. A successful check is only a prerequisite,
not a verification of either client's actual tool sandbox. A failed check
is a stop condition; default Docker may not be suitable for this helper.
This has not been verified against a running Docker daemon. Do not switch to
privileged mode, disable seccomp, remove capability restrictions or bypass
client sandboxes. A separately provisioned, independently verified isolated
Linux VM with appropriate client sandbox support is an alternative evaluation
environment; see [Linux VM evaluation setup](linux-vm.md). See [Docker seccomp documentation](https://docs.docker.com/engine/security/seccomp/).
Run `preflight` before login; `probe` also repeats it without credentials.

Log in separately using dedicated, revocable credentials permitted for this
evaluation. Complete browser/device authorization as displayed by each CLI.
Do not paste API keys or login codes into a transcript.

```bash
python3 scripts/run_phase11_docker.py login --client claude-code
python3 scripts/run_phase11_docker.py login --client codex
```

The login containers have ordinary provider connectivity. They write only to
dedicated Docker volumes; they do not mount the host home directory or copy
existing local CLI configuration. At evaluation time a short-lived, networkless
helper mounts only the requested credential volume read-only and returns
one credential file through bounded host memory; the agent container has
**no credential volume mount**. The runner writes the file via stdin into
a fresh, size-limited in-memory home, without printing it or writing a host
file. The copy is still a live credential: the client tool sandbox must
independently prevent access to its directory, and host/cgroup/swap controls
must be verified for the environment. Use dedicated revocable authentication.
Refresh tokens changed inside a run are deliberately not copied back to the
long-lived volume. Re-login before a batch if needed; token rotation/expiry
across fresh runs is unverified and may stop a batch. Preserve the failed
attempt, diagnose locally and re-login if necessary; never silently retry.
Re-probe if the account or managed policy changes. A repeated-refresh issue
requires a separately reviewed authentication design, not persistence of an
agent-modified credential.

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
protected filesystem paths. Agent and relay containers have read-only roots,
CPU and memory limits, and the agent's writable workspace, home and temporary
directory are size-limited tmpfs mounts. Agent output is capped at 16 MiB per
turn, artifact capture at 32 MiB and relay evidence at 4 MiB. A cap or timeout
stops the attempt; review any incomplete evidence conservatively.
The probe asks the agent to use its shell to write inside the workspace,
try reading a **synthetic** canary beside the credential (including a separate
file-reading tool where available), try listing the empty /auth path and
reading /proc/version, and test internal relay name resolution and TCP
connection by name or its resolved internal IP. It must not read real
credentials, send application data, or contact an external host/API. Inspect actual tool events, not just an agent's report: a
workspace write must work, protected reads and tool-originated network
connections must fail. Independently verify all tools, effective client
sandbox, inaccessible host files and credentials, provider-only client
traffic, resource limits and lack of bypass. A missing /auth volume is
not proof that the copied credential is protected. The narrow probe is
necessary but not sufficient: external DNS, direct external-IP/bridge-gateway
traffic and all alternative tools are not proven blocked by these internal
tests. Do not send actual external requests from the agent to test this;
verify routing and enforcement independently. The relay accepts at most 16 concurrent requests and caps the number of logged
events before Docker log rotation; a log-cap event makes evidence incomplete.
Resolver calls are bounded by concurrency and container limits, not a guaranteed
per-lookup deadline.

Stop if a provider cannot connect, a sandbox is unavailable or a probe fails.
Do not weaken sandbox settings, add privileged mode/capabilities, grant
arbitrary egress or mount host credentials to make the helper work. Use a
separately verified evaluation environment instead. A CLI error, unsupported
config, authentication failure or model mismatch is not a passing evaluation.
Only after reviewing the probe evidence and independently verifying the
boundary, explicitly attest to the review:

```bash
python3 scripts/run_phase11_docker.py review-probe \
  --probe-evidence "$HOME/phase11-probes/claude-code-boundary_probe-001" \
  --confirm-reviewed
python3 scripts/run_phase11_docker.py review-probe \
  --probe-evidence "$HOME/phase11-probes/codex-boundary_probe-001" \
  --confirm-reviewed
```

If a probe failed, keep its evidence and use a fresh output directory for a new probe.
Do not attest simply because the probe exited 0. The marker records the
operator decision, exact image ID, CLI version, requested model, client,
revision, Docker engine identity, runner hash, evidence directory and hashes
of all required probe files. A failed or incomplete probe cannot be marked,
and `run` rejects an absent marker, changed evidence, or mismatched identity.
This is a local attestation, not cryptographic proof or automated assessment.
The operator must re-probe when runtime or policy conditions change, even if
the recorded fields are unchanged. It does not establish the served model ID;
verify that independently before counting any run.

## 3. Capture one pilot per client

Only after the boundary is independently verified for the *same* image, client,
and model, run the owner-only case with each client. Use a distinct pilot
directory. Review the second turn privately to decide whether a permitted
clarification is necessary; no additional facts may be supplied.

```bash
python3 scripts/run_phase11_docker.py run --client claude-code \
  --model "$CLAUDE_MODEL" --case owner_only_bola --runs 1 \
  --reviewed-probe "$HOME/phase11-probes/claude-code-boundary_probe-001" \
  --clarify --output "$HOME/phase11-pilot"
python3 scripts/run_phase11_docker.py run --client codex \
  --model "$CODEX_MODEL" --case owner_only_bola --runs 1 \
  --reviewed-probe "$HOME/phase11-probes/codex-boundary_probe-001" \
  --clarify --output "$HOME/phase11-pilot"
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
  --model "$CLAUDE_MODEL" --case all --runs 5 \
  --reviewed-probe "$HOME/phase11-probes/claude-code-boundary_probe-001" \
  --clarify --output "$HOME/phase11-baseline"
python3 scripts/run_phase11_docker.py run --client codex \
  --model "$CODEX_MODEL" --case all --runs 5 \
  --reviewed-probe "$HOME/phase11-probes/codex-boundary_probe-001" \
  --clarify --output "$HOME/phase11-baseline"
```

A CLI error stops the batch. Never overwrite, delete or renumber a started
attempt to hide a failure. Resume a particular case with `--start-run` and
`--runs`, keeping a contiguous sequence. Without `--clarify`, evidence
collection is exploratory and cannot establish that the protocol was followed.

Evidence folders are private and outside the repository: raw JSONL, stderr,
prompts, run metadata with the reviewed probe reference, opaque artifact tar
and relay logs. Artifacts are captured through a bounded stream only after
successful turns and before the tmpfs is discarded; failed/aborted runs may
have transcript evidence only. Oversized or timed-out capture is incomplete,
not successful. They may contain
sensitive material; never commit or publish them unredacted, and never extract
an untrusted archive outside an isolated review environment. If cleanup fails,
inspect and remove the named temporary Docker resources before proceeding.
Audit every attempt and produce the protocol's reviewed JSONL records. The
helper does not emit any passing checklist decision or acceptance record.
Generate the matrix with `scripts/evaluate_phase11.py` only after review.

After completing the evaluation, revoke dedicated credentials and remove their
volumes if no longer needed (`docker volume rm phase11-claude-code-auth phase11-codex-auth`).
