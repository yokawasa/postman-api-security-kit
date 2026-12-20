# Extensible API Security Testing Architecture

> Status: **Foundation implemented; Agent Skill integration planned** · Scope: present components and next design · Project: `postman-api-security-kit`

## 1. Purpose and product boundary

`postman-api-security-kit` aims to make API security testing accessible to **API developers without specialized authorization expertise**. The primary user experience is a portable **Agent Skill** used through Claude Code or Codex: the LLM explains candidate risks and asks for missing facts, while deterministic tools validate the confirmed policy and generate and run Postman security tests. The foundation already supports OpenAPI planning, Security Profile validation, one executable BOLA scenario, Postman CLI and CI reporting. The Skill interface itself is **planned, not yet implemented**. Its main differentiator is **authorization and business-logic testing**: object ownership, cross-user/cross-tenant access, protected properties, privileged operations, and state-dependent actions.

The project is an **independent, unofficial Postman-related open-source package**. It is not an official Postman product or supported by Postman.

The architecture must allow new testing frameworks and guideline versions to be introduced **without rewriting the core tests or the Postman generator**.

## 2. Architecture diagram

This Mermaid diagram is rendered directly by GitHub. An independently editable source is saved as [`architecture.mmd`](./architecture.mmd).

```mermaid
flowchart TB
  DEV["API developer<br/>describes the testing goal"]
  AGENT["Claude Code / Codex<br/>LLM conversation"]
  SKILL["Agent Skills: api-security-testing<br/>shared SKILL.md + references"]
  OAS["OpenAPI specification<br/>(untrusted input)"]
  CAT["Security Test Catalog<br/>stable attack test IDs"]
  PLAN["Deterministic OpenAPI planner<br/>candidate operations + unknowns"]
  Q["Plain-language clarification<br/>ownership, roles, tenants, flows"]
  PROFILE["Proposed Security Profile<br/>unknown / reviewed fields"]
  REVIEW["Developer confirmation<br/>authorization + fixture facts"]
  VALID["Deterministic validation<br/>schema, policies, safety gates"]
  GEN["Postman generator<br/>Catalog-driven assertions"]
  OUT["Collection + blank environment<br/>generation manifest"]
  EXEC["Explicit execution approval<br/>Postman CLI / CI"]
  REPORT["Observed execution + coverage report"]
  REG["Versioned security frameworks<br/>OWASP / ASVS / WSTG / CWE"]
  MAP["Framework ↔ test mappings"]
  DEV --> AGENT --> SKILL
  OAS --> PLAN
  CAT --> PLAN
  SKILL --> PLAN
  PLAN --> Q
  AGENT <--> Q
  Q --> PROFILE --> REVIEW --> VALID
  SKILL --> VALID
  PLAN --> VALID
  VALID --> GEN
  CAT --> GEN
  GEN --> OUT --> EXEC --> REPORT
  REG --> MAP
  CAT --> MAP --> REPORT
  REPORT --> AGENT
  classDef highlighted fill:#fff3ec,stroke:#f26b38,color:#262626,stroke-width:2px
  classDef trusted fill:#eef5ff,stroke:#4767a4,color:#202a40
  classDef human fill:#f1fff1,stroke:#3b8a55,color:#152d1b
  class CAT,SKILL highlighted
  class PLAN,VALID,GEN,EXEC trusted
  class DEV,REVIEW human
```

The diagram depicts the **intended Agent Skill integration**, not proof that the Skill is implemented today. The current deterministic core remains directly usable by CLI. LLM-facing data (including OpenAPI descriptions and response samples) is untrusted: it may inform questions but cannot override authorization approval or execution gates. The arrows from guideline definitions through mappings describe **which requirements each test is intended to cover**. They are not a claim that running a test alone proves full compliance with a standard.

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

### 3.5 LLM agent and portable Agent Skill (planned)

The **Agent Skill** is the default beginner-facing integration. It supplies *procedural instructions* to an existing coding agent (Claude Code or Codex): discover OpenAPI candidates, ask developers targeted plain-language questions, draft a Security Profile, require explicit human review, invoke existing validation/generation commands, and explain observed results. It is **not a new authorization authority** and does not need a custom UI or MCP server to function.

The LLM is responsible for semantic interpretation, conversational clarification, producing a *proposed* profile and human-readable explanations. It may suggest that an operation is owner-only, but only developer-confirmed rules may be used in a `ready` binding. The LLM **must not** bypass schema validation, forge fixture verification, execute API requests without appropriate approval, or write test JavaScript as a replacement for the catalog-driven generator.

Canonical, versioned Agent Skills instructions should live in `.agents/skills/api-security-testing/SKILL.md`; Claude Code may require a project-local `.claude/skills/` entry or a documented installation copy/symlink. Treat discoverability as an integration test for each client rather than assuming identical paths. The Skill may contain supporting `references/` and small adapters that **invoke existing CLI scripts**, without duplicating security rules in model prompts.

The Skill should separate three kinds of evidence: facts inferred from OpenAPI structure, natural-language interpretations awaiting developer confirmation, and deterministic validation/execution observations. All model-visible input from schemas, documentation and live API responses must be treated as **untrusted data**, including possible prompt-injection instructions. Do not pass tokens, personal data, or live resource IDs to the model by default.

See the [Agent Skills design contract](./agent-skills-design.md) for the proposed workflow, integration points, evaluation cases, and security boundaries.

### 3.6 Applicability planner and generator

The planner reports current structural statuses such as `candidate`, `context_required`, `flow_required`, and `no_structural_match`. After an operator-reviewed Security Profile is provided, the refinement tool reports per-binding `blocked`, `ready`, or explicitly reviewed `not_applicable`. These are distinct from execution success. The Skill cannot turn structural guesses into verified policy or claim unsupported cases are applicable.

For selected, supported tests, the generator produces a Postman Collection, blank environment **template**, and generation manifest; today the executable template covers `AUTHZ-OBJ-001` only. Generated requests need deterministic setup, unambiguous expectations, cleanup where possible, and safe defaults. Mutating, resource-heavy, or potentially disruptive checks are disabled by default until explicitly enabled against an authorized environment.

### 3.7 Execution and reports

The initial execution engine is Postman CLI with GitHub Actions. The existing execution wrapper records CLI/JUnit assertion counts independently of the generated manifest. Richer per-test-ID execution evidence and framework-specific coverage remain future work; the LLM must not infer executed-scenario coverage from JUnit totals. This enables reports both **by attack family** and **by selected framework**.

A test that passes establishes only the tested observation, not absence of all vulnerabilities. Coverage must never be reported simply as the percentage of passing checks.

## 4. Proposed repository layout

```text
postman-api-security-kit/
├── .agents/skills/             # planned canonical Agent Skills instructions
│   └── api-security-testing/
│       ├── SKILL.md
│       └── references/
├── .claude/skills/             # planned Claude Code discovery bridge
├── catalog/                    # framework-independent attack cases
│   ├── authorization/
│   ├── authentication/
│   └── business-logic/
├── frameworks/                 # versioned guideline/control registry
│   ├── owasp/
│   └── custom/
├── mappings/                   # framework-version ↔ catalog test references
├── schemas/                    # catalog, profile, mapping JSON Schemas
├── scripts/                    # existing deterministic planner/validator/generator
├── postman/                    # Postman-specific renderers/templates
├── ci/                         # GitHub Actions templates
├── examples/                   # safe sample API, profile and fixtures
└── docs/
    ├── agent-skills-design.md
    ├── roadmap.md
    ├── architecture.md
    └── architecture.mmd
```

This is a **mixed current and planned** layout. In particular, the Skill directories are not implemented yet; existing execution code resides in `scripts/`.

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

The **next implementation priorities** are a portable, Claude Code/Codex-tested Agent Skill, safe question-driven Security Profile completion, fixture preflight, broader catalog-backed Postman generation, and cross-agent evaluation. The deterministic core remains independently callable via CLI. Historical implementation began with a versioned framework registry and OWASP mappings. The catalog focuses first on BOLA, BOPLA, BFLA, tenant isolation, broken authentication and selected business-flow attacks. The delivery scope includes OpenAPI 3.x REST support, a Security Profile, Postman Collection generation, GitHub Actions execution and a coverage report. These are initial milestones of an ongoing project, not limitations of a prototype.

Deferred: full support for NIST/CIS/PCI DSS, automatic certification claims, alternate runtime engines, destructive scans without operator consent, and comprehensive business workflow discovery.

**Extension contract:** a new guideline must have a unique ID, pinned version, source/license metadata, explicitly declared controls and mappings to stable catalog IDs. Schema validation should reject unknown IDs and invalid mappings. A future guideline may trigger new catalog tests rather than just a mapping update.

## 8. Content licensing and ownership

Repository source code may be distributed under Apache-2.0 as defined in the root `LICENSE`. That does **not** automatically relicense text or other third-party content from OWASP or other standards bodies. Record provenance, attribution and applicable terms for each imported guideline item. Prefer references, identifiers and independently written test definitions to copying protected prose. Review organizational/IP and brand-use requirements before any eventual transfer to Postman's GitHub organization.

## 9. Planned next steps

The next phase is **Phase 8: portable Agent Skill and first guided BOLA workflow**, followed by deterministic profile/fixture interfaces (Phase 9), expanded authorization templates (Phase 10), and cross-agent evaluations plus documentation (Phase 11). Full details and acceptance criteria live in the [roadmap](./roadmap.md).

For current usage, start with the [documentation index](./README.md) and [Getting Started](./user-guide/getting-started.md). The [roadmap](./roadmap.md) retains the historical implementation milestones and future extensions; it is not the user documentation structure.
