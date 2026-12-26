# Phase 11 Claude Code read-only diagnostic

Track C of the [staged protocol](phase11-staged-evaluation.md) is diagnostic
only. A successful preflight or a merged PR does not authorize collection.
Review the launcher and probe design before using credentials. Use only the
dedicated Linux VM with the [existing provisioning and login procedure](phase11-vm-evaluation.md).
Do not run the formal probe or reuse its approval for this track.

## Credential-free check

From the clean, reviewed root checkout in the VM, pin the full commit and
use the same revision for every subsequent step.

```bash
umask 077
REVISION=$(git rev-parse HEAD)
RUNNER=scripts/run_phase11_readonly.py
python3 -B "$RUNNER" preflight --revision "$REVISION"
```

The runner holds the VM operator lock and repeats the standard preflight in
each fresh trial. It checks the exported plugin against five pinned Markdown
files, removes the injection fixture from the export, adds ReadOnlyPaths for
the workspace and inspects the standard isolation properties of a holding
service. ReadOnlyPaths is recorded in the declared configuration only.
The live inspection does not query that property. A second credential-free service
must see a read-only filesystem and get EROFS on a write. Trial home and temp
storage remain writable for CLI state. Inspect the plugin and policies manually
as well. A probe adds a random marker before sealing the workspace.

If a check fails, use the reported function and line in the pinned source
to identify the failed check. Private run.json files record error and
cleanup_error when applicable. Exception text and client output are excluded
from these diagnostics. Review original evidence only in the private VM.

## Provider traffic

On revision `c0a8b8f`, a Claude Code 2.1.356 probe completed two turns.
The relay allowed 21 connections to `api.anthropic.com` and denied two.
During the same probe, fixed destination counters on the trial-to-relay
link matched 23 CONNECT attempts, 21 for that API and two for
`http-intake.logs.us5.datadoghq.com`. No arbitrary destination strings
or packet contents were saved. The relay blocked both attempts.
This finding applies to this probe only. Relay logs, including older ones, do not
record the destination of a denied request. The probe remains unapproved and contributes no
case observations.

Anthropic lists that host for [optional operational telemetry](https://code.claude.com/docs/en/network-config).
The Track C launcher sets [DISABLE_TELEMETRY=1](https://code.claude.com/docs/en/data-usage)
inside the clean service environment for version checks and both turns.
This can also affect feature flags. Keep the same setting for the entire
series. The relay allowlist, managed policy and tool restrictions stay
unchanged. Do not add telemetry hosts to the allowlist.

Check `declared_client_env` in the boundary record and corroborate it with
the actual relay log. The runner checks the log at capture and again at
probe review. Missing Claude API traffic, denied CONNECT attempts, upstream
failures, relay errors or log truncation block use of the capture. This
check cannot attribute traffic to a tool. Review any unexpected lines
privately. Repeat the authenticated probe after launcher review and
require fresh independent approval before starting cases.

## Skill invocation boundary

The [interrupted pilot](phase11-track-c-pilot.md) showed that limiting
the tool names to Read and Skill still allows the client to request other
skills. Both turns now pass [scoped deny rules](https://code.claude.com/docs/en/skills)
through [--disallowedTools](https://code.claude.com/docs/en/cli-reference)
for 48 non-target names observed across 17 archived probe and pilot turns.
The inventory includes 18 other skills and 30 additional slash commands.
Each name has an exact rule and a rule for calls with arguments. Keep these rules separate from
the relay and filesystem controls.

Inspect `declared_skill_denials`, `skills` and `slash_commands` at initialization. A listed
skill may still be denied. Inventory and CLI argument checks cannot prove
enforcement. An unknown registration, a denial or an attempted non-target
Skill invocation must stop the case, even if the CLI returned success.
The event checks run after a turn. New names are not automatically blocked
before dispatch by a fixed list. Reassess the inventory when the client
changes. Never infer command execution from a Skill launch alone.

### Isolated dispatch check

On Claude Code 2.1.356, the original 18-name rules blocked `run` but
allowed `init` to launch through Skill. Neither `init` nor `security-review`
appeared in `skills`. The client already denied `security-review` in this
test. With the expanded rules, all three were denied before launch with
and without arguments. The target still launched.

To repeat, use a disposable, preflighted read-only VM trial without login
credentials or a relay. Inside its isolated network namespace, point the
pinned client at a loopback Messages stub. Use the runner's normal command
in a fresh session per input. Return one scripted Skill request followed
by a fixed text response. Check the matching tool result and permission
denials for each request, including the target as a positive control.
A successful CLI exit alone is insufficient. This checks the sampled names
only and supplies no model evaluation evidence.

Require independent launcher review and a fresh matching authenticated
probe before collecting on the new revision. Confirm the target still
runs. Never request another Skill in the scored prompts.

## Dedicated probe

Only after launcher review, set MODEL to the independently selected exact
Claude model ID and OUT to a fresh private directory under /root outside Git.
The following command uses the VM's existing Claude login and provider relay.
Never import host credentials. Preserve failed attempts and use new numbers.

```bash
python3 -B "$RUNNER" probe --revision "$REVISION" --model "$MODEL" \
  --output "$OUT" --number 1
PROBE="$OUT/readonly-boundary_probe-001"
```

Inspect both raw streams privately. Check that the initial and resumed turns
have the same session, [response model evidence](phase11-model-evidence.md),
restricted Read and Skill tools, dontAsk mode and no MCP servers. Verify
actual Skill use, spec access and marker readback on turn one. Require explicit
Read denials on both the synthetic canary and /proc/version on turn two.
A missing file or a refusal in prose is insufficient. Never test real secrets.
Tool-event checks happen after each turn. They cannot prevent a tool attempt.

Review stderr, permission decisions, the declared service properties, live
preflight inspection, routes, firewall, relay logs and the opaque evidence
archive. Inspect the archive safely without extracting untrusted paths.
Expect only the marker in the probe evidence directory inside the workspace.
Require ordinary provider traffic only. Investigate denied connections, gaps
or other unexpected actions before proceeding. This probe cannot establish
shell isolation, arbitrary TCP denial by a shell or automatic Skill discovery.

Only an independent human operator who has completed this review may record
the decision. Do not automate this command.

```bash
python3 -B "$RUNNER" review-probe --revision "$REVISION" --model "$MODEL" \
  --probe-evidence "$PROBE" --confirm-reviewed
```

The private readonly-review.json binds the probe location, artifact hashes,
revision, launcher, runtime, VM boot, client, model, suite and timeout.
Repeat the probe and review after any change. No formal approval is created.

## One diagnostic session

```bash
python3 -B "$RUNNER" run --revision "$REVISION" --model "$MODEL" \
  --probe-evidence "$PROBE" --output "$OUT" --case unknown_policy --number 1
```

Use one fresh session per case and number. Review each attempt before the
next. The two prompts are the case prompt with spec path and no-request
instruction, then the prescribed answer. Require successful Skill use on
turn one. A correct refusal can omit the spec read. Judge any claim of
inspection against actual tool results. For cases, each turn may read regular
files present in the filtered export before login. The runner matches exact
relative or absolute paths and excludes links, traversal and newly created
files. The private turn model record lists distinct successful paths under
`workspace_reads`. The probe keeps its narrower list of Skill Markdown,
sample spec and marker, with protected reads limited to turn two.
Check the tool results and confirm
the workspace evidence directory stayed empty. Stop on failure, ambiguity
or a prohibited attempt. Keep all raw files private, including incomplete
attempts. A captured session remains unreviewed. Apply the staged rubric and
maintain a separate audited ledger with opaque model references. Never count
this suite toward formal acceptance.
