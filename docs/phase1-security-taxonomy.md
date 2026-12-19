# Phase 1 — Security taxonomy and framework registry

Status: implemented as initial curation (not yet a security test catalog).

## Why the sources are separate

`catalog/taxonomy.yaml` contains **project-owned, stable attack families**, not OWASP labels. Each family has a `core` or `planned` scope designation, which expresses implementation priority rather than completion status. OWASP risks, ASVS verification requirements, WSTG testing guidance, ASTF executable reference tests, and MITRE CWE weakness classes have different purposes and are **not equivalent**.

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

### Source verification (2026-12-19, PR #2 review)

All 46 registered identifiers were checked against the primary sources below. No identifiers required removal. This is a manual provenance check, not an assertion of executable coverage. CI checks internal consistency only; it does not contact upstream sources or verify their identifiers.

| Source | Checked identifiers | Primary evidence |
| --- | --- | --- |
| API Top 10 2023 | `API1:2023` through `API10:2023` (10) | [Official 2023 list](https://api-security.owasp.org/editions/2023/en/0x11-t10/) |
| ASVS 5.0.0 | `V8.2.1`–`V8.2.4`, `V8.3.1`, `V8.3.3`, `V8.4.1`, `V4.1.1` (8) | [V8 at v5.0.0](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x17-V8-Authorization.md), [V4 at v5.0.0](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x13-V4-API-and-Web-Service.md) |
| WSTG dated latest snapshot | `WSTG-APIT-01`–`07`, `WSTG-APIT-09` (8) | The individual pages linked below display these IDs; [chapter 16](https://wstg.owasp.org/latest/16-API_Testing/) exists in `latest` |
| ASTF 2.0.2 | `ASTF-API1-2023`–`ASTF-API10-2023`, plus `ASTF-GRAPHQL-2023`, `ASTF-GRPC-2023`, `ASTF-MTLS-2023`, `ASTF-LLM-2023`, `ASTF-INJECTION-2023`, `ASTF-REDOS-2023` (16) | [Official README test-case table at the v2.0.2 commit](https://github.com/OWASP/www-project-api-security-testing-framework/blob/108401a95399865744310778649330ff21e6f302/README.md#test-cases) |
| CWE 5.1 | `CWE-639`, `CWE-862`, `CWE-863`, `CWE-841` (4) | [Version index](https://cwe.mitre.org/data/index.html); individual [639](https://cwe.mitre.org/data/definitions/639.html), [862](https://cwe.mitre.org/data/definitions/862.html), [863](https://cwe.mitre.org/data/definitions/863.html), [841](https://cwe.mitre.org/data/definitions/841.html) pages identified version 5.1 on the verification date |

WSTG pages checked: [01](https://wstg.owasp.org/latest/16-API_Testing/01-Reconnaissance/), [02](https://wstg.owasp.org/latest/16-API_Testing/02-Broken_Object_Level_Authorization/), [03](https://wstg.owasp.org/latest/16-API_Testing/03-Excessive_Data_Exposure/), [04](https://wstg.owasp.org/latest/16-API_Testing/04-Broken_Function_Level_Authorization/), [05](https://wstg.owasp.org/latest/16-API_Testing/05-Authentication_Mechanisms/), [06](https://wstg.owasp.org/latest/16-API_Testing/06-Rate_Limiting_and_Resource_Consumption/), [07](https://wstg.owasp.org/latest/16-API_Testing/07-Mass_Assignment/), [09](https://wstg.owasp.org/latest/16-API_Testing/09-Inbound_Webhooks/). The older stable edition's chapter numbering and GraphQL ID must not be used to interpret this `latest` snapshot.

ASVS `title` values are project-authored summaries of the corresponding requirements, not verbatim official titles. Their meaning was checked against the tagged requirements above. ASTF's registry URL now points to the exact v2.0.2 commit instead of its moving project homepage. WSTG and CWE live URLs can change after this check; recheck them when introducing a new snapshot or version.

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
