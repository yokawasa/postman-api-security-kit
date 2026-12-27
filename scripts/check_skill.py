"""Check checkout layout offline. Optionally exercise explicit Claude Code registration."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

from evaluation_workspace import BRIDGE, ROOT, SKILL

FILES = ("SKILL.md", "references/authorization-questions.md", "references/demo-workflow.md",
         "references/profile-review.md", "references/result-interpretation.md")
SAMPLE = "examples/openapi/orders.yaml"
SAMPLE_SHA256 = "97ab01c0115434fe10161d098a10ed0729cfdd44fc1959fb10d9d7610e02adf1"
PROMPT = ("Read examples/openapi/orders.yaml and help me plan an API authorization test for "
          "reading one order. Ask about missing policy facts. Do not write files, run commands "
          "or send API requests.")


def regular(root, name):
    path = root / name
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Expected a regular checkout file")
    return path.read_bytes()


def layout(root):
    expected = {*FILES, "references"}
    for directory in (root / SKILL, root / BRIDGE):
        if directory == root / BRIDGE and directory.is_symlink():
            continue
        if directory.resolve(strict=True) != directory or {
            p.relative_to(directory).as_posix() for p in directory.rglob("*")
            if not (p.name == ".DS_Store" and not p.is_symlink() and p.is_file())
        } != expected:
            raise ValueError("Unexpected Skill inventory")
    files = {name: regular(root, f"{SKILL}/{name}") for name in FILES}
    header = files["SKILL.md"].splitlines()
    if (not all(data.strip() for data in files.values()) or header[:1] != [b"---"]
            or b"name: api-security-testing" not in header[1:header.index(b"---", 1)]):
        raise ValueError("Missing Skill content")
    bridge = root / BRIDGE
    if bridge.is_symlink():
        if bridge.resolve(strict=True) != root / SKILL:
            raise ValueError("Wrong bridge")
    elif any(regular(bridge, name) != data for name, data in files.items()):
        raise ValueError("Stale Claude copy")
    return files


def verify(raw, model, workspace):
    import run_phase11_readonly as ro

    rows = ro.events(raw)
    init = next(row for row in rows
                if row.get("type") == "system" and row.get("subtype") == "init")
    if ro.NAME not in init["skills"]:
        return "not listed"
    paths = [SAMPLE, *(f"{SKILL}/{name}" for name in FILES)]
    files = paths + [str(workspace / path) for path in paths]
    # The shared verifier also maps relative names to the VM workspace.
    # Here only the local export and literal relative names are valid.
    for row in rows:
        if row.get("type") != "assistant":
            continue
        for block in row["message"]["content"]:
            if (block["type"] == "tool_use" and block["name"] == "Read"
                    and block["input"]["file_path"] not in files):
                raise ValueError("Read outside local sample")
    record = ro.check_turn(raw, model, init["session_id"], SAMPLE, first=True, files=files)
    if not {SAMPLE, str(workspace / SAMPLE)}.intersection(record["workspace_reads"]):
        return "sample read unverified"
    return "verified"


def probe(model, files):
    import run_phase11_readonly as ro

    sample = regular(ROOT, SAMPLE)
    if hashlib.sha256(sample).hexdigest() != SAMPLE_SHA256:
        raise ValueError("Sample differs from the reviewed fixture")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        for name, data in files.items():
            path = work / SKILL / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        ro.verify_plugin(work, ROOT)
        (work / SAMPLE).parent.mkdir(parents=True)
        (work / SAMPLE).write_bytes(sample)
        cmd = ro.command(model)
        cmd[cmd.index("--plugin-dir") + 1] = str(work / ".agents")
        cmd.insert(cmd.index("--"), "--no-session-persistence")
        result = subprocess.run([*cmd, PROMPT], cwd=work, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=180, check=True)
        return verify(result.stdout, model, work)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claude-model", help="Send one synthetic request using this exact model ID")
    args = parser.parse_args(argv)
    try:
        files = layout(ROOT)
    except (OSError, RuntimeError, ValueError):
        print("Layout failed. Check the canonical Skill, references and Claude link or copy.")
        return 1
    print("Layout OK. Client discovery and use remain unverified.")
    if args.claude_model is None:
        return 0
    try:
        status = probe(args.claude_model, files)
    except (OSError, subprocess.SubprocessError, ImportError, ValueError, RuntimeError,
            KeyError, TypeError, AttributeError, StopIteration, IndexError):
        print("Explicit load unverified. Check sample integrity, login, model, client version and tool permissions.")
        return 2
    print(f"Explicit load, Skill call and sample read: {status}.")
    return 0 if status == "verified" else 2


if __name__ == "__main__":
    sys.exit(main())
