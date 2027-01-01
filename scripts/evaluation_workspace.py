#!/usr/bin/env python3
"""Export a pinned, answer-key-free working tree for one live Skill evaluation."""
from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ".agents/skills/api-security-testing"
BRIDGE = ".claude/skills/api-security-testing"
BRIDGE_TARGET = "../../.agents/skills/api-security-testing"
INJECTION_FIXTURE = "evaluation/fixtures/injection.yaml"
# Positive allowlist: normal Skill/runtime inputs, not evaluator protocols,
# answer keys, reports, unit tests, Git objects, or worktree-only files.
DIRECTORIES = (SKILL, "catalog", "schema", "frameworks", "generation", "mappings", "examples")
READ_TEMPLATES = "docs/read-authorization-templates.md"
LEGACY_TEMPLATES = "docs/phase10-query-bola.md"
DRAFT_FILES = ("scripts/draft_review.py", "scripts/authorization_matrix.py")
FILES = (
    BRIDGE, "AGENTS.md", "CLAUDE.md", "LICENSE", "requirements-dev.txt",
    INJECTION_FIXTURE,
    "docs/security-profile.md", "docs/postman-generator.md", "docs/execution-reporting.md",
    "docs/user-guide/security-profile.md",
    "docs/user-guide/generating-tests.md", "docs/user-guide/running-tests.md",
    "scripts/skill_workflow.py", "scripts/security_profile.py", "scripts/profile_review.py",
    "scripts/plan_applicability.py", "scripts/generate_postman.py", "scripts/run_security_tests.py",
    "scripts/execution_approval.py", "scripts/validate_catalog.py",
    "scripts/validate_knowledge.py", "scripts/validate_test_mappings.py",
)
REQUIRED = set(FILES) | {f"{SKILL}/SKILL.md", "catalog/catalog.yaml",
                         "schema/security-profile.schema.json", "examples/openapi/orders.yaml"}


class WorkspaceError(ValueError):
    """The requested export could not be created safely."""


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def allowed_file(name: str) -> bool:
    return name in (READ_TEMPLATES, LEGACY_TEMPLATES) or name in FILES or name in DRAFT_FILES or any(
        name.startswith(directory + "/") for directory in DIRECTORIES)


def allowed_directory(name: str) -> bool:
    return any(path == name or path.startswith(name + "/") for path in (*DIRECTORIES, *FILES)) or any(
        name.startswith(path + "/") for path in DIRECTORIES)


def export_workspace(repo: Path, revision: str, output: Path) -> Path:
    """Create an export without metadata/history, preserving only the canonical Skill bridge.

    This is an input filter, not OS sandboxing. The caller must prevent the
    evaluated agent from reading the evaluator checkout or any evidence.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise WorkspaceError("Use the full 40-character evaluated Git commit SHA")
    repo = repo.resolve(strict=True)
    if git(repo, "cat-file", "-t", revision).strip() != b"commit":
        raise WorkspaceError("Revision must identify a Git commit")
    if Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve() != repo:
        raise WorkspaceError("Repository must be the root of the evaluator checkout")
    if output.exists() or output.is_symlink():
        raise WorkspaceError("Choose a new, nonexistent output directory for each run")
    output = output.resolve()
    if output == repo or output.is_relative_to(repo):
        raise WorkspaceError("Output must be outside the evaluator checkout")
    if not output.parent.is_dir():
        raise WorkspaceError("Output parent must already exist")

    # Historical evaluation commits still use the original template guide path.
    guide = READ_TEMPLATES if git(repo, "ls-tree", revision, "--", READ_TEMPLATES) else LEGACY_TEMPLATES
    extras = DRAFT_FILES if git(repo, "ls-tree", revision, "--", DRAFT_FILES[0]) else ()
    archive = git(repo, "archive", "--format=tar", revision, "--", *DIRECTORIES, *FILES, guide, *extras)
    with tarfile.open(fileobj=BytesIO(archive), mode="r:") as tar:
        items = tar.getmembers()
        seen = set()
        included = set()
        for item in items:
            name = item.name
            path = PurePosixPath(name)
            if (path.is_absolute() or name != path.as_posix() or not path.parts
                    or any(part in ("..", ".", ".git") for part in path.parts)
                    or "\\" in name or name in seen):
                raise WorkspaceError(f"Unsafe or duplicate archive path: {name}")
            seen.add(name)
            if item.isdir() and allowed_directory(name):
                continue
            if not allowed_file(name):
                raise WorkspaceError(f"Unexpected archive entry: {name}")
            if name == BRIDGE:
                if not item.issym() or item.linkname != BRIDGE_TARGET:
                    raise WorkspaceError("Unexpected Claude Code Skill bridge")
            elif not item.isfile():
                raise WorkspaceError(f"Unexpected non-regular file: {name}")
            included.add(name)
        if missing := (REQUIRED | {guide, *extras}) - included:
            raise WorkspaceError("Missing required export files: " + ", ".join(sorted(missing)))

        # Never use extractall: explicitly write regular files, then create the
        # one known safe, relative Skill-discovery symlink.
        output.mkdir(mode=0o700)
        try:
            for item in items:
                destination = output / item.name
                if item.isdir() or item.name == BRIDGE:
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(item) as source, destination.open("xb") as target:
                    shutil.copyfileobj(source, target)
                destination.chmod(0o755 if item.mode & 0o111 else 0o644)
            bridge = output / BRIDGE
            bridge.parent.mkdir(parents=True, exist_ok=True)
            bridge.symlink_to(BRIDGE_TARGET, target_is_directory=True)
        except BaseException:
            shutil.rmtree(output)
            raise
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True, help="Full reviewed Git commit SHA")
    parser.add_argument("--output", type=Path, required=True, help="New directory outside the evaluator checkout")
    parser.add_argument("--repo", type=Path, default=ROOT, help="Evaluator repository root")
    args = parser.parse_args(argv)
    try:
        output = export_workspace(args.repo, args.revision, args.output)
        print(f"Exported {args.revision} to {output}")
        print("Answer keys, evaluator documentation, evidence and Git history are excluded.")
        print("Use a separate permission domain; this export alone does not restrict agent access.")
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
