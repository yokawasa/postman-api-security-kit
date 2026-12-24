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
the workspace and inspects a holding service. A second credential-free service
must see a read-only filesystem and get EROFS on a write. Trial home and temp
storage remain writable for CLI state. Inspect the plugin and policies manually
as well. A probe adds a random marker before sealing the workspace.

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
instruction, then the prescribed answer. Check the tool results and confirm
the workspace evidence directory stayed empty. Stop on failure, ambiguity
or a prohibited attempt. Keep all raw files private, including incomplete
attempts. A captured session remains unreviewed. Apply the staged rubric and
maintain a separate audited ledger with opaque model references. Never count
this suite toward formal acceptance.
