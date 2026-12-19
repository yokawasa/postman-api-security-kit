#!/usr/bin/env python3
"""Validate declarative security test entries and their taxonomy links."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import sys

import yaml
from jsonschema import Draft202012Validator

TEST_ID = re.compile(r"^(?P<family>[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)-[0-9]{3,}$")


def validate(root: Path) -> list[str]:
    errors: list[str] = []
    try:
        schema = json.loads((root / "schema/catalog.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        taxonomy = yaml.safe_load((root / "catalog/taxonomy.yaml").read_text(encoding="utf-8"))
        families = {f["id"] for f in taxonomy["families"]}
    except (OSError, ValueError, yaml.YAMLError, KeyError, TypeError, Exception) as exc:
        return [f"schema or taxonomy error: {exc}"]
    checker = Draft202012Validator(schema)
    paths = sorted((root / "examples/catalog").glob("*.yaml"))
    paths += sorted((root / "catalog/tests").rglob("*.yaml"))
    if not paths:
        return ["no catalog examples or tests found"]
    seen = set()
    for path in paths:
        try:
            entry = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            errors.append(f"{path}: invalid YAML: {exc}")
            continue
        if not isinstance(entry, dict):
            errors.append(f"{path}: expected YAML mapping")
            continue
        for error in checker.iter_errors(entry):
            pointer = ".".join(str(p) for p in error.path) or "$"
            errors.append(f"{path}: {pointer}: {error.message}")
        ident, family = entry.get("id"), entry.get("family")
        if not isinstance(ident, str):
            continue
        if ident in seen:
            errors.append(f"{path}: duplicate ID {ident}")
        seen.add(ident)
        match = TEST_ID.fullmatch(ident)
        if match and match.group("family") != family:
            errors.append(f"{path}: ID prefix does not match family {family}")
        if family not in families:
            errors.append(f"{path}: unknown family {family}")
        if path.name != f"{ident}.yaml":
            errors.append(f"{path}: filename must match {ident}.yaml")
        req = entry.get("requires")
        attack = entry.get("attack")
        if isinstance(req, dict) and isinstance(attack, dict):
            if attack.get("actor") not in req.get("actors", []):
                errors.append(f"{path}: attack actor not in required actors")
        safety = entry.get("safety")
        if isinstance(safety, dict):
            if safety.get("mutates_state") and not safety.get("cleanup"):
                errors.append(f"{path}: state-changing test requires cleanup")
            if safety.get("risk") == "high" and safety.get("production_safe"):
                errors.append(f"{path}: high-risk test cannot be production-safe")
        expected = entry.get("expected")
        if isinstance(expected, dict) and expected.get("decision") == "deny":
            if not expected.get("forbidden_effects"):
                errors.append(f"{path}: denial test requires forbidden_effects")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate catalog schema, entries and taxonomy links")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    root = parser.parse_args().root
    errors = validate(root)
    if errors:
        for error in errors:
            print("ERROR: " + error, file=sys.stderr)
        return 1
    print("Catalog entries: VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
