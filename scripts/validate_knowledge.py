#!/usr/bin/env python3
"""Validate Phase 1 framework registry, taxonomy and family mappings."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

import yaml

FAMILY_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+$")
FRAMEWORK_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")


def load_yaml(path: Path, errors: list[str]):
    try:
        with path.open(encoding="utf-8") as stream:
            return yaml.safe_load(stream)
    except (OSError, yaml.YAMLError) as exc:
        errors.append(f"{path}: cannot load: {exc}")
        return None


def validate(root: Path) -> list[str]:
    errors: list[str] = []
    taxonomy = load_yaml(root / "catalog/taxonomy.yaml", errors)
    registry = load_yaml(root / "frameworks/registry.yaml", errors)
    if not isinstance(taxonomy, dict) or not isinstance(registry, dict):
        return errors or ["taxonomy and registry must be mappings"]
    if taxonomy.get("schema_version") != "0.1.0":
        errors.append("taxonomy: unexpected schema version")
    if registry.get("schema_version") != "0.1.0":
        errors.append("registry: unexpected schema version")
    domains = set()
    for domain in taxonomy.get("domains", []):
        name = domain.get("id")
        if not isinstance(name, str) or name in domains:
            errors.append(f"duplicate or invalid domain: {name}")
        domains.add(name)
    families = set()
    for family in taxonomy.get("families", []):
        fid = family.get("id")
        if not isinstance(fid, str) or not FAMILY_RE.fullmatch(fid) or fid in families:
            errors.append(f"duplicate or invalid family: {fid}")
        families.add(fid)
        if family.get("domain") not in domains:
            errors.append(f"{fid}: unknown domain")
        if family.get("scope") not in {"core", "planned"}:
            errors.append(f"{fid}: invalid scope")
    if not families:
        errors.append("taxonomy: no families")
    frameworks = {}
    for item in registry.get("frameworks", []):
        fid, version = item.get("id"), item.get("version")
        if not isinstance(fid, str) or not FRAMEWORK_RE.fullmatch(fid):
            errors.append(f"invalid framework ID: {fid}")
            continue
        key = (fid, version)
        if key in frameworks:
            errors.append(f"duplicate framework: {key}")
        frameworks[key] = {"controls": None, "metadata": item}
        if not isinstance(version, str) or not version:
            errors.append(f"{fid}: version required")
        if not str(item.get("source_url", "")).startswith("https://"):
            errors.append(f"{fid}: https source_url required")
        if not item.get("license"):
            errors.append(f"{fid}: provenance/license required")
        if item.get("revision") not in {"fixed-release", "moving-upstream-snapshot"}:
            errors.append(f"{fid}: invalid revision policy")
        source_path = root / str(item.get("controls_file", ""))
        doc = load_yaml(source_path, errors)
        if not isinstance(doc, dict):
            errors.append(f"{fid}: missing controls document")
            continue
        if (doc.get("framework"), doc.get("version")) != key:
            errors.append(f"{source_path}: framework/version mismatch")
        control_ids = [c.get("id") for c in doc.get("controls", [])]
        if not control_ids or len(control_ids) != len(set(control_ids)):
            errors.append(f"{source_path}: empty or duplicate control IDs")
        frameworks[key] = {"controls": set(control_ids), "metadata": item}
    seen_files = set()
    mapping_files = list((root / "mappings").glob("*.yaml"))
    if not mapping_files:
        errors.append("mappings: no mapping files")
    for path in mapping_files:
        doc = load_yaml(path, errors)
        if not isinstance(doc, dict):
            errors.append(f"{path}: invalid mapping")
            continue
        key = (doc.get("framework"), doc.get("version"))
        if key not in frameworks:
            errors.append(f"{path}: unknown framework version {key}")
            continue
        if doc.get("schema_version") != "0.1.0" or doc.get("level") != "family":
            errors.append(f"{path}: invalid mapping schema/level")
        seen_files.add(key)
        controls = frameworks[key]["controls"]
        if controls is None:
            # The controls load error is already recorded; avoid cascading
            # unknown-control errors while still checking mapping metadata.
            continue
        seen_controls = set()
        for link in doc.get("mappings", []):
            control = link.get("control_id")
            if control not in controls:
                errors.append(f"{path}: unknown control {control}")
            if control in seen_controls:
                errors.append(f"{path}: duplicate control mapping {control}")
            seen_controls.add(control)
            family_ids = link.get("family_ids")
            if not isinstance(family_ids, list) or not family_ids or len(family_ids) != len(set(family_ids)):
                errors.append(f"{path}: invalid family list for {control}")
                continue
            for fid in family_ids:
                if fid not in families:
                    errors.append(f"{path}: unknown family {fid}")
            if link.get("relationship") != "related":
                errors.append(f"{path}: Phase 1 relationships must be 'related'")
    for key in frameworks:
        if key not in seen_files:
            errors.append(f"missing mapping file for {key}")
    return errors


def main():
    parser = argparse.ArgumentParser(description="Validate Phase 1 security knowledge")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = validate(args.root)
    if errors:
        print("\n".join("ERROR: " + err for err in errors), file=sys.stderr)
        raise SystemExit(1)
    print("Phase 1 taxonomy, framework registry and family mappings: VALID")


if __name__ == "__main__":
    main()
