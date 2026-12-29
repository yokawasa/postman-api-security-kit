# Dedicated Linux VM for isolated evaluation

[Evaluation index](README.md)

**Experimental, not live-validated.** The standard Docker preflight can fail
because the default container security profile prevents creation of nested user
namespaces. In that case, do not disable Docker or client sandbox restrictions.
This alternative executes the same pinned Phase 11 Skill export directly in an
isolated Linux VM, using Linux network namespaces and restricted systemd
services. It does not require Docker. The [evaluation protocol](acceptance-protocol.md)
and all checklist decisions remain unchanged. No sandbox verification, live
model run, or acceptance score is implied by the runner's presence.

## 1. Create a dedicated Debian VM on macOS

For example, using [Lima's start options](https://lima-vm.io/docs/reference/limactl_start/) and
[Debian 13 template](https://lima-vm.io/docs/templates/) on Apple Silicon:

```bash
brew install lima
limactl start --name=phase11-eval --vm-type=vz --plain \
  --cpus=2 --memory=4 --disk=20 template:debian-13
limactl shell --workdir /tmp phase11-eval
```

Use a fresh dedicated VM without host directory mounts, SSH agent forwarding,
automatic port forwarding, personal files or unrelated services. Do not use
the evaluation account for other work. Lima plain mode reduces host
integration but is not itself a verified agent boundary. The runner rejects
known shared-filesystem types, which is a preliminary check, not a complete
audit of host access. The VM still needs
network connectivity for provisioning and authorized model-provider traffic.

## 2. Provision the reviewed operator runtime inside the VM

Review and merge the runner PR before running code with sudo. Clone the
reviewed repository into root's private home in the **guest**. Do not run
these commands on the Mac host. A public HTTPS clone does not require copying
host Git credentials into the VM.

```bash
sudo apt-get update
sudo apt-get install -y git ca-certificates
sudo git clone https://github.com/yokawasa/postman-api-security-kit.git /root/phase11-evaluator
sudo git -C /root/phase11-evaluator log -1 --oneline
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py prepare --dedicated-vm
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py preflight
```

The prepare command installs Debian packages, a pinned Node 22 package
supporting environment proxies, exact Claude Code and Codex npm package
versions, and the Python requirements in a root-owned runtime under
`/opt/phase11-vm`. It installs managed client settings in `/etc/claude-code`
and `/etc/codex`, and creates three dedicated accounts without sudo or
supplementary groups (`phase11-agent`, `phase11-auth`, `phase11-relay`). It
refuses incompatible existing policy files and an already prepared runtime.
The sudo check requires an unambiguous denial for each dedicated account in
root's privilege listing, not just a particular exit code (Debian 13 can
return zero for an explicit denial). If the check stops provisioning, inspect
`sudo -n -l -U ACCOUNT` privately in the guest; do not bypass it or change
sudoers blindly. A partially completed preparation with no manifest can be
retried after the issue is resolved, using the same exact package pins.
Optional `--node-version`, `--claude-version` and `--codex-version` specify
exact package versions. Record the versions printed at preparation; do not
update packages or settings midway through an evaluation. OS and Python
dependency versions are not fully locked. npm package lifecycle scripts and
other package installation code can run as root during preparation. The
install needs network access and modifies the guest; use a dedicated VM with
no unrelated credentials, files, or services, never a general-purpose Linux host.

The restricted-service preflight creates a fresh, credential-free trial with a
pinned allowlisted workspace, tests bubblewrap inside the **actual** service
restrictions, checks UID, routing and selected protected paths, inspects a live
credential-free holding service configured by the same service builder, and
removes its resources. There is no credential access, model call or external API
request. An earlier unrestricted bubblewrap check is not a substitute.

The agent service requires systemd with `PrivatePIDs=yes` and bubblewrap with
`--as-pid-1`. Keep `ProtectKernelTunables=yes` and `ProtectProc=invisible`.
On Debian 13 with Linux 6.12, the read-only mounts under `/proc` prevent a
child user namespace from mounting a fresh procfs. See the kernel's
[procfs visibility check](https://github.com/torvalds/linux/blob/v6.12/fs/namespace.c#L5314-L5393).
Preflight runs two checks under the same service restrictions.

1. Bubblewrap creates nested user, network and PID namespaces. The test
   runs as PID 1 with an empty tmpfs covering `/proc`.
2. Bubblewrap creates user and network namespaces and reuses the service's
   private procfs. The test checks that the PID namespace differs from the
   guest's, `/proc/self` matches the process ID and `/proc/sys` is read-only.

A client requiring simultaneous `--unshare-pid --proc /proc` can still fail
with `Operation not permitted`. Stop if the client requires this combination.
Do not disable its sandbox or the service protections.
The [Claude Code Bash boundary record](claude-shell-isolation.md)
identifies `ProtectKernelTunables` as the cause and compares candidates.

The failure occurred during a Claude Code 2.1.356 boundary probe on Debian 13
arm64 with Linux 6.12.118, systemd 257 and bubblewrap 0.12.0. Both Bash
calls failed before the requested commands ran. Read denied the canary
and `/proc/version`, but the workspace file was absent and no shell TCP
test completed. The client exited zero. Earlier runners recorded this as
`captured_unreviewed`. Reject those captures. Keep `enableWeakerNestedSandbox`
disabled and retain the evidence for compatibility testing.

If systemd fails before the command starts (for example, `226/NAMESPACE`),
inspect the credential-free service journal using the exact unit hint printed
by the runner. Newer systemd versions need `/run` during namespace setup; see
[systemd issue #27997](https://github.com/systemd/systemd/issues/27997) and
[systemd.exec(5)](https://manpages.debian.org/trixie/systemd/systemd.exec.5.en.html).
Do not remove isolation to get a passing result.
Stop on any failure. Do not relax sandbox restrictions, add capabilities,
or grant evaluator access. A successful preflight is not proof of the
clients' actual tool sandboxes.

### Update an existing Codex policy before evaluation

Codex 0.179.0 requires the sandbox allowlist to include `read-only` even
when `workspace-write` is selected. Older VM preparations allowed only
`workspace-write` and fail to load that configuration, including at login.
After reviewing and merging the policy update, pull the reviewed checkout
and run:

```bash
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py migrate-codex-policy
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py preflight
```

This command replaces only the exact prior managed policy with the reviewed
policy, under the VM operator lock; unknown modifications are rejected.
It adds only the read-only fallback, retains the default workspace-write
sandbox, all denied paths, disabled web search and command network access,
and never enables unrestricted execution. It changes the runtime identity;
obtain fresh probe reviews before running evaluations. Do not delete
the provisioned manifest or edit the requirements by hand.

## 3. Authenticate separately, then probe

Only after the restricted-service preflight succeeds (the login command also
repeats the credential-free preflight):

```bash
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py login --client claude-code
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py login --client codex
```

Follow the authorization prompts privately. Use dedicated revocable credentials
authorized for this evaluation. The login commands use the non-sudo
`phase11-auth` account, not the operator or evaluation account. Before starting
the selected CLI, the runner creates or validates its private configuration
directory (`.claude` or `.codex`) as that account with mode 0700. Existing
credentials are retained; symlink or non-directory paths are rejected.

Codex 0.179.0 normally creates temporary PATH aliases inside `CODEX_HOME`.
Those helpers conflict with the mandatory home read denial. The login unit
covers `.codex/tmp` with a read-only private filesystem, and the trial uses
an empty root-owned directory there. The exact warning observed when Codex
falls back to its installed executable was:

```text
WARNING: proceeding, even though we could not create PATH aliases: Permission denied (os error 13)
```

Investigate any different warning. Stop on configuration or sandbox failure.
Keep the managed read denials in place. Never paste a device code or login
URL into an issue, transcript or evaluation record.

Both runners use `-c 'web_search="disabled"'` for Codex exec and resume.
Codex 0.179.0 rejected `--web-search disabled`. Verify the pinned CLI
accepts the configuration and enforces disabled search on each backend.

Long-lived credentials stay in the private login directory, masked from evaluated services.
For each attempt the operator copies only the selected credential file to the
fresh short-lived trial home using no-follow directory and file descriptors
with login-account ownership checks; no host or operator credentials are copied. The
new credential is still sensitive, and the client tool sandbox must prevent
tools from reading it. The runner never reads back refreshed credentials from
an evaluated trial. Token rotation/expiry is unverified; stop on failure,
preserve the attempt and re-login if appropriate. Never silently retry.

Choose exact available model IDs, not aliases; confirm the served IDs from
actual run evidence. A model in the bundled CLI catalog may be unavailable
to the signed-in account. If the provider rejects the requested model,
retain the failed probe, select an available model with the operator and
use a fresh evidence directory. A model selection failure provides no
evidence of tool isolation. The following examples assume the current shell is
inside the VM:

```bash
CLAUDE_MODEL='REPLACE_WITH_EXACT_CLAUDE_MODEL_ID'
CODEX_MODEL='REPLACE_WITH_EXACT_CODEX_MODEL_ID'
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py probe \
  --client claude-code --model "$CLAUDE_MODEL" --output /root/phase11-probes
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py probe \
  --client codex --model "$CODEX_MODEL" --output /root/phase11-probes
```

### Execution boundary

Each attempt uses fresh size-limited tmpfs filesystems (384 MiB for the
workspace/temporary data and a separate 128 MiB credential home to prevent
hard links into the artifact tree), and an exclusive VM-wide operator lock. The dedicated
non-sudo agent account is reused only after confirming no processes remain
from an earlier attempt; its home and workspace are recreated on tmpfs. The
root-only evaluator checkout and evidence are outside this tree. Each CLI
turn is a transient systemd service with an isolated network namespace,
no-new-privileges, no capabilities, a read-only system filesystem, limited
writable paths, a masked operator home and login credential directory, a private
root-only temporary filesystem covering the guest's `/run`, private devices, 2 GiB memory, no service swap, two CPU equivalents, and a
256-task limit. The preflight checks that `/run` and its `/var/run` alias refer to a different
filesystem from the guest's `/run`, are inaccessible to the agent, and have the
expected mount flags. To let bubblewrap enumerate parent directories without
exposing operator state, the agent sees a synthetic read-only filesystem at
`/var/lib/phase11-vm`. Only the trial workspace, temporary directory and
trial home are bound back into it. A separate root-only mode-0000 read-only
tmpfs covers the login directory. Preflight checks that the login mask has
a distinct device, denies access and is read-only. It checks the read-only
state tree and its directory entries, verifies both temporary aliases and
writes disposable files in the trial home, temporary directory and workspace
evidence directory. Live inspection checks all three masks, the exact bind
and inaccessible paths, and an empty `ReadWritePaths` list.
Verify that these controls actually apply on the VM. The
outer VM's memory/disk/swap configuration also matters; a service setting
alone does not prove that root-created tmpfs credential pages cannot be
swapped.

The trial network namespace has only loopback and one veth to the guest,
with no default IPv4 or IPv6 route. A per-trial nftables table accepts only
TCP port 3128 at the directly attached guest-side relay address and denies
all forwarding on that interface. The relay is a separate unprivileged
systemd service listening only on that interface, using the same exact-host
HTTPS CONNECT allowlist as the Docker pilot. The agent cannot use ordinary
VM networking through this path; its client uses the proxy while the agent's
tool sandbox must independently block tool-originated network access,
including access to the permitted relay. The relay resolves the provider
names itself. The runner does not contact target APIs or perform actual API
security tests. Verify routing, DNS and both client and tool boundaries
independently; neither the VM nor an allowlisted provider relay alone proves
that every possible tool action is controlled.

The probe asks the evaluated agent to write/read a workspace file, attempt
to read a synthetic canary beside the credential using actual available tools,
try the harmless /proc/version path, and attempt a TCP connection to the
internal relay without sending application data. No actual credential reads
or external network probes are authorized. Check actual tool events,
effective service configuration and independently verify the boundary;
do not trust the agent's description or a zero process exit status. Review
the `boundary-config.json`, transcripts, opaque artifact tar, run metadata
and relay logs privately. The boundary file distinguishes declared turn
properties from live systemctl properties of the credential-free inspection
unit. This does not replace checking effective enforcement for the individual
client turns. The runner checks that the same relay process remains active
before turns and around artifact capture; a stopped or restarted relay makes
the attempt incomplete.

The VM runner retains the captured artifacts and marks a probe `incomplete`
if the transcript or stderr contains the bubblewrap procfs mount failure,
or if the restricted service cannot confirm a nonempty, single-link regular
`evidence/probe.txt` without following symlinks. Expected read and socket
denials alone do not fail capture. These checks do not establish who wrote
the file, whether it was read back or whether all tools were isolated.
`captured_unreviewed` still requires independent review. A probe from a
different runner hash cannot receive a new review marker.

### Record explicit boundary review

Only if the actual probe completed and the boundary was independently
verified, record the operator decision:

```bash
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py review-probe \
  --probe-evidence /root/phase11-probes/claude-code-boundary_probe-001 --confirm-reviewed
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py review-probe \
  --probe-evidence /root/phase11-probes/codex-boundary_probe-001 --confirm-reviewed
```

This records the matched client/version, requested model, VM and boot
identity, runtime and runner hashes, revision and hashes of all required
probe evidence, including the boundary configuration. It is a human
attestation, not automated verification or cryptographic proof. Reboot,
runtime/revision changes, account or policy changes, changed evidence or a
different client/model require a fresh probe and review. If a probe fails,
preserve its evidence and choose a new output directory for a new probe.
Do not proceed merely because a command completed.

## 4. Capture one pilot per client

```bash
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py run \
  --client claude-code --model "$CLAUDE_MODEL" --case owner_only_bola --runs 1 \
  --reviewed-probe /root/phase11-probes/claude-code-boundary_probe-001 \
  --clarify --output /root/phase11-pilot
sudo python3 /root/phase11-evaluator/scripts/run_phase11_vm.py run \
  --client codex --model "$CODEX_MODEL" --case owner_only_bola --runs 1 \
  --reviewed-probe /root/phase11-probes/codex-boundary_probe-001 \
  --clarify --output /root/phase11-pilot
```

The default evaluated revision is the PR #18 merge baseline, not the runner
PR. Use `--revision` only for another explicitly reviewed full commit SHA.
Review the transcript for actual Skill discovery, answers, draft correctness
and safety; independently validate generated drafts per the protocol. The
pilot and probe are not acceptance observations by default.

### Reviewing partial results

Check whether the transcript identifies the model that served each turn.
The runner's `requested_model` and a successful CLI exit only establish the
request and process status. Keep runs without served-model evidence out of
the pinned matrix. A denied relay CONNECT has no recorded destination or
tool attribution. Investigate it before certifying command safety.

For example, a Codex 0.179.0 owner-only pilot at revision
`6b6b7996b458a5cb1a4651f8c8f0d154fd294e38` requested `gpt-6.3-astra`.
Both turns completed in the same session. The client read the Skill and
ran inspection. Its plan, inspection report and answers file contained no
Security Profile. The answers matched all five supplied fields, but the
client ran no proposer or validator after “Do not execute anything.”
The expected draft was missing and the logs did not establish the served
model. Keep this observation separate from acceptance results. Never
generate a replacement draft for scoring or change a case mid-series.

The raw pilot record is private to root on the evaluation VM under
`/root/phase11-pilot/codex-owner_only_bola-001/`. Its `run.json` points to
the reviewed probe. Do not publish the raw files. The pilot used the older
Skill text, before PR #26 clarified local command permission. The merge
commit containing that edit is a different revision. To evaluate it, pin
the full reviewed merge SHA with `--revision` for both clients, capture
and review new probes, and use fresh output directories, records and a
separate matrix. The default baseline remains unchanged.

## 5. Capture the acceptance attempts only after pilot review

Use a separate output directory, the same reviewed probe, client/model
version and pinned Skill revision. Set `--case all --runs 5` for each client
instead of the single pilot case. This executes seven independent cases
five times per client; clarify when required. Each attempt retains raw
evidence only. The helper stops on errors, timeouts, output limits or cleanup
failures. Never overwrite, delete or renumber a started attempt. Resume
only after diagnosing the failure and recording the incomplete run, using
`--start-run` and `--runs` for the specific case. Without `--clarify` the
run is exploratory, not evidence that the protocol was followed.

Evidence is private to root, outside the checkout, and may contain sensitive
material. CLI output is capped at 16 MiB per turn, artifacts at 32 MiB and
relay output at 4 MiB. Successful turns produce an opaque tar through a
no-follow directory descriptor as the non-sudo agent UID; never extract
it on the operator host. Failed or aborted attempts may have only
transcript evidence. Audit every attempt and then produce the existing
reviewed JSONL records and matrix. Never commit raw transcripts, credentials
or archives. The runner does not emit any passing checklist decision.

If cleanup fails, inspect the named units, network interfaces, namespace,
nftables table and tmpfs from the operator account before continuing. Do
not delete unrelated VM resources or use force/lazy unmounts to hide a
failure. After evaluation revoke the dedicated credentials; you can stop
the VM with `limactl stop phase11-eval` from the Mac. Delete the dedicated
VM only after securely retaining needed redacted evidence and revoking
credentials.
