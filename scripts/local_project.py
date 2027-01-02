"""Private, snapshot-based checkout projects. No credentials or run approvals."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile

from plan_applicability import operations, parse_yaml

STORE = Path(".postman-security")
STATE = STORE / "project.json"
VERSION = 1


class ProjectError(ValueError):
    pass


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reference(path):
    if not path.is_file():
        raise ProjectError("Supply a readable local file.")
    return {"path": str(path), "sha256": fingerprint(path)}


def stale(state):
    changed = []
    for key, ref in state["files"].items():
        path = Path(ref["path"])
        try:
            if not path.is_file() or fingerprint(path) != ref["sha256"]:
                changed.append(key)
        except OSError:
            changed.append(key)
    return changed


def current(state, key):
    return Path(state["files"][key]["path"])


def save(state):
    # Publish a pointer only after every output has been validated and written.
    if stale(state):
        raise ProjectError("Files changed. Restore the recorded versions before retrying.")
    with tempfile.NamedTemporaryFile(mode="w", dir=STORE, delete=False) as temp:
        json.dump(state, temp, indent=2)
        temp.flush()
        os.fsync(temp.fileno())
    try:
        os.replace(temp.name, STATE)
    finally:
        Path(temp.name).unlink(missing_ok=True)


@contextmanager
def project(spec=None):
    if spec is not None:
        STORE.mkdir(mode=0o700, exist_ok=True)
    if STORE.is_symlink() or not STORE.is_dir() or STATE.is_symlink():
        raise ProjectError("Use a private project directory. Run init once or restore the original state.")
    with os.fdopen(os.open(STORE / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if spec is not None:
            if STATE.exists() or any(STORE.glob("snapshot-*")):
                raise ProjectError("Existing project or snapshots. Use status or restore the original state.")
            state = {"version": VERSION, "step": "init", "files": {"spec": reference(spec)}}
            operations(parse_yaml(spec))
            save(state)
        else:
            try:
                state = json.loads(STATE.read_bytes())
                if (type(state["version"]) is not int or state["version"] != VERSION or "spec" not in state["files"]
                        or state["step"] not in ("init", "draft", "review", "skip", "unresolved")
                        or (state["step"] != "init" and "draft" not in state["files"])
                        or (state["step"] == "review" and "reviewed" not in state["files"])):
                    raise ValueError
                stale(state)
            except (KeyError, TypeError, ValueError, OSError, AttributeError) as exc:
                raise ProjectError("Missing or incompatible project. Restore a backup or use the original CLI version.") from exc
        yield state


def status(state):
    changed = stale(state)
    if changed:
        action = "Restore missing or changed files, or start in a separate directory. Prior reports are stale."
    elif state["step"] == "init":
        action = "Run draft to choose who may read a resource."
    elif state["step"] == "review":
        action = "Check readiness for fixtures, isolation and independent permission."
    else:
        action = "Run review to inspect the proposed rule."
    return {"step": state["step"], "files": {k: v["path"] for k, v in state["files"].items()},
            "stale": changed, "execution": "not_authorized", "next_steps": [action]}
