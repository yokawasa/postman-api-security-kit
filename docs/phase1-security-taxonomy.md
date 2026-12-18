# Phase 1 — Security taxonomy and framework registry

Status: implemented as initial curation (not yet a security test catalog).

## Why the sources are separate

`catalog/taxonomy.yaml` contains **project-owned, stable attack families**, not OWASP labels. Each family has an `mvp` or `later` designation. OWASP risks, ASVS verification requirements, WSTG testing guidance, ASTF executable reference tests, and MITRE CWE weakness classes have different purposes and are **not equivalent**.

`frameworks/registry.yaml` identifies each external source and version and links to curated identifiers in `frameworks/**`. `mappings/*.yaml` connects those identifiers to project families. These **family-level relationships** are a discovery aid, not validated test-to-control evidence and not a compliance claim.

## Source versions

| Source | Version | Role | Notes |
| --- | --- | --- | --- |
| OWASP API Security Top 10 | 2023 | Risk categories | Full set of 10 category IDs |
| OWASP ASVS | 5.0.0 | Verification requirements | Curated subset focused on API and authorization |
| OWASP WSTG | latest@2026-12-19 | Testing guidance | **Mutable upstream**, frozen only as a dated ID snapshot; revisit when updating |
| OWASP ASTF | 2.0.2 | Executable test reference | 16 catalog IDs registered; initial mappings cover Top 10 families |
| MITRE CWE | 5.1 | Weakness classification | Curated, non-exhaustive subset |

The WSTG `latest` site is **not an immutable release**. Reports and future mappings must carry the recorded snapshot name and should eventually pin to an upstream commit. The other versions are named releases; identifiers registered here are curated subsets unless stated otherwise.

## Example mapping (family level only)

`owasp-api:2023 / API1:2023` → `AUTHZ-OBJ`, `AUTHZ-TENANT`.

`owasp-asvs:5.0.0 / V8.2.2` → `AUTHZ-OBJ`.

`mitre-cwe:5.1 / CWE-639` → `AUTHZ-OBJ`.

These are **not** equivalent controls. The relationship `related` intentionally avoids saying that every test belonging to the family proves the corresponding control.

## How to validate

```bash
python -m pip install -r requirements-dev.txt
python scripts/validate_knowledge.py
python -m unittest discover -s tests -v
```

CI runs these checks when knowledge files change. The validator rejects duplicate family/control IDs, unknown families or control references, registry version mismatches, missing mappings, and invalid relationships.

## How to add a new framework

Create a versioned entry in `frameworks/registry.yaml`, an identifier file under `frameworks/<organization>/`, and a corresponding `mappings/<id>-<version>.yaml`. Record source, version, license/terms, and revision policy. Use only referenced identifiers and independently authored short labels rather than copying guideline prose. New frameworks can introduce new families if necessary without changing existing family IDs.

## Deferred to Phases 2–3

Phase 2 defines **test-case-level schemas**, stable test IDs and evidence-bearing **test-to-control** mappings. Phase 3 creates ~40–60 actual attack cases. Only then can the system calculate executable/applicable coverage. Phase 1's family relationships must never be counted as completed coverage.

## Licensing

External standards have their own licenses/terms; the repository's Apache-2.0 license does not change those terms. The files here consist of selected identifiers, short independently authored labels, and external source links.
