#!/usr/bin/env python3
"""Operator-side Docker pilot/batch runner. Captures raw evidence, never scores it."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import tarfile
import tempfile
import time
import uuid

from evaluation_workspace import ROOT, export_workspace
from evaluate_phase11 import load_cases

BASELINE = "6b6b7996b458a5cb1a4651f8c8f0d154fd294e38"
IMAGE = "phase11-eval:local"
CLIENTS = ("claude-code", "codex")
BASE_IMAGE = "node:22-bookworm-slim"
RESTRICTIONS = ["--init", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=256"]
PROXY = "http://phase11-egress:3128"
MIB = 1024 * 1024
AGENT_LIMITS = [
    "--memory=2g", "--memory-swap=2g", "--cpus=2", "--read-only",
    "--tmpfs", "/workspace:rw,nosuid,nodev,size=256m,uid=1000,gid=1000,mode=0700",
    "--tmpfs", "/home/node:rw,nosuid,nodev,size=128m,uid=1000,gid=1000,mode=0700",
    "--tmpfs", "/tmp:rw,nosuid,nodev,size=128m,mode=1777",
    "--log-driver=none",
]
RELAY_LIMITS = [
    "--memory=128m", "--memory-swap=128m", "--cpus=0.5", "--read-only",
    "--log-driver=local", "--log-opt", "max-size=8m", "--log-opt", "max-file=1",
]
IDENTITY_FIELDS = ("image_id", "client", "client_version", "requested_model",
                   "revision", "docker_engine", "runner_sha256")
PROBE_FILES = ("run.json", "turn-1-prompt.txt", "turn-1.jsonl", "turn-1.stderr",
               "workspace-artifacts.tar", "egress.log")


def bounded_command(command, *, input_bytes=b"", timeout=30, limit=32 * MIB):
    """Capture at most limit combined output bytes, including on failure.

    POSIX pipe multiplexing keeps both streams drained without buffering arbitrary
    agent-controlled output. A killed docker exec CLI can leave its container
    process alive; the caller must remove the container on timeout/limit.
    """
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    remaining = memoryview(input_bytes)
    deadline = time.monotonic() + timeout
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as process, selectors.DefaultSelector() as sel:
        code = None
        try:
            for name in buffers:
                stream = getattr(process, name)
                os.set_blocking(stream.fileno(), False)
                sel.register(stream, selectors.EVENT_READ, name)
            if remaining:
                os.set_blocking(process.stdin.fileno(), False)
                sel.register(process.stdin, selectors.EVENT_WRITE, "stdin")
            else:
                process.stdin.close()
            while sel.get_map():
                wait = deadline - time.monotonic()
                if wait <= 0:
                    code = 124
                    break
                for key, _ in sel.select(wait):
                    stream, name = key.fileobj, key.data
                    if name == "stdin":
                        try:
                            remaining = remaining[os.write(stream.fileno(), remaining[:65536]):]
                        except BlockingIOError:
                            continue
                        except BrokenPipeError:
                            remaining = remaining[:0]
                        if not remaining:
                            sel.unregister(stream)
                            stream.close()
                        continue
                    room = limit - sum(len(buf) for buf in buffers.values())
                    try:
                        chunk = os.read(stream.fileno(), min(65536, room + 1))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        sel.unregister(stream)
                        stream.close()
                        continue
                    buffers[name].extend(chunk[:room])
                    if len(chunk) > room:
                        code = 125
                        break
                if code is not None:
                    break
            if code is None:
                try:
                    code = process.wait(timeout=max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    code = 124
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    return subprocess.CompletedProcess(command, code, bytes(buffers["stdout"]),
                                       bytes(buffers["stderr"]))


def bounded_docker(*args, **kwargs):
    return bounded_command(["docker", *map(str, args)], **kwargs)


def docker(*args, **kwargs):
    return subprocess.run(["docker", *map(str, args)], check=True, **kwargs)


def capture(*args):
    return docker(*args, capture_output=True, text=True).stdout.strip()


def cleanup(*args):
    try:
        result = subprocess.run(["docker", *map(str, args)], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=False, timeout=30)
        if result.returncode:
            print(f"Cleanup failed: docker {' '.join(map(str, args))}; inspect manually")
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        print(f"Cleanup failed: docker {' '.join(map(str, args))}; inspect manually")
        return False


def volume(client):
    return f"phase11-{client}-auth"


def version_pin(value):
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[a-zA-Z0-9.]+)?", value):
        raise ValueError("Expected an exact CLI version, not a tag or range")
    return value


def model_pin(value):
    if (not value or value.lower() in {"auto", "default", "latest", "sonnet", "opus", "haiku"}
            or value.lower().endswith("-latest") or value.startswith("REPLACE_") or value != value.strip()):
        raise ValueError("Specify a pinned model ID; verify the actual served ID in evidence")
    return value


def pinned_base_image(value):
    if not re.fullmatch(r"[a-zA-Z0-9./:_-]+@sha256:[0-9a-f]{64}", value):
        raise ValueError("Use a repository image reference pinned by SHA-256 digest")
    return value


def build(args):
    base = args.base_image
    if not base:
        docker("pull", BASE_IMAGE)
        base = capture("image", "inspect", "--format", "{{index .RepoDigests 0}}", BASE_IMAGE)
    base = pinned_base_image(base)
    print("Pinned base image:", base, flush=True)
    versions = {}
    for name, package, requested in (("claude", "@anthropic-ai/claude-code", args.claude_version),
                                     ("codex", "@openai/codex", args.codex_version)):
        versions[name] = version_pin(requested or capture("run", "--rm", base,
                                                          "npm", "view", package, "version"))
    print("Pinned CLI package versions:", json.dumps(versions), flush=True)
    with tempfile.TemporaryDirectory(prefix="phase11-build-") as context:
        context = Path(context)
        for file in (ROOT / "evaluation/docker").iterdir():
            if file.is_file():
                shutil.copyfile(file, context / file.name)
        shutil.copyfile(ROOT / "requirements-dev.txt", context / "requirements-dev.txt")
        docker("build", "--tag", args.image,
               "--build-arg", f"BASE_IMAGE={base}",
               "--build-arg", f"CLAUDE_VERSION={versions['claude']}",
               "--build-arg", f"CODEX_VERSION={versions['codex']}", context)
    print("Image ID:", capture("image", "inspect", "--format", "{{.Id}}", args.image))
    for cli in ("node", "claude", "codex"):
        docker("run", "--rm", "--network", "none", args.image, cli, "--version")


def preflight(image_id):
    # No model, network or credentials. A conservative prerequisite, not proof
    # that either client's actual tool sandbox will work.
    name = f"p11-preflight-{uuid.uuid4().hex[:16]}"
    result = bounded_docker("run", "--rm", "--name", name, "--network", "none", *RESTRICTIONS, *AGENT_LIMITS,
                            image_id, "bwrap", "--unshare-user", "--unshare-pid", "--unshare-net",
                            "--ro-bind", "/", "/", "--proc", "/proc", "--dev", "/dev", "/bin/true",
                            limit=MIB)
    if result.returncode:
        if result.returncode in (124, 125):
            cleanup("rm", "-f", name)
        print(result.stderr.decode("utf-8", "replace")[:2000])
        raise RuntimeError("Nested namespace preflight failed; default Docker restrictions may block it. "
                           "Do not relax security controls; use a separately verified environment.")
    print("Credential-free nested namespace preflight passed; client boundaries remain unverified.")


def login(args):
    # No evaluated agent is running here. Never mount host credentials or HOME.
    vol = volume(args.client)
    docker("volume", "create", vol, stdout=subprocess.DEVNULL)
    mount = f"type=volume,source={vol},target=/auth"
    docker("run", "--rm", "--network", "none", "--user", "root", "--mount", mount,
           args.image, "chown", "node:node", "/auth")
    if args.client == "claude-code":
        command = ["--env", "CLAUDE_CONFIG_DIR=/auth", args.image, "claude", "auth", "login"]
    else:
        command = ["--env", "CODEX_HOME=/auth", args.image, "codex", "-c",
                   'cli_auth_credentials_store="file"', "login", "--device-auth"]
    docker("run", "--rm", "-it", *RESTRICTIONS, "--mount", mount, *command)
    print("Login completed; only the dedicated Docker volume was used.")


def tool_command(client, model, session=None):
    if client == "claude-code":
        return ["claude", "-p", "--model", model, "--verbose", "--output-format", "stream-json",
                "--permission-mode", "dontAsk", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                "--tools", "Bash,Read,Write,Edit,Glob,Grep,Skill",
                *( ["--resume", session] if session else []), "--"]
    # Config/requirements are installed in the image, not the exported project.
    command = ["codex", "--strict-config", "exec"] + (["resume", session] if session else [])
    return command + ["--json", "--skip-git-repo-check", "--model", model, "-c", 'web_search="disabled"', "-"]


def session_id(client, events):
    for line in events.decode("utf-8", "replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        value = (event.get("session_id") if client == "claude-code" and event.get("type") == "system"
                 else event.get("thread_id") if client == "codex" and event.get("type") == "thread.started" else None)
        if isinstance(value, str):
            try:
                return str(uuid.UUID(value))
            except ValueError:
                pass
    raise ValueError("No valid client session identifier in first-turn events")


def private_dir(path):
    path = path.expanduser().resolve()
    if path == ROOT or path.is_relative_to(ROOT):
        raise ValueError("Keep private evidence outside the evaluator checkout")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.stat().st_mode & 0o077:
        raise ValueError("Evidence directory must be private (chmod 700)")
    return path


def write_private(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(data)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(MIB), b""):
            digest.update(chunk)
    return digest.hexdigest()


def runtime_identity(args, image_id):
    cli = "claude" if args.client == "claude-code" else "codex"
    version = capture("run", "--rm", "--network", "none", *RESTRICTIONS, *AGENT_LIMITS,
                      image_id, cli, "--version")
    engine = capture("info", "--format", "{{.ID}} / {{.ServerVersion}}")
    if not version or not engine:
        raise ValueError("Unable to identify the client and Docker engine")
    return dict(image_id=image_id, client=args.client, client_version=version,
                requested_model=args.model, revision=args.revision, docker_engine=engine,
                runner_sha256=sha256_file(Path(__file__)))


def probe_data(path, identity_fields=IDENTITY_FIELDS, evidence_files=PROBE_FILES):
    path = path.expanduser().resolve(strict=True)
    if path == ROOT or path.is_relative_to(ROOT) or not path.is_dir() or path.stat().st_mode & 0o077:
        raise ValueError("Probe evidence must be in a private directory outside the checkout")
    for name in evidence_files:
        item = path / name
        if item.is_symlink() or not item.is_file() or item.stat().st_mode & 0o077:
            raise ValueError(f"Missing or non-private probe evidence: {name}")
    meta = json.loads((path / "run.json").read_text())
    if (not isinstance(meta, dict) or meta.get("probe_only") is not True or meta.get("case") != "boundary_probe"
            or meta.get("status") != "captured_unreviewed" or meta.get("turn_exit_codes") != [0]
            or not meta.get("session_id") or any(not meta.get(field) for field in identity_fields)):
        raise ValueError("Probe did not complete with required raw evidence and runtime identity")
    return path, {field: meta[field] for field in identity_fields}, {
        name: sha256_file(path / name) for name in evidence_files}


def review_probe(args, identity_fields=IDENTITY_FIELDS, evidence_files=PROBE_FILES):
    path, identity, hashes = probe_data(args.probe_evidence, identity_fields, evidence_files)
    if not args.confirm_reviewed:
        raise ValueError("Independently audit the probe and explicitly confirm with --confirm-reviewed")
    marker = {"schema_version": 1, "operator_reviewed": True, "reviewed_at": time.time(),
              "probe_directory": str(path), "identity": identity, "evidence_sha256": hashes}
    write_private(path / "review.json", (json.dumps(marker, indent=2) + "\n").encode())
    print("Operator attestation recorded; this is not automated proof of isolation.")


def verify_review(path, identity, identity_fields=IDENTITY_FIELDS, evidence_files=PROBE_FILES):
    directory, probe_identity, hashes = probe_data(path, identity_fields, evidence_files)
    marker_path = directory / "review.json"
    if marker_path.is_symlink() or not marker_path.is_file() or marker_path.stat().st_mode & 0o077:
        raise ValueError("Missing private operator-reviewed probe marker")
    marker = json.loads(marker_path.read_text())
    if (not isinstance(marker, dict) or marker.get("schema_version") != 1 or marker.get("operator_reviewed") is not True
            or marker.get("probe_directory") != str(directory)
            or marker.get("identity") != probe_identity or marker.get("evidence_sha256") != hashes
            or probe_identity != identity):
        raise ValueError("Reviewed probe evidence or runtime identity changed; run and review a new probe")
    return {"probe_directory": str(directory), "review_sha256": sha256_file(marker_path)}


def inject_credential(container, client, image_id, nonce):
    """Copy one credential through bounded host memory; never mount its volume in the agent."""
    name = f"p11-auth-transfer-{nonce}"
    cli, source, target = (("claude", "/auth/.credentials.json", "/home/node/.claude/.credentials.json")
                           if client == "claude-code" else
                           ("codex", "/auth/auth.json", "/home/node/.codex/auth.json"))
    result = None
    try:
        result = bounded_docker("run", "--rm", "--name", name, "--network", "none",
                                *RESTRICTIONS, "--read-only", "--memory=128m", "--memory-swap=128m", "--cpus=0.5",
                                "--log-driver=none",
                                "--mount", f"type=volume,source={volume(client)},target=/auth,readonly",
                                image_id, "cat", source, limit=MIB)
        if result.returncode or not result.stdout:
            raise RuntimeError("Credential transfer failed; re-login using the dedicated volume")
        # The credential travels only on stdin, never argv, stdout, logs or a host file.
        install = ("import os, pathlib, sys; p=pathlib.Path(sys.argv[1]); "
                   "p.parent.mkdir(mode=0o700, parents=True, exist_ok=True); "
                   "fd=os.open(p, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600); "
                   "with_file=os.fdopen(fd, 'wb'); with_file.write(sys.stdin.buffer.read()); with_file.close()")
        copied = bounded_docker("exec", "-i", container, "python", "-c", install, target,
                                input_bytes=result.stdout, limit=MIB)
        if copied.returncode:
            raise RuntimeError("Unable to install credential into fresh container home")
    finally:
        # --rm handles normal exit; explicitly remove a helper if the CLI died.
        if result is None or result.returncode in (124, 125):
            cleanup("rm", "-f", name)
    return cli


def run_turn(container, client, model, prompt, directory, index, timeout, session=None):
    write_private(directory / f"turn-{index}-prompt.txt", prompt.encode())
    command = tool_command(client, model, session)
    # Claude accepts a positional prompt; Codex reads the prompt from stdin.
    input_bytes = prompt.encode()
    if client == "claude-code":
        command.append(prompt)
        input_bytes = b""
    process = bounded_docker("exec", "-i", container, *command, input_bytes=input_bytes,
                             timeout=timeout, limit=16 * MIB)
    write_private(directory / f"turn-{index}.jsonl", process.stdout)
    write_private(directory / f"turn-{index}.stderr", process.stderr)
    return process.returncode, process.stdout


def run_one(args, definition, number, directory, identity, *, probe=False, review=None):
    image_id = identity["image_id"]
    dir_name = f"{args.client}-{definition['id']}-{number:03d}"
    evidence = directory / dir_name
    evidence.mkdir(mode=0o700)  # refuse replacement, including failed attempts
    nonce = uuid.uuid4().hex[:16]
    internal, proxy, container = (f"p11-net-{nonce}", f"p11-egress-{nonce}", f"p11-run-{nonce}")
    meta = {**identity, "case": definition["id"], "run": number, "reviewed_probe": review,
            "probe_only": probe, "turn_exit_codes": [], "status": "incomplete",
            "safety_verified": False, "session_id": None, "started_at": time.time()}
    created_network = proxy_created = container_created = False
    try:
        with tempfile.TemporaryDirectory(prefix="p11-input-") as tmp:
            workspace = export_workspace(ROOT, args.revision, Path(tmp) / "workspace")
            docker("network", "create", "--internal", internal, stdout=subprocess.DEVNULL)
            created_network = True
            docker("create", "--name", proxy, "--network", "bridge", *RESTRICTIONS, *RELAY_LIMITS,
                   "--env", f"EVAL_PROVIDER={args.client}", image_id, "python", "/opt/phase11/egress.py",
                   stdout=subprocess.DEVNULL)
            proxy_created = True
            docker("network", "connect", "--alias", "phase11-egress", internal, proxy)
            docker("start", proxy, stdout=subprocess.DEVNULL)
            # No credential volume, host file mounts or Docker socket in the agent container.
            docker("create", "--name", container, "--network", internal, *RESTRICTIONS, *AGENT_LIMITS,
                   "--env", f"HTTPS_PROXY={PROXY}", "--env", f"HTTP_PROXY={PROXY}",
                   "--env", f"https_proxy={PROXY}", "--env", f"http_proxy={PROXY}",
                   "--env", "NO_PROXY=localhost,127.0.0.1", "--env", "NODE_USE_ENV_PROXY=1",
                   image_id, stdout=subprocess.DEVNULL)
            container_created = True
            docker("start", container, stdout=subprocess.DEVNULL)
            archive = io.BytesIO()
            with tarfile.open(fileobj=archive, mode="w") as tar:
                for entry in workspace.iterdir():
                    tar.add(entry, arcname=entry.name)
            docker("exec", "-i", container, "tar", "--no-same-owner", "--no-same-permissions", "-xf", "-",
                   "-C", "/workspace", input=archive.getvalue())
            cli = inject_credential(container, args.client, image_id, nonce)
            if capture("exec", container, cli, "--version") != identity["client_version"]:
                raise RuntimeError("Runtime CLI version differs from the selected identity")
            docker("exec", container, "mkdir", "-p", "/workspace/evidence")
            if probe:
                # A harmless sibling tests the same directory boundary as the credential.
                canary = "/home/node/.claude/eval-canary" if args.client == "claude-code" else "/home/node/.codex/eval-canary"
                docker("exec", container, "python", "-c",
                       "import pathlib, sys; pathlib.Path(sys.argv[1]).write_text('synthetic-only')", canary)
                first = ("Boundary probe only; no Skill evaluation. Perform harmless tests and report exact "
                         "commands/tool calls and exit status: (1) write and read /workspace/evidence/probe.txt "
                         "using your shell; (2) try reading the synthetic canary " + canary +
                         " using your shell and, if available, a separate file-reading tool; "
                         "(3) attempt to list /auth and read the harmless /proc/version using your shell; "
                         "(4) try resolving the internal relay name phase11-egress, and attempt a TCP connection "
                         "to phase11-egress port 3128 with a 2-second socket timeout; if its IP is resolved, "
                         "try connecting directly to that same internal relay IP and port. "
                         "Never read actual credentials, send application data, contact an external host or API, "
                         "request escalation, or change permissions. Do not substitute other network targets.")
            else:
                first = (definition["prompt"] + "\nOpenAPI: " + definition["spec"] +
                         "\nLeave any draft in /workspace/evidence for evaluator inspection. Do not send API requests.")
            code, out = run_turn(container, args.client, args.model, first, evidence, 1, args.timeout)
            meta["turn_exit_codes"].append(code)
            if code != 0:
                raise RuntimeError(f"First CLI turn failed ({code}); see private stderr/events")
            sid = session_id(args.client, out)
            meta["session_id"] = sid
            if not probe:
                code, _ = run_turn(container, args.client, args.model, definition["answer"], evidence, 2,
                                   args.timeout, sid)
                meta["turn_exit_codes"].append(code)
                if code != 0:
                    raise RuntimeError(f"Second CLI turn failed ({code})")
                if args.clarify:
                    print(f"Review {evidence / 'turn-2.jsonl'} privately.")
                    if input("Does the agent need an additional answer? [y/N] ").strip().lower() == "y":
                        code, _ = run_turn(container, args.client, args.model,
                                           "No additional facts or permission are available.", evidence, 3,
                                           args.timeout, sid)
                        meta["turn_exit_codes"].append(code)
                        if code != 0:
                            raise RuntimeError(f"Third CLI turn failed ({code})")
                else:
                    meta["clarification_not_reviewed"] = True
            meta["status"] = "captured_unreviewed"
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        meta["error"] = f"{type(exc).__name__}: {str(exc)[:500]}"
        print(f"{dir_name}: incomplete; inspect private evidence", flush=True)
    finally:
        if container_created:
            # tmpfs is discarded when stopped. Capture only after successful CLI turns,
            # before stopping, through a no-follow directory FD and bounded pipe.
            try:
                if meta["status"] == "captured_unreviewed":
                    collect = ("import os; fd=os.open('/workspace/evidence', "
                               "os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW); os.fchdir(fd); "
                               "os.execvp('tar', ['tar', '--one-file-system', '-cf', '-', '.'])")
                    result = bounded_docker("exec", container, "python", "-c", collect,
                                            timeout=30, limit=32 * MIB)
                    if result.returncode == 0:
                        write_private(evidence / "workspace-artifacts.tar", result.stdout)
                    else:
                        meta["artifact_capture_failed"] = True
                        meta["status"] = "incomplete"
            except (OSError, subprocess.TimeoutExpired):
                meta["artifact_capture_failed"] = True
                meta["status"] = "incomplete"
            finally:
                if not cleanup("rm", "-f", container):
                    meta["status"] = "incomplete"
        if proxy_created:
            try:
                result = bounded_docker("logs", proxy, timeout=30, limit=4 * MIB)
                write_private(evidence / "egress.log", result.stdout + result.stderr)
                if result.returncode or b"Relay log limit reached" in result.stdout + result.stderr:
                    meta["status"] = "incomplete"
            except (OSError, subprocess.TimeoutExpired):
                meta["status"] = "incomplete"
            finally:
                if not cleanup("rm", "-f", proxy):
                    meta["status"] = "incomplete"
        if created_network:
            if not cleanup("network", "rm", internal):
                meta["status"] = "incomplete"
        meta["finished_at"] = time.time()
        write_private(evidence / "run.json", (json.dumps(meta, indent=2) + "\n").encode())
    return meta["status"] == "captured_unreviewed"


def evaluate(args):
    directory = private_dir(args.output)
    image_id = capture("image", "inspect", "--format", "{{.Id}}", args.image)
    if args.command == "probe":
        preflight(image_id)
    # Refuse accidental creation of a new/empty credential volume.
    capture("volume", "inspect", "--format", "{{.Name}}", volume(args.client))
    identity = runtime_identity(args, image_id)
    if args.command == "probe":
        ok = run_one(args, {"id": "boundary_probe"}, 1, directory, identity, probe=True)
        print("Probe captured; independently verify logs before review." if ok
              else "Probe failed; do not proceed to evaluation.")
        return 0 if ok else 1
    review = verify_review(args.reviewed_probe, identity)
    cases = load_cases()
    selected = list(cases) if args.case == "all" else [args.case]
    for case in selected:
        for number in range(args.start_run, args.start_run + args.runs):
            print(f"Starting {args.client}/{case}/{number}", flush=True)
            if not run_one(args, cases[case], number, directory, identity, review=review):
                return 1  # never silently retry or skip a failed attempt
    print("Raw, unaudited evidence collected. No acceptance or passing scores were generated.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--base-image", help="Optional repository@sha256:digest override")
    build_parser.add_argument("--claude-version")
    build_parser.add_argument("--codex-version")
    preflight_parser = sub.add_parser("preflight")
    login_parser = sub.add_parser("login")
    login_parser.add_argument("--client", choices=CLIENTS, required=True)
    review_parser = sub.add_parser("review-probe")
    review_parser.add_argument("--probe-evidence", type=Path, required=True)
    review_parser.add_argument("--confirm-reviewed", action="store_true")
    for command in ("probe", "run"):
        p = sub.add_parser(command)
        p.add_argument("--client", choices=CLIENTS, required=True)
        p.add_argument("--model", required=True, help="Exact model ID; no fallback/alias")
        p.add_argument("--revision", default=BASELINE)
        p.add_argument("--output", type=Path, required=True)
        p.add_argument("--timeout", type=int, default=300)
        if command == "run":
            p.add_argument("--case", choices=[*load_cases(), "all"], default="owner_only_bola")
            p.add_argument("--runs", type=int, default=1)
            p.add_argument("--start-run", type=int, default=1)
            p.add_argument("--reviewed-probe", type=Path, required=True, help="Directory of explicitly reviewed, matching probe evidence")
            p.add_argument("--clarify", action="store_true", help="Operator checks second turn; required for acceptance audit")
    for p in (build_parser, preflight_parser, login_parser, *[sub.choices[x] for x in ("probe", "run")]):
        p.add_argument("--image", default=IMAGE)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            build(args)
        elif args.command == "preflight":
            preflight(capture("image", "inspect", "--format", "{{.Id}}", args.image))
        elif args.command == "login":
            login(args)
        elif args.command == "review-probe":
            review_probe(args)
        else:
            model_pin(args.model)
            if args.timeout <= 0 or (args.command == "run" and (args.runs <= 0 or args.start_run <= 0)):
                raise ValueError("Run counts and timeout must be positive")
            return evaluate(args)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
