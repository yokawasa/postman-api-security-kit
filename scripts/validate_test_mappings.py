#!/usr/bin/env python3
"""Check published catalog index and provisional framework-to-test references."""
from __future__ import annotations
import argparse
from pathlib import Path
import sys
import yaml

def read_yaml(path, errors):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        errors.append(f"{path}: cannot load YAML: {exc}")
        return None

def validate(root: Path) -> list[str]:
    errors = []
    index = read_yaml(root / "catalog/catalog.yaml", errors)
    registry = read_yaml(root / "frameworks/registry.yaml", errors)
    if not isinstance(index, dict) or not isinstance(registry, dict):
        return errors or ["catalog index and framework registry must be mappings"]
    if index.get("schema_version") != "0.1.0" or index.get("catalog_version") != "0.1.0":
        errors.append("catalog: invalid schema or catalog version")
    listed = {}
    seen_paths = set()
    for row in index.get("tests", []):
        if not isinstance(row, dict):
            errors.append("catalog: invalid test index entry")
            continue
        ident, family, path = row.get("id"), row.get("family"), row.get("path")
        if not all(isinstance(x, str) for x in (ident,family,path)):
            errors.append(f"catalog: invalid index fields {row}")
            continue
        if ident in listed or path in seen_paths:
            errors.append(f"catalog: duplicate ID or path {ident}")
        listed[ident] = row
        seen_paths.add(path)
        expected_path = f"catalog/tests/{ {'AUTHZ':'authorization','AUTHN':'authentication','BIZ':'business-logic','DATA':'data-exposure'}.get(family.split('-')[0],'unknown')}/{ident}.yaml"
        if path != expected_path:
            errors.append(f"catalog: incorrect path for {ident}")
        entry = read_yaml(root / path, errors)
        if not isinstance(entry, dict) or (entry.get("id"),entry.get("family")) != (ident,family):
            errors.append(f"catalog: index mismatch for {ident}")
    actual = {p.relative_to(root).as_posix() for p in (root / "catalog/tests").rglob("*.yaml")}
    if actual != seen_paths:
        errors.append(f"catalog: missing/unindexed files {sorted(actual ^ seen_paths)}")
    controls = {}
    for f in registry.get("frameworks", []):
        doc = read_yaml(root / f["controls_file"], errors)
        if isinstance(doc, dict):
            controls[(f["id"],f["version"])] = {row["id"] for row in doc.get("controls", [])}
    mapped = set()
    paths = list((root / "mappings/tests").glob("*.yaml"))
    if not paths:
        errors.append("mappings/tests: no test mappings")
    mapped_keys = set()
    for path in paths:
        doc = read_yaml(path,errors)
        if not isinstance(doc, dict):
            errors.append(f"{path}: mapping must be an object")
            continue
        key = (doc.get("framework"),doc.get("version"))
        if key in mapped_keys:
            errors.append(f"{path}: duplicate framework/version file {key}")
        mapped_keys.add(key)
        if key not in controls:
            errors.append(f"{path}: unknown framework/version {key}")
            continue
        if doc.get("schema_version") != "0.1.0" or doc.get("level") != "test" or doc.get("review_state") != "provisional":
            errors.append(f"{path}: invalid mapping metadata")
        used_controls = set()
        for m in doc.get("mappings", []):
            cid = m.get("control_id")
            if cid in used_controls or cid not in controls[key]:
                errors.append(f"{path}: duplicate or unknown control {cid}")
            used_controls.add(cid)
            tids = m.get("test_ids")
            if not isinstance(tids,list) or not tids or len(tids) != len(set(tids)):
                errors.append(f"{path}: empty or duplicate test references for {cid}")
                continue
            if m.get("relationship") != "partial" or len(str(m.get("rationale","")).strip()) < 20:
                errors.append(f"{path}: each proposed link requires partial scope and rationale")
            for ident in tids:
                if ident not in listed:
                    errors.append(f"{path}: unknown test ID {ident}")
                mapped.add(ident)
    if not listed:
        errors.append("catalog: no published tests")
    if set(listed) - mapped:
        errors.append(f"catalog: unmapped published test IDs {sorted(set(listed)-mapped)}")
    return errors

def main() -> int:
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[1])
    errors=validate(parser.parse_args().root)
    if errors:
        for err in errors: print("ERROR: "+err,file=sys.stderr)
        return 1
    print("Catalog index and control-to-test mappings: VALID")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
