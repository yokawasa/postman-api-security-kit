# Extensible API Security Testing Architecture

> Status: **Proposed** · Scope: production-oriented architecture and future framework extension · Project: `postman-api-security-kit`

## 1. Purpose and product boundary

`postman-api-security-kit` turns an OpenAPI specification and explicit security context into executable Postman security tests, a CI/CD execution path, and a transparent coverage report. Its main differentiator is **authorization and business-logic testing**: object ownership, cross-user/cross-tenant access, protected properties, privileged operations, and state-dependent actions.

The project begins as an **independent, unofficial Postman-related proof of concept** with the goal of becoming a practical open-source package. It is not an official Postman product or supported by Postman.

The architecture must allow new testing frameworks and guideline versions to be introduced **without rewriting the core tests or the Postman generator**.

## 2. Architecture diagram

This Mermaid diagram is rendered directly by GitHub. An independently editable source is saved as [`architecture.mmd`](./architecture.mmd).

```mermaid
flowchart TB
  subgraph F["Security Frameworks / Guidelines (versioned)"]
    direction LR
    OW["OWASP<br/>API Top 10 / ASVS / WSTG"]
    NI["NIST"]
    PC["PCI DSS"]
    CI["CIS"]
    CU["Custom"]
  end
  REG["Framework Registry<br/>control IDs, versions, source metadata"]
  MAP["Framework-to-Test Mappings<br/>many-to-many; coverage claims"]
  CAT["API Security Test Catalog<br/>stable IDs, attack intent, prerequisites,<br/>expected behavior, safety metadata"]
  INPUT["OpenAPI Specification<br/>+ Security Profile<br/>+ Test Fixtures"]
  PLAN["Applicability & Test Planner<br/>applicable / needs context / not automatable"]
  GEN["Postman Test Generator"]
  OUT["Postman Collection<br/>Environment Templates<br/>Test Data / Manifest"]
  RUN["Postman CLI / CI/CD"]
  REPORT["Coverage & Results<br/>tested / failed / skipped / untestable"]
  F --> REG --> MAP
  MAP <--> CAT
  CAT --> PLAN
  INPUT --> PLAN
  PLAN --> GEN --> OUT --> RUN --> REPORT
  MAP --> REPORT
  PLAN --> REPORT
  classDef key fill:#fff3ec,stroke:#f26b38,color:#262626,stroke-width:2px
  classDef neutral fill:#f7f7f7,stroke:#777,color:#222
  class CAT key
  class REG,MAP,PLAN,GEN,OUT,RUN,REPORT neutral
```

The arrows from guideline definitions through mappings describe **which requirements each test is intended to cover**. They are not a claim that running a test alone proves full compliance with a standard.

## 3. Separation of responsibilities

### 3.1 Framework registry

The registry contains identifiers, versions, source references, license/provenance metadata, and individual controls or categories for a framework. Initial sources: OWASP API Security Top 10:2023, WSTG and ASVS 5.0; future candidates include NIST, CIS, PCI DSS and user-defined policies.

The registry does not contain executable Postman scripts. Framework versions remain independently addressable: introducing a newer version must not silently rewrite historical mappings or reports.

Not every standard is a list of automatable API checks. For example, governance and organizational controls must be represented without pretending they can be proven by HTTP requests.

### 3.2 Security Test Catalog (the core asset)

The catalog describes **attack scenarios rather than guideline-specific requirements**. Its ID is stable and framework-neutral, for example `AUTHZ-OBJ-001` (cross-user read) rather than `OWASP-API1-001`. Each test defines intent, target characteristics, necessary actors/resources/fixtures, attack steps, observable assertions, execution hazards, and automation requirements.

The catalog is technology-neutral: it does not embed Postman Collection schema or a particular CI provider's YAML. The initial focus is authorization and business logic; new categories can be introduced later.

### 3.3 Framework mappings

Mappings connect a versioned framework control with one or more catalog tests; one test may cover multiple controls, and one control may require several tests. Mapping entries should carry a rationale and evidence scope (`supports`, `partial`, `not_automatable`) rather than implying that a single passing test proves full compliance.

New versions or frameworks can frequently be added as registry entries plus mapping files. If they introduce a genuinely new testable requirement, the catalog and possibly execution capabilities must also be expanded.

### 3.4 OpenAPI + Security Profile + fixtures

OpenAPI provides the machine-readable API surface (paths, operations, parameters, schemas, declared security schemes). It usually does **not** establish which user owns an object, which tenant boundaries must hold, which role may invoke a function, or which business states are valid.

A **Security Profile** supplies that policy intent (actors, roles, ownership, tenant scopes, protected properties and allowed state changes). Fixtures or setup/cleanup instructions supply concrete test identities and resources. Credentials must be loaded at runtime from secrets/environment variables, **never committed to the repository or embedded in a generated Collection**.

### 3.5 Applicability planner and generator

The planner selects tests based on the actual API surface and available context. It must distinguish `applicable`, `context_required`, `not_applicable`, `not_automatable` and `unsafe_without_opt_in`; it must not silently omit tests that are blocked by insufficient context.

For selected tests, the generator produces a Postman Collection, environment **template**, fixture manifest, and CI/CD configuration. Generated requests need deterministic setup, unambiguous expectations, cleanup where possible, and safe defaults. Mutating, resource-heavy, or potentially disruptive checks are disabled by default until explicitly enabled against an authorized environment.

### 3.6 Execution and reports

The initial execution engine is Postman CLI with GitHub Actions. A report records the catalog version, framework mapping versions, applicability decisions, execution evidence, failures and skipped/blocked checks. This enables reports both **by attack family** and **by selected framework**.

A test that passes establishes only the tested observation, not absence of all vulnerabilities. Coverage must never be reported simply as the percentage of passing checks.

## 4. Proposed repository layout

```text
postman-api-security-kit/
├── catalog/                    # framework-independent attack cases
│   ├── authorization/
│   ├── authentication/
│   └── business-logic/
├── frameworks/                 # versioned guideline/control registry
│   ├── owasp/
│   └── custom/
├── mappings/                   # framework-version ↔ catalog test references
├── schemas/                    # catalog, profile, mapping JSON Schemas
├── generator/                  # applicability and output generation
├── postman/                    # Postman-specific renderers/templates
├── ci/                         # GitHub Actions templates
├── examples/                   # safe sample API, profile and fixtures
└── docs/
    ├── roadmap.md
    ├── architecture.md
    └── architecture.mmd
```

This is the **target layout**, not a statement that these directories have already been implemented.

## 5. Example: framework-neutral test and mappings

The following are **illustrative proposals, not yet validated production schemas or verified control-level mappings**.

```yaml
# catalog/authorization/AUTHZ-OBJ-001.yaml
id: AUTHZ-OBJ-001
title: Cross-user object read
family: authorization.object
requires:
  actors: [owner, non_owner]
  ownership_relationship: true
  target_operation: read_by_id
attack:
  actor: non_owner
  object: owner_resource
expected:
  authorization: deny
safety:
  mutating: false
  requires_explicit_target_authorization: true
```

```yaml
# mappings/owasp-api-2023.yaml
framework: owasp-api
version: "2023"
mappings:
  - control_id: "API1:2023"
    test_ids: [AUTHZ-OBJ-001]
    relationship: supports
    rationale: "Checks cross-user object access"
```

```yaml
# mappings/example-custom-1.0.yaml (fictional illustrative framework)
framework: example-custom
version: "1.0"
mappings:
  - control_id: "ACCESS-001"
    test_ids: [AUTHZ-OBJ-001]
    relationship: supports
```

`AUTHZ-OBJ-001` exists once. Adding an applicable second framework changes **mappings**, not the test's stable identity or Postman generator logic.

## 6. Reporting semantics

For each framework control and attack family, the report should distinguish:

| Field | Meaning |
| --- | --- |
| Defined | Catalog tests and framework controls available in selected versions |
| Applicable | Tests relevant to this API and its declared security intent |
| Ready | Applicable tests with sufficient actors, fixtures and policy context |
| Executed | Tests actually run |
| Passed / Failed | Observed assertions, not a compliance certification |
| Blocked / Skipped | Insufficient data, explicit safety restriction, or execution omission |
| Not automatable | Control cannot be validated through the supported automated API tests |

**Execution coverage** can be reported as `executed / applicable` only when the applicability denominator and excluded states are disclosed. **Pass rate** is `passed / executed` and must be shown separately. A high pass rate must not hide untested requirements.

## 7. Initial implementation priorities and future extensions

The initial implementation prioritizes a versioned framework registry and mapping abstraction, starting with OWASP sources. The catalog focuses first on BOLA, BOPLA, BFLA, tenant isolation, broken authentication and selected business-flow attacks. The delivery scope includes OpenAPI 3.x REST support, a Security Profile, Postman Collection generation, GitHub Actions execution and a coverage report. These are initial milestones of an ongoing project, not limitations of a prototype.

Deferred: full support for NIST/CIS/PCI DSS, automatic certification claims, alternate runtime engines, destructive scans without operator consent, and comprehensive business workflow discovery.

**Extension contract:** a new guideline must have a unique ID, pinned version, source/license metadata, explicitly declared controls and mappings to stable catalog IDs. Schema validation should reject unknown IDs and invalid mappings. A future guideline may trigger new catalog tests rather than just a mapping update.

## 8. Content licensing and ownership

Repository source code may be distributed under Apache-2.0 as defined in the root `LICENSE`. That does **not** automatically relicense text or other third-party content from OWASP or other standards bodies. Record provenance, attribution and applicable terms for each imported guideline item. Prefer references, identifiers and independently written test definitions to copying protected prose. Review organizational/IP and brand-use requirements before any eventual transfer to Postman's GitHub organization.

## 9. Planned next steps

Align [roadmap](./roadmap.md) Phase 1 with a versioned framework registry, Phase 2 with stable catalog IDs and mapping schemas, Phase 3 with a first authorization-focused catalog, and later phases with applicability, safe generation and framework-specific reporting. Design and validate a small end-to-end example before growing the catalog to dozens of tests.
