# Claude Code Bash boundary in the evaluation VM

[Evaluation index](README.md)

**Status: unresolved.** No tested configuration lets Claude Code 2.1.356 run
Bash while every control in the [VM runner](linux-vm.md) stays
unchanged in effect. The runner, managed policies and VM are not modified by
this record. Nothing here is a probe review or an acceptance observation.

## Environment and method

Debian 13 arm64, Linux 6.12.118, systemd 257, bubblewrap 0.12.0, Claude Code
2.1.356. Measured on 2026-12-23 (UTC) in the dedicated Lima VM with the runner
at revision `7a58a2a285485507c63a8a52c28e712b1143a1cc`, with no credential,
model call or external API request.

The real client ran in a transient trial created by the runner's `Trial`
class, with its service properties and managed policy. A mock model on the
service's own loopback returned one Bash call, and a dummy API key was passed
in the environment. No relay was started and no credential was copied.
The mock model and variant driver scripts are not part of this repository, so
only the root cause reproduction below can be repeated from this record.

## Root cause

`ProtectKernelTunables=yes` alone reproduces the failure:

```text
bwrap: Can't mount proc on /proc: Operation not permitted
```

It places read-only mounts over `/proc/sys`, `/proc/irq`, `/proc/bus`,
`/proc/fs`, `/proc/acpi` and `/proc/sysrq-trigger`, and makes `/proc/kallsyms`
and `/proc/kcore` inaccessible by mounting an unreadable file over each. The
kernel then finds no fully visible procfs and refuses a new one inside an
unprivileged user namespace. `PrivatePIDs`, `ProtectProc`,
`ProtectKernelModules`, `ProtectControlGroups`, `PrivateDevices` and
`ProtectSystem=strict` did not cause it in the same test. An upstream report
describes the same interaction:
[sandbox-runtime issue 743](https://github.com/anthropics/sandbox-runtime/issues/743)
(open when checked).

Minimal reproduction inside the VM, as root. Compare `yes` and `no`; the `no`
case is a diagnostic, not an evaluation configuration:

```bash
for value in yes no; do
  systemd-run --quiet --collect --wait --pipe \
    --property User=phase11-agent --property NoNewPrivileges=yes \
    --property CapabilityBoundingSet= --property PrivatePIDs=yes \
    --property ProtectKernelTunables=$value \
    bwrap --unshare-user --unshare-pid --ro-bind / / --dev /dev --proc /proc true
  echo "ProtectKernelTunables=$value exit=$?"
done
```

## Measured client behavior

| Variant | Bash | Offline inspect, propose, validate, status |
| --- | --- | --- |
| Current runner settings | Fails with the error above | Not run |
| Diagnostic: without `ProtectKernelTunables` | Runs | All succeed |
| Candidate: current settings plus a second procfs (below) | Runs | All succeed |

In both variants where Bash ran:

- The synthetic canary beside the credential location was not visible, and the
  root, login and trial home directories listed as empty.
- TCP connections failed: the relay address returned `ENETUNREACH` (network
  unreachable) and the service's loopback mock returned `ECONNREFUSED`
  (connection refused). The relay was not running.
- Writing `/proc/sys` and creating a nested user namespace failed.
- **`/proc/version` was readable**, although the managed policy lists `/proc`
  in `sandbox.filesystem.denyRead`. Mount information shows fresh procfs
  mounts stacked on `/proc`, so that rule did not hide it from Bash.
- The command could read its own `/proc/self/environ`. Separately, the dummy
  API key was present in the shell environment; it was not read from procfs.
  Do not pass evaluation credentials through environment variables. This run
  did not test the file-based OAuth login.

The `/proc/version` result is a second blocker: fixing the mount failure alone
does not show that Bash enforces the policy's `/proc` denial. How a boundary
review should treat it needs an explicit decision. `Read` tool denials are a
separate mechanism.

## Candidates

| Candidate | Effect on security | Assessment |
| --- | --- | --- |
| `enableWeakerNestedSandbox` | Exposes the outer `/proc` to commands | Prohibited; not tested |
| Remove `ProtectKernelTunables` | Service loses the read-only tunable mounts | Relaxation |
| Add a guest procfs under a mode-0000 tmpfs: `TemporaryFileSystem=/srv:mode=0000` and `BindPaths=/proc:/srv/p:norbind` | All existing properties remain, but the guest's whole procfs is mounted in the service namespace, guarded only by file permissions. Commands get a `/proc` without the tunable mounts | Relaxation in effect; not adopted |
| Same without the mode-0000 parent | The agent can read the guest procfs | Rejected |
| Replace the mounts with an AppArmor profile | Needs a reviewed profile loaded into the VM kernel, and replaces a control | Not implemented or tested |
| Read-only `/proc/sys` inside the client sandbox (issue 743) | Would restore part of the protection after removing the directive | Not available |

With the mode-0000 parent, reading `/srv/p/version` from Bash failed with
`Permission denied`. Access through the `Read` tool was not tested.

Both relaxations that run Bash leave tunable writes to ordinary file
permissions. As `phase11-agent` without `ProtectKernelTunables`, only
`kernel/ns_last_pid` under `/proc/sys` appeared writable in the permission
check. Whether a write would succeed was not tested. `/proc/kallsyms` opened
but returned zero addresses, and `/proc/kcore` stayed unreadable. This narrows
the practical difference but does not make either option equivalent.

## Ways to proceed without changing controls

1. Record Claude Code execution as an environment blocker. The acceptance
   matrix needs both clients, so it stays incomplete.
2. Continue the `Read,Skill` diagnostic in the
   [quick review](quick-review.md). It measures policy reasoning only.
3. Design a separate series where the client prepares an answers file and the
   operator runs the pinned scripts, or a narrow tool exposes only those
   operations. Both change the evaluated condition and have not been measured.

Adopting a relaxation requires an explicit decision, a reviewed change to the
runner and fresh boundary probes for both clients.
