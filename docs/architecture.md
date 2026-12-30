# Extensible API Security Testing Architecture

> Status: **Foundation implemented; Agent Skill integration planned** · Scope: present components and next design · Project: `postman-api-security-kit`

## 1. Purpose and product boundary

`postman-api-security-kit` aims to make API security testing accessible to **API developers without specialized authorization expertise**. The proposed primary experience uses a portable **Agent Skill** with Claude Code or Codex. The LLM explains candidate risks and asks for missing facts; existing deterministic tools validate declared policy fields and render tests. **Human-approval provenance and target-bound execution permission are not currently enforced independently of the agent.** The initial Agent Skill package and structured proposal interface are implemented; repeated real-client evaluation remains outstanding.

The project's security focus is **authorization and business-logic testing**: object ownership, cross-user/cross-tenant access, protected properties, privileged operations and state-dependent actions. The current foundation supports OpenAPI planning, Security Profile validation, seven executable GET scenarios (path/query BOLA, cross-tenant read, tenant list scope, two field checks and a role check), Postman CLI and CI reporting.

The project is an **independent, unofficial Postman-related open-source package**. It is not an official Postman product or supported by Postman.

The architecture must allow new testing frameworks and guideline versions to be introduced **without rewriting the core tests or the Postman generator**.

## 2. Architecture diagrams

The first diagram shows the **proposed Agent Skill interaction**. Its editable Mermaid source is [`architecture.mmd`](./architecture.mmd). The second diagram retains the framework-neutral security knowledge and extensibility model in [`framework-architecture.mmd`](./framework-architecture.mmd).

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
  VALID["Deterministic validation<br/>schema + declared profile flags"]
  GEN["Postman generator<br/>Catalog-driven assertions"]
  OUT["Collection + blank environment<br/>generation manifest"]
  EXEC["Execution approval (planned independent gate)<br/>Postman CLI / CI"]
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

The diagram depicts the **intended Agent Skill integration**, not proof that the Skill is implemented today. The current deterministic core remains directly usable by CLI. LLM-facing data (including OpenAPI descriptions and response samples) is untrusted: it may inform questions but must not override human intent. **Today, authorization flags and execution approval are not independently authenticated; the Skill can request approval but cannot enforce it against an agent with shell access.** The arrows from guideline definitions through mappings describe **which requirements each test is intended to cover**. They are not a claim that running a test alone proves full compliance with a standard.

### Framework-neutral security knowledge and extension model

```mermaid
flowchart TB
  subgraph F["Security frameworks and guidelines (versioned)"]
    OW["OWASP API Top 10 / ASVS / WSTG"]
    NI["NIST"]
    PCI["PCI DSS"]
    CUSTOM["Custom"]
  end
  REG["Framework registry<br/>versions and control identifiers"]
  MAP["Framework-to-test mappings<br/>many-to-many + evidence scope"]
  CAT["Security Test Catalog<br/>stable framework-neutral IDs"]
  OAS["OpenAPI + reviewed Security Profile<br/>+ fixture references"]
  PLAN["Applicability planner"]
  GEN["Deterministic Postman generator"]
  RUN["Postman CLI / CI"]
  RESULTS["Execution observations<br/>and honest coverage"]
  F --> REG --> MAP
  MAP <--> CAT
  CAT --> PLAN
  OAS --> PLAN
  PLAN --> GEN --> RUN --> RESULTS
  MAP --> RESULTS
  classDef key fill:#fff3ec,stroke:#f26b38,color:#262626,stroke-width:2px
  class CAT key
```

Framework mappings remain independent of the test catalog: adding a guideline version should not require rewriting existing tests or the Postman renderer. Proposed framework support does not imply currently implemented coverage.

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

### 3.5 LLM agent and portable Agent Skill (initial implementation)

The **Agent Skill** is the default beginner-facing integration. It supplies *procedural instructions* to an existing coding agent (Claude Code or Codex): discover OpenAPI candidates, ask developers targeted plain-language questions, draft a Security Profile, require explicit human review, invoke existing validation/generation commands, and explain observed results. It is **not a new authorization authority** and does not need a custom UI or MCP server to function.

The LLM is responsible for semantic interpretation, conversational clarification, producing a *proposed* profile and human-readable explanations. It may suggest that an operation is owner-only, but intended access rules require developer confirmation. The current `ready` status checks profile declarations, **not authenticated provenance of confirmation**. The Skill must instruct the LLM not to bypass validation, forge fixture verification, execute API requests without approval or write substitute test assertions. **Those Skill instructions are not an enforcement mechanism when the agent can edit files and run shell commands.** Remote execution must eventually be guarded by an independent target-bound approval check.

Canonical, versioned Agent Skills instructions should live in `.agents/skills/api-security-testing/SKILL.md`; Claude Code may require a project-local `.claude/skills/` entry or a documented installation copy/symlink. Treat discoverability as an integration test for each client rather than assuming identical paths. The Skill may contain supporting `references/` and small adapters that **invoke existing CLI scripts**, without duplicating security rules in model prompts.

The Skill should separate three kinds of evidence: facts inferred from OpenAPI structure, natural-language interpretations awaiting developer confirmation, and deterministic validation/execution observations. All model-visible input from schemas, documentation and live API responses must be treated as **untrusted data**, including possible prompt-injection instructions. Do not intentionally pass tokens, personal data or live resource IDs to the model; however, an agent with shell/environment access can potentially read such values from files or CLI output. Plan isolation and redaction at the runtime boundary rather than claiming confidentiality from instructions alone.

See the [Agent Skills design contract](./agent-skills-design.md) for the proposed workflow, integration points, evaluation cases, and security boundaries.

### 3.6 Human approval and execution enforcement (Phase 9 primitives implemented)

`authorization_confirmed` and `fixture_status` remain editable declarations; the schema/semantic validator cannot establish who entered them. Phase 9 adds two **separate** interfaces:

- `scripts/profile_review.py` reports declarative readiness and safely merges only non-conflicting proposed additions into a **new** file, preserving existing confirmed rules and verified fixtures.
- `scripts/execution_approval.py` builds an unsigned review request containing the reviewed Security Profile digest, exact Collection/environment/manifest digests, canonical target origin, GET-only scope, fixture scope and expiry. An operator-controlled Ed25519 signing service can sign the request. The runner verifies signatures and matching bytes **before** launching Postman, rejecting unsigned real-target invocations by default.

**This is not yet an independent authorization boundary against an unrestricted agent.** A shell-enabled agent could bypass the runner by invoking Postman directly, or sign its own request if it can control the signing private key or trusted verifier. The signer and trusted public-key configuration must therefore be protected **outside the agent's permissions**, and outbound network access must be restricted to a separately controlled execution worker. That deployment, identity-bound approval issuance and replay protection are still outstanding. The Agent Skill remains limited to the synthetic localhost demonstration for execution.

### 3.7 Applicability planner and generator

The planner reports current structural statuses such as `candidate`, `context_required`, `flow_required`, and `no_structural_match`. After an operator-reviewed Security Profile is provided, the refinement tool reports per-binding `blocked`, `ready`, or explicitly reviewed `not_applicable`. These are distinct from execution success. The Skill cannot turn structural guesses into verified policy or claim unsupported cases are applicable.

For selected, supported tests, the generator produces a Postman Collection, blank environment **template**, and generation manifest; the executable templates cover `AUTHZ-OBJ-001`, `AUTHZ-OBJ-004`, `AUTHZ-TENANT-001`, `AUTHZ-TENANT-003`, `AUTHZ-PROP-005`, `AUTHZ-PROP-006` and `AUTHZ-FUNC-008`. Generated requests need deterministic setup, unambiguous expectations, cleanup where possible, and safe defaults. Mutating, resource-heavy, or potentially disruptive checks are disabled by default until explicitly enabled against an authorized environment.

### 3.8 Execution and reports

The initial execution engine is Postman CLI with GitHub Actions. The existing execution wrapper records CLI/JUnit assertion counts independently of the generated manifest. Richer per-test-ID execution evidence and framework-specific coverage remain future work; the LLM must not infer executed-scenario coverage from JUnit totals. This enables reports both **by attack family** and **by selected framework**.

A test that passes establishes only the tested observation, not absence of all vulnerabilities. Coverage must never be reported simply as the percentage of passing checks.

## 4. Proposed repository layout

```text
postman-api-security-kit/
├── .agents/skills/api-security-testing/  # CURRENT canonical Agent Skill
│   ├── SKILL.md
│   └── references/
├── .claude/skills/                    # CURRENT Claude Code discovery bridge
├── catalog/                           # CURRENT framework-neutral test definitions
├── frameworks/                        # CURRENT versioned framework registry
├── mappings/                          # CURRENT framework/test mappings
├── schema/                            # CURRENT JSON Schemas
├── scripts/                           # CURRENT planner, validator, generator, runner
├── .github/workflows/                 # CURRENT CI checks and BOLA demonstration
├── examples/demo/                     # CURRENT synthetic protected/vulnerable API
└── docs/                              # CURRENT docs; planned Skill design lives here
    ├── agent-skills-design.md
    ├── architecture.md
    ├── architecture.mmd
    ├── framework-architecture.mmd
    └── roadmap.md
```

The layout labels **CURRENT** directories that exist and **PLANNED** Skill paths that have not been implemented. It intentionally does not list non-existent `postman/`, `ci/` or `schemas/` directories.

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

The next phase is **Phase 8: portable Agent Skill, minimum structured CLI feedback and a small evaluation harness**, with remote execution restricted pending an independent approval gate. Phase 9 adds verified human-approval provenance, target-bound execution enforcement and broader profile/fixture interfaces, expanded authorization templates (Phase 10), and cross-agent evaluations plus documentation (Phase 11). Full details and acceptance criteria live in the [roadmap](./roadmap.md).

For current usage, start with the [documentation index](./README.md) and [Getting Started](./user-guide/getting-started.md). The [roadmap](./roadmap.md) retains the historical implementation milestones and future extensions; it is not the user documentation structure.
