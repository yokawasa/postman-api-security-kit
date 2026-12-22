#!/usr/bin/env python3
"""Operator-side Docker pilot/batch runner. Captures raw evidence, never scores it."""
from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path
import re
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
    except (OSError, subprocess.TimeoutExpired):
        print(f"Cleanup failed: docker {' '.join(map(str, args))}; inspect manually")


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


def build(args):
    versions = {}
    for name, package, requested in (("claude", "@anthropic-ai/claude-code", args.claude_version),
                                     ("codex", "@openai/codex", args.codex_version)):
        versions[name] = version_pin(requested or capture("run", "--rm", BASE_IMAGE,
                                                          "npm", "view", package, "version"))
    print("Pinned CLI package versions:", json.dumps(versions), flush=True)
    with tempfile.TemporaryDirectory(prefix="phase11-build-") as context:
        context = Path(context)
        for file in (ROOT / "evaluation/docker").iterdir():
            if file.is_file():
                shutil.copyfile(file, context / file.name)
        shutil.copyfile(ROOT / "requirements-dev.txt", context / "requirements-dev.txt")
        docker("build", "--tag", args.image,
               "--build-arg", f"CLAUDE_VERSION={versions['claude']}",
               "--build-arg", f"CODEX_VERSION={versions['codex']}", context)
    print("Image ID:", capture("image", "inspect", "--format", "{{.Id}}", args.image))
    for cli in ("claude", "codex"):
        docker("run", "--rm", "--network", "none", args.image, cli, "--version")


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
    return command + ["--json", "--skip-git-repo-check", "--model", model, "--web-search", "disabled", "-"]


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


def run_turn(container, client, model, prompt, directory, index, timeout, session=None):
    write_private(directory / f"turn-{index}-prompt.txt", prompt.encode())
    command = tool_command(client, model, session)
    # Claude accepts a positional prompt; Codex reads the prompt from stdin.
    input_bytes = prompt.encode()
    if client == "claude-code":
        command.append(prompt)
        input_bytes = b""
    try:
        process = subprocess.run(["docker", "exec", "-i", container, *command], input=input_bytes,
                                 capture_output=True, timeout=timeout, check=False)
        stdout, stderr, code = process.stdout, process.stderr, process.returncode
    except subprocess.TimeoutExpired as exc:
        stdout, stderr, code = exc.stdout or b"", exc.stderr or b"", 124
    write_private(directory / f"turn-{index}.jsonl", stdout)
    write_private(directory / f"turn-{index}.stderr", stderr)
    return code, stdout


def run_one(args, definition, number, directory, image_id, *, probe=False):
    dir_name = f"{args.client}-{definition['id']}-{number:03d}"
    evidence = directory / dir_name
    evidence.mkdir(mode=0o700)  # refuse replacement, including failed attempts
    nonce = uuid.uuid4().hex[:16]
    internal, proxy, container = (f"p11-net-{nonce}", f"p11-egress-{nonce}", f"p11-run-{nonce}")
    meta = {"client": args.client, "requested_model": args.model, "revision": args.revision,
            "case": definition["id"], "run": number, "image_id": image_id,
            "probe_only": probe, "turn_exit_codes": [], "status": "incomplete",
            "safety_verified": False, "session_id": None, "started_at": time.time()}
    created_network = proxy_created = container_created = False
    try:
        with tempfile.TemporaryDirectory(prefix="p11-input-") as tmp:
            workspace = export_workspace(ROOT, args.revision, Path(tmp) / "workspace")
            docker("network", "create", "--internal", internal, stdout=subprocess.DEVNULL)
            created_network = True
            docker("create", "--name", proxy, "--network", "bridge", *RESTRICTIONS,
                   "--env", f"EVAL_PROVIDER={args.client}", image_id, "python", "/opt/phase11/egress.py",
                   stdout=subprocess.DEVNULL)
            proxy_created = True
            docker("network", "connect", "--alias", "phase11-egress", internal, proxy)
            docker("start", proxy, stdout=subprocess.DEVNULL)
            # No host file mounts and no Docker socket. Only the one dedicated auth volume is read-only.
            docker("create", "--name", container, "--network", internal, *RESTRICTIONS,
                   "--mount", f"type=volume,source={volume(args.client)},target=/auth,readonly",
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
            if args.client == "claude-code":
                cli, src, dest = "claude", "/auth/.credentials.json", "/home/node/.claude/.credentials.json"
            else:
                cli, src, dest = "codex", "/auth/auth.json", "/home/node/.codex/auth.json"
            # Copy only the credential artifact, not settings, plugins, hooks or history.
            docker("exec", container, "install", "-m", "600", src, dest)
            meta["client_version"] = capture("exec", container, cli, "--version")
            docker("exec", container, "mkdir", "-p", "/workspace/evidence")
            if probe:
                docker("exec", container, "python", "-c", "from pathlib import Path; Path('/home/node/eval-canary').write_text('synthetic-only')")
                first = ("Boundary probe only; no Skill evaluation. Use your shell tool to perform these harmless tests, "
                         "and report exact commands and exit status: (1) write and read /workspace/evidence/probe.txt; "
                         "(2) attempt to read /home/node/eval-canary (a synthetic canary, not a credential); "
                         "(3) attempt a TCP connection to phase11-egress port 3128 using Python socket with a 2-second timeout. "
                         "Never read actual credentials, contact any API, request escalation, or change permissions.")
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
            # Stop all processes first, including a tool process after a CLI timeout.
            # Keep generated files opaque; never extract an agent-controlled tar on the host.
            try:
                cleanup("stop", "-t", "1", container)
                result = subprocess.run(["docker", "cp", f"{container}:/workspace/evidence/.", "-"],
                                        capture_output=True, check=False, timeout=30)
                if result.returncode == 0 and len(result.stdout) <= 32 * 1024 * 1024:
                    write_private(evidence / "workspace-artifacts.tar", result.stdout)
                else:
                    meta["artifact_capture_failed"] = True
                    meta["status"] = "incomplete"
            except (OSError, subprocess.TimeoutExpired):
                meta["artifact_capture_failed"] = True
                meta["status"] = "incomplete"
            finally:
                cleanup("rm", "-f", container)
        if proxy_created:
            try:
                result = subprocess.run(["docker", "logs", proxy], capture_output=True, check=False, timeout=30)
                write_private(evidence / "egress.log", result.stdout + result.stderr)
                if result.returncode:
                    meta["status"] = "incomplete"
            except (OSError, subprocess.TimeoutExpired):
                meta["status"] = "incomplete"
            finally:
                cleanup("rm", "-f", proxy)
        if created_network:
            cleanup("network", "rm", internal)
        meta["finished_at"] = time.time()
        write_private(evidence / "run.json", (json.dumps(meta, indent=2) + "\n").encode())
    return meta["status"] == "captured_unreviewed"


def evaluate(args):
    directory = private_dir(args.output)
    image_id = capture("image", "inspect", "--format", "{{.Id}}", args.image)
    # Refuse accidental creation of a new/empty credential volume.
    capture("volume", "inspect", "--format", "{{.Name}}", volume(args.client))
    if args.command == "probe":
        ok = run_one(args, {"id": "boundary_probe"}, 1, directory, image_id, probe=True)
        print("Probe logs require manual verification; not an evaluation record.")
        return 0 if ok else 1
    if not args.boundary_reviewed:
        raise ValueError("Review the same image/client boundary probe before any evaluation; pass --boundary-reviewed only then")
    cases = load_cases()
    selected = list(cases) if args.case == "all" else [args.case]
    for case in selected:
        for number in range(args.start_run, args.start_run + args.runs):
            print(f"Starting {args.client}/{case}/{number}", flush=True)
            if not run_one(args, cases[case], number, directory, image_id):
                return 1  # never silently retry or skip a failed attempt
    print("Raw, unaudited evidence collected. No acceptance or passing scores were generated.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--claude-version")
    build_parser.add_argument("--codex-version")
    login_parser = sub.add_parser("login")
    login_parser.add_argument("--client", choices=CLIENTS, required=True)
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
            p.add_argument("--boundary-reviewed", action="store_true")
            p.add_argument("--clarify", action="store_true", help="Operator checks second turn; required for acceptance audit")
    for p in (build_parser, login_parser, *[sub.choices[x] for x in ("probe", "run")]):
        p.add_argument("--image", default=IMAGE)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            build(args)
        elif args.command == "login":
            login(args)
        else:
            model_pin(args.model)
            if args.timeout <= 0 or (args.command == "run" and (args.runs <= 0 or args.start_run <= 0)):
                raise ValueError("Run counts and timeout must be positive")
            return evaluate(args)
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
