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

def rows(doc, field, context, errors):
    value = doc.get(field)
    if not isinstance(value, list):
        errors.append(f"{context}: {field} must be a list")
        return []
    result = []
    for row in value:
        if not isinstance(row, dict):
            errors.append(f"{context}: {field} entry must be an object")
        else:
            result.append(row)
    return result


def strings(value):
    return (isinstance(value, list) and bool(value)
            and all(isinstance(item, str) and item.strip() for item in value)
            and len(value) == len(set(value)))


def framework_key(doc, context, errors):
    key = (doc.get("framework"), doc.get("version"))
    if not all(isinstance(item, str) and item.strip() for item in key):
        errors.append(f"{context}: framework and version must be nonempty strings")
        return None
    return key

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
    for row in rows(index, "tests", "catalog", errors):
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
    for f in rows(registry, "frameworks", "registry", errors):
        fid, version, filename = f.get("id"), f.get("version"), f.get("controls_file")
        if not all(isinstance(value, str) and value.strip() for value in (fid, version, filename)):
            errors.append("registry: id, version and controls_file must be nonempty strings")
            continue
        key = (fid, version)
        if key in controls:
            errors.append(f"registry: duplicate framework/version {key}")
            continue
        controls[key] = set()
        doc = read_yaml(root / filename, errors)
        if not isinstance(doc, dict):
            errors.append(f"{filename}: controls document must be an object")
            continue
        if framework_key(doc, filename, errors) != key:
            errors.append(f"{filename}: framework/version mismatch")
        for row in rows(doc, "controls", filename, errors):
            cid = row.get("id")
            if not isinstance(cid, str) or not cid.strip():
                errors.append(f"{filename}: control ID must be a nonempty string")
                continue
            if cid in controls[key]:
                errors.append(f"{filename}: duplicate control {cid}")
            controls[key].add(cid)

    family_links = {}
    for path in sorted((root / "mappings").glob("*.yaml")):
        doc = read_yaml(path, errors)
        if not isinstance(doc, dict):
            errors.append(f"{path}: family mapping must be an object")
            continue
        key = framework_key(doc, path, errors)
        if key is None:
            continue
        if key in family_links:
            errors.append(f"{path}: duplicate family framework/version {key}")
            continue
        family_links[key] = {}
        if key not in controls:
            errors.append(f"{path}: unknown framework/version {key}")
            continue
        if doc.get("schema_version") != "0.1.0" or doc.get("level") != "family":
            errors.append(f"{path}: invalid family mapping metadata")
        for row in rows(doc, "mappings", path, errors):
            cid, families = row.get("control_id"), row.get("family_ids")
            if not isinstance(cid, str) or cid not in controls[key]:
                errors.append(f"{path}: unknown control {cid}")
                continue
            if cid in family_links[key]:
                errors.append(f"{path}: duplicate family control {cid}")
            if not strings(families):
                errors.append(f"{path}: invalid family references for {cid}")
                continue
            if row.get("relationship") != "related":
                errors.append(f"{path}: family relationship must be related")
            family_links[key][cid] = set(families)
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
        key = framework_key(doc, path, errors)
        if key is None:
            continue
        if key in mapped_keys:
            errors.append(f"{path}: duplicate framework/version file {key}")
        mapped_keys.add(key)
        if key not in controls:
            errors.append(f"{path}: unknown framework/version {key}")
            continue
        if doc.get("schema_version") != "0.1.0" or doc.get("level") != "test" or doc.get("review_state") != "provisional":
            errors.append(f"{path}: invalid mapping metadata")
        used_controls = set()
        for m in rows(doc, "mappings", path, errors):
            cid = m.get("control_id")
            if not isinstance(cid, str) or not cid.strip():
                errors.append(f"{path}: control ID must be a nonempty string")
                continue
            if cid in used_controls or cid not in controls[key]:
                errors.append(f"{path}: duplicate or unknown control {cid}")
            used_controls.add(cid)
            tids = m.get("test_ids")
            if not strings(tids):
                errors.append(f"{path}: invalid, empty or duplicate test references for {cid}")
                continue
            rationale = m.get("rationale")
            if m.get("relationship") != "partial" or not isinstance(rationale, str) or len(rationale.strip()) < 20:
                errors.append(f"{path}: each proposed link requires partial scope and rationale")
            for ident in tids:
                if ident not in listed:
                    errors.append(f"{path}: unknown test ID {ident}")
                    continue
                family = listed[ident]["family"]
                if family not in family_links.get(key, {}).get(cid, set()):
                    errors.append(f"{path}: test {ident} family {family} is not mapped to {cid} in Phase 1")
                    continue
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
