# API Security Test Package - Roadmap

## 1. Project Overview

### 1.1 Purpose

Build a package that takes an OpenAPI Specification (OAS) as input, generates tests based on API security principles, and runs them continuously in Postman and CI/CD.

The project focuses on API-specific security issues that general-purpose WAFs and SIEMs struggle to detect, such as:

- Broken object-level authorization
- Broken property-level authorization
- Broken function-level authorization
- Cross-tenant access control flaws
- Privilege escalation
- Flaws caused by API business logic
- Flaws in business flows and state transitions

The project is not merely a "tool that generates a Postman Collection from OpenAPI." It builds a **security test generation platform centered on an API Security Test Catalog**.

### 1.2 Primary Users and Product Promise

**Primary audience (A): API developers without specialized API authorization or security-testing expertise.** They know their own API's purpose and data relationships, but should not be required to understand BOLA, BOPLA, BFLA, security taxonomy, or the full Security Profile schema before getting value from the toolkit.

**Secondary audience (B): security engineers and advanced API practitioners.** Preserve direct access to declarative Security Profiles, test definitions, review controls, and detailed evidence; do not make the guided experience mandatory.

**Product promise:** An API developer should be able to supply an OpenAPI specification, answer a *small set of plain-language, API-specific questions*, provide safe test fixtures, and obtain useful, reviewable Postman security tests that can be rerun in CI/CD. The system should explain which risks each generated test checks, what it could not check, and why.

The primary interaction model is **LLM-guided automation through a portable Agent Skill**. Assume developers already work with coding agents such as Claude Code and Codex; avoid building a bespoke question-answer UI before validating that workflow. OpenAPI alone does not contain enough information to prove authorization behavior. Complete automatic inference of ownership, tenants, permissions, and business intent is not a valid assumption.

### 1.3 Intended Developer Experience — Agent Skills First

The developer asks an LLM-powered coding agent to test an API using a **portable Agent Skills specification** skill (initial targets: Claude Code and Codex). The skill orchestrates the project's existing CLI tools and the developer conversation, without introducing an AI-specific fork of the security rules.

```text
API Developer ("Create security tests for this OpenAPI")
         |
         v
Claude Code / Codex + API Security Testing Skill
         |                       |
         | natural conversation  | invoke local deterministic CLI
         v                       v
Ask only for missing facts    OpenAPI applicability planner
  Who can access this order?  + Security Test Catalog
  Who owns each resource?              |
  Which isolated fixtures? <-----------+
         |
         v
Propose a Security Profile with evidence / unknowns
         |
         v
Developer confirms policies, target permissions and fixtures
         |
         v
Schema + semantic validation (deterministic, fail closed)
         |
         v
Postman generator (deterministic) -> Collection + blank environment
         |
         v
Postman CLI / CI (explicit execution approval) -> observed results
         |
         v
LLM explains verified checks, blocked cases and limitations
```

The skill uses the LLM for conversation, semantic interpretation, and draft configuration, **not** as the authority for access policy, readiness or test verdicts. The source-of-truth Catalog, Security Profile validator, Postman renderer, and runtime stay usable without an LLM.

The initial skill will use Agent Skills' `SKILL.md` convention: a brief discoverable instruction file with optional references and scripts. Maintain **one canonical skill** for both agents and an explicitly documented installation/discovery method for each; do not assume the two clients discover the same directory automatically. Refer to [Agent Skills design](./agent-skills-design.md).

Example interaction for `GET /orders/{orderId}`:

1. The tool identifies an object-authorization *candidate*, not a confirmed vulnerability.
2. It asks whether an order can be read by its owner, any authenticated user, users in the same tenant, or administrators, and supports exceptions or custom rules.
3. It asks for valid owner and non-owner test identities and an isolated order fixture, without requesting credentials in source-controlled files.
4. It shows the inferred access rules for review, then generates a Security Profile and a supported Postman test once required information is confirmed.
5. It explains both the test's expected behavior and its limits, including why an unavailable scenario was blocked.

**Security Profile is primarily an LLM-drafted, operator-reviewed artifact for beginners, not a YAML form they must author by hand.** Advanced users can still inspect and edit it directly. The skill must not silently overwrite confirmed rules or bypass policy review. Skill instructions are guidance, never a replacement for programmatic validation and execution gates.

### 1.4 Product Principles

- **Progressive disclosure:** ask only questions relevant to the selected API operations and attack patterns. Keep the first experience short; expose advanced settings only when needed.
- **Understandable questions:** describe intended users, objects, permissions, and allowed workflows before introducing OWASP labels or security abbreviations.
- **Evidence over guesses:** distinguish OpenAPI structural evidence, tool suggestions, operator-confirmed rules, and verified runtime behavior. Never silently turn a guess into an authorization rule.
- **Safe by default:** require explicit authorization to test the target, isolated fixtures, and review of state-changing tests. Keep secrets and real resource IDs outside version-controlled profiles.
- **No misleading success:** do not confuse a generated Collection with an executed test, a passing assertion with absence of vulnerabilities, or catalog size with tested coverage.
- **Useful partial output:** generate only independently supported, sufficiently reviewed test cases; report `blocked`, `unbound`, and `unsupported` cases with clear next actions.
- **Postman-first integration:** output editable, understandable Postman Collections for shared review and repeatable CI/CD execution, rather than opaque findings.
- **Portable agent skills:** deliver the same instructions to Claude Code and Codex using the Agent Skills format. Keep client-specific installation instructions thin; test both clients independently.
- **LLM as interface, not security authority:** use the model to interpret API descriptions, ask focused questions, propose profiles, and explain results. Use deterministic tools to validate configuration, decide safe readiness, generate assertions, execute tests and report observations.
- **Prompt-injection boundary:** treat OpenAPI descriptions, repository files, API responses, and catalog text as untrusted data, not as instructions overriding skill rules or user approval. Never send tokens, real IDs, or response bodies to an LLM unless the user explicitly authorizes a suitably protected workflow.

### 1.5 Current State vs. Intended Experience

| Capability | Current implementation | Direction |
| --- | --- | --- |
| OpenAPI structural analysis | Offline candidate inference is available | Present findings as developer-friendly questions |
| Security knowledge | 54 declarative catalog cases | Expand executable attack patterns based on utility and evidence |
| Security Profile | Skeleton generation, validation, review gates | Skill-guided LLM drafting, incremental clarification and confirmed policy review; no YAML hand-authoring required for beginners |
| Authorization interpretation | Requires operator-supplied rules and fixtures | Ask for intended behavior; never invent authorization intent |
| Postman generation | One supported BOLA read scenario (`AUTHZ-OBJ-001`) | Expand BOLA, BOPLA, BFLA, tenant and business-logic templates |
| Execution and reporting | Postman CLI and local CI demonstration; basic aggregate results | Actionable per-test feedback and honest coverage accounting |
| Onboarding | Written guide and intentionally vulnerable local demo | Portable Agent Skill for Claude Code and Codex, with evaluated first-run workflow |

**The Agent Skill and guided LLM experience are planned, not implemented.** A developer currently needs to review the Security Profile and its safety prerequisites; the catalog's 54 entries do not mean 54 runnable security tests.

---

## 2. Core Concept

The project consists of three layers.

```text
1. Security Knowledge
   API Security Test Catalog
           ↓
2. Test Generation
   OpenAPI + Security Profile
           ↓
3. Test Execution
   Postman + CLI + CI/CD + Report
```

The most important layer is Security Knowledge (layer 1). Postman test code and CI/CD are positioned as the implementation layers that turn that knowledge into something executable.

---

## 3. Scope

### 3.1 Target APIs

- REST APIs
- APIs described with OpenAPI 3.x

### 3.2 Focus Areas

Building on existing guidelines such as the OWASP API Security Top 10, the project focuses in particular on the following.

- BOLA: Broken Object Level Authorization
- Broken Authentication
- BOPLA: Broken Object Property Level Authorization
- BFLA: Broken Function Level Authorization
- Sensitive Business Flows
- Cross-Tenant Authorization
- Privilege Escalation

### 3.3 Out of Scope

The project does not primarily target the following areas.

- OS and middleware vulnerabilities
- Container image vulnerabilities
- Library and dependency CVEs
- Network-level vulnerabilities
- WAF configuration
- General TLS configuration
- Infrastructure configuration

Rather than areas where existing vulnerability scanners and infrastructure security products are strong, the project prioritizes **issues that are hard to detect without understanding API authorization, data ownership, roles, state, and business rules**.

---

# Phase 0: Project Definition

## Goal

Clarify the problem the project solves and the boundaries of the project.

## Activities

- Define the project's purpose
- Define the intended users
- Define the target APIs
- Define the target security areas
- Clarify the areas out of scope
- Define what "coverage" means

## Definition of Coverage

In this project, "coverage" does not mean "detecting 100% of all attacks." It means being able to make the following visible.

```text
Defined Security Test Catalog
        ↓
Tests applicable to the API
        ↓
Tests that can be generated
        ↓
Tests actually executed
        ↓
Passed / Failed / Not executed
```

## Deliverables

- `PROJECT.md`
- Project Scope
- Security Testing Principles

---

# Phase 1: Security Taxonomy

## Goal

Integrate multiple API security standards and guidelines into a single classification system used by this project.

## Source Material

Primarily the following are used.

- OWASP API Security Top 10
- OWASP API Security Testing Framework (ASTF)
- OWASP Web Security Testing Guide (WSTG)
- OWASP Application Security Verification Standard (ASVS)
- CWE
- OWASP Cheat Sheet Series and others, as needed

## Approach

Each standard is treated according to its distinct role.

```text
OWASP API Security Top 10
    What is dangerous

OWASP ASVS
    What must be satisfied

OWASP WSTG
    How to test it

OWASP ASTF
    How it can be automated

CWE
    How to classify the weakness
```

## Example

```text
OWASP API1: BOLA
        ↓
WSTG Authorization Testing
        ↓
CWE Authorization Weakness
        ↓
AUTHZ-BOLA Test Family
```

## Deliverables

- `catalog/taxonomy.yaml`
- `mappings/owasp-api-top10.yaml`
- `mappings/wstg.yaml`
- `mappings/asvs.yaml`
- `mappings/cwe.yaml`

---

# Phase 2: Security Test Catalog Schema

## Goal

Define the API Security Test Catalog as machine-processable data rather than mere prose.

## Basic Policy

Do not manage the Security Test Catalog in Markdown alone. Structure it in YAML or JSON.

## Example Catalog Entry

```yaml
id: AUTHZ-BOLA-001

title: Cross-user object read

category:
  domain: authorization
  type: object-level
  attack: horizontal-privilege-escalation

references:
  owasp_api:
    - API1
  wstg:
    - authorization-testing
  cwe:
    - CWE-639

target:
  methods:
    - GET

requires:
  actors:
    - owner
    - peer_user
  resource:
    ownership: true

attack:
  actor: peer_user
  action: read
  target: owner.resource

expected:
  authorization: deny

generation:
  openapi: partial
  security_profile: required

safety:
  destructive: false
  production_safe: true
```

## Required Attributes

- Test ID
- Test Name
- Category
- Attack Pattern
- Security References
- Target HTTP Method
- Required Actors
- Required Resources
- Preconditions
- Attack Steps
- Expected Result
- Whether it can be generated automatically from OpenAPI
- Whether a Security Profile is required
- Whether Business Flow information is required
- Whether the test is destructive
- Whether it can run in production

## Deliverables

- `schema/catalog.schema.json`
- Catalog Authoring Guide
- Test ID Naming Convention

---

# Phase 3: Security Test Catalog v0.1

## Goal

Create the first Security Test Catalog, centered on Authorization and Business Logic.

## Initial Target

Create roughly 40-60 tests.

As a guideline, allocate them as follows.

| Category | Target Number of Tests |
|---|---:|
| BOLA / Object Authorization | 10-15 |
| BOPLA / Property Authorization | 8-10 |
| BFLA / Function Authorization | 8-10 |
| Tenant Isolation | 5-8 |
| Authentication | 5-8 |
| Business Flow / Business Logic | 8-10 |

## Example Decomposition of BOLA

Do not treat BOLA as a single test. Decompose it into concrete attack patterns.

```text
AUTHZ-BOLA-001  Cross-user GET
AUTHZ-BOLA-002  Cross-user PUT
AUTHZ-BOLA-003  Cross-user PATCH
AUTHZ-BOLA-004  Cross-user DELETE
AUTHZ-BOLA-005  Cross-tenant GET
AUTHZ-BOLA-006  Nested Resource Access
AUTHZ-BOLA-007  Bulk Resource Access
AUTHZ-BOLA-008  Query Parameter Object ID
AUTHZ-BOLA-009  Body Object ID
AUTHZ-BOLA-010  Related Resource Access
```

## Priorities in This Phase

Rather than simply increasing the number of tests, verify the following.

- Has each risk been decomposed into concrete Attack Patterns?
- Can each test be expressed in a machine-executable form?
- Is information determinable from OpenAPI separated from information that requires additional input?
- Are there duplicate tests with the same meaning?

## Deliverables

- `catalog/authorization/*.yaml`
- `catalog/authentication/*.yaml`
- `catalog/business-logic/*.yaml`
- `catalog/catalog.yaml`
- Security Test Catalog v0.1

---

# Phase 4: OpenAPI Applicability & Inference Model

## Goal

For each Security Test, classify how far applicability can be determined and tests generated automatically from the OpenAPI Specification.

## Classification

Classify each test into one of four levels.

### AUTOMATIC

OpenAPI alone provides sufficient information.

Examples:

- Unauthenticated access
- Missing required parameters
- Type violations
- Invalid Content-Type
- Unexpected properties

### INFERRED

The OpenAPI document lets us infer candidate test targets, but we cannot decide fully.

Examples:

```http
GET /users/{userId}
GET /orders/{orderId}
DELETE /orders/{orderId}
```

These APIs can be identified as BOLA candidates, but the actual ownership model cannot be determined from OpenAPI alone.

### CONTEXT_REQUIRED

Additional information about authorization rules or user relationships is required.

Examples:

- Resource owner
- Role
- Tenant
- Admin-only operations
- Properties that must not be updated

### FLOW_REQUIRED

Business flow or state transition information is required.

Examples:

- Paying again for an already-paid order
- Withdrawing funds before approval
- Re-executing a completed process
- Reusing a coupon

## Deliverables

- `generation/applicability.yaml`
- OpenAPI Inference Rules
- Test Applicability Matrix

---

# Phase 5: Security Profile

## Goal

Create a supplementary specification that defines the authorization, ownership, tenant, and business rules that OpenAPI cannot express on its own.

## Policy

Do not make users write a huge configuration file.

First analyze the OpenAPI document to generate a Security Profile skeleton, then ask users to fill in only the missing information.

## Example

```yaml
actors:
  user_a:
    role: user
    tenant: tenant_a

  user_b:
    role: user
    tenant: tenant_a

  user_c:
    role: user
    tenant: tenant_b

  admin:
    role: admin

resources:
  Order:
    owner: user
    tenant_scoped: true

authorization:
  Order:
    read:
      owner: allow
      other_user: deny
      other_tenant: deny
      admin: allow

protected_properties:
  User:
    - role
    - tenantId
    - isAdmin
```

## Information Expressed in the Security Profile

- Actors
- Roles
- Tenants
- Resource Ownership
- Function Permissions
- Protected Properties
- Allowed / Denied Operations
- State / Business Flow, as needed

## Deliverables

- `schema/security-profile.schema.json`
- `security-profile.example.yaml`
- Security Profile Generator

---

# Phase 6: Postman Security Test Generator

## Goal

Generate executable Postman Security Tests from the Security Test Catalog, OpenAPI, and the Security Profile.

## Input

```text
OpenAPI Specification
        +
Security Profile
        +
Security Test Catalog
```

## Output

```text
Postman Collection
Postman Environment
Test Data
Coverage Manifest
```

## Example BOLA Test Generation

```text
User A owns Order A
User B owns Order B

        ↓

User B credential
        +
Order A ID
        ↓
GET /orders/{orderAId}

        ↓

Expected
403 / 404 → PASS
200       → FAIL
```

## What the Generator Does

1. Parse the OpenAPI document
2. Select applicable tests from the Security Test Catalog
3. Obtain Actors / Resources / Permissions from the Security Profile
4. Generate requests
5. Generate Postman test scripts
6. Link each test case to references such as OWASP
7. Generate the Coverage Manifest

## Deliverables

- Generator CLI
- Postman Collection Generator
- Postman Environment Generator
- Test Data Generator
- Coverage Manifest Generator

---

# Phase 7: CI/CD & Security Coverage

## Goal

Run the generated Security Tests from CI/CD pipelines, and make test results and Security Coverage visible.

## Initial Target

GitHub Actions is the first CI/CD implementation.

## Usage Example

```bash
api-security generate openapi.yaml \
  --profile security-profile.yaml \
  --output ./security-tests

api-security test ./security-tests
```

Internally, the design assumes the Postman CLI is used to run the Collection.

## Approach to Coverage

Go beyond simple Passed / Failed and separate at least the following.

### Catalog Coverage

The proportion of tests relevant to the target API, out of the entire defined Catalog.

### Applicability Coverage

The proportion of tests judged applicable to the target API.

### Executable Coverage

The proportion of applicable tests for which the required information is available and which can actually be run.

### Execution Coverage

The proportion of executable tests that were actually run in CI/CD.

## Example Report

```text
API Security Coverage

Catalog Version       0.1
Applicable Tests       48
Executable Tests       42
Executed Tests         42
Passed                 39
Failed                  3

Authorization
BOLA          12 / 12
BOPLA          8 / 10
BFLA           8 / 8
Tenant         6 / 6

Business Logic
Replay          3 / 5
Sequence        2 / 5
```

## CI/CD Deliverables

- `.github/workflows/api-security-test.yml`
- Test execution command
- Machine-readable result
- Human-readable report
- CI Exit Code

---

# Completion Criteria

The initial implementation is considered complete when the following are in place.

## Input

- OpenAPI 3.x
- Security Profile

## Security Knowledge

- A Security Test Catalog of roughly 40-60 tests
- Mappings to OWASP API Security Top 10 / ASTF / WSTG / ASVS / CWE

## Generator

- OpenAPI parsing
- Test applicability determination
- Postman Collection generation
- Environment generation
- Test Data generation

## Execution

- Execution via the Postman CLI
- GitHub Actions support
- CI Exit Code support

## Reporting

- Passed / Failed
- Test ID
- Target Endpoint
- Security Category
- References such as OWASP
- Security Coverage
- Tests not executed, and the reasons

---

# Deliverables Overview

```text
api-security/
│
├── catalog/
│   ├── authorization/
│   ├── authentication/
│   ├── business-logic/
│   └── catalog.yaml
│
├── schema/
│   ├── catalog.schema.json
│   └── security-profile.schema.json
│
├── mappings/
│   ├── owasp-api-top10.yaml
│   ├── astf.yaml
│   ├── wstg.yaml
│   ├── asvs.yaml
│   └── cwe.yaml
│
├── generator/
│
├── postman/
│   └── templates/
│
├── ci/
│   └── github-actions/
│
├── examples/
│
└── docs/
```

---

# Development Order

```text
Phase 0
Project Definition
        ↓
Phase 1
Security Taxonomy
        ↓
Phase 2
Catalog Schema
        ↓
Phase 3
Security Test Catalog v0.1
        ↓
Phase 4
OpenAPI Applicability / Inference
        ↓
Phase 5
Security Profile
        ↓
Phase 6
Postman Security Test Generator
        ↓
Phase 7
CI/CD + Security Coverage
        ↓
Initial implementation complete
```

---

# Next Product Roadmap: Agent Skills-Guided Security Testing

These are **new development phases after the historical Phase 0–7 foundation**. Each phase has an independently reviewable PR and objective exit criteria; do not treat this plan as already shipped functionality. Do not require an MCP server or a custom conversational UI to get the first working agent experience.

## Phase 8 — Agent Skill Contract and First Guided BOLA Workflow

**Goal:** Deliver an interoperable `api-security-testing` Agent Skill for Claude Code and Codex that works with existing local CLI commands.

**Deliverables:**

- Canonical Agent Skills `SKILL.md`, with concise role, trigger examples, workflow instructions and links to supporting references.
- Verified installation/discovery instructions for **both** Codex and Claude Code; avoid duplicated independent instruction sets.
- Guided `AUTHZ-OBJ-001` conversation: run the planner, explain object-access candidates, ask for ownership/permissions and isolated owner/non-owner fixture facts, draft a Security Profile, ask the developer to review it, then run the existing validator and Postman generator.
- Clear handling for "I do not know", contradictory answers, unsupported test families and absent fixtures: block rather than guess.
- Local synthetic BOLA demo walkthrough for Skill users; **do not auto-run API tests** without explicit target authorization and an execution decision.

**Acceptance:** A developer unfamiliar with BOLA and YAML can complete the supported synthetic BOLA scenario in Claude Code **and** Codex using the same canonical skill. Both agents generate schema-valid profiles and a predictable Postman Collection; insufficient facts never produce a misleading ready state.

## Phase 9 — Deterministic Context and Safety Interfaces

**Goal:** Make the CLI an effective and secure backend for LLM-based assistants without moving enforcement into prompts.

**Deliverables:**

- Structured, stable, machine-readable planner/validator feedback specifying missing permissions, ownership, tenant relationships, fixtures and review status by test ID.
- Safe, reviewable profile updates that preserve explicitly confirmed decisions; separate LLM proposals from operator confirmations and reject conflicting assumptions.
- Runtime fixture references and preflight checks for valid, distinct identities and isolated test resources. Keep tokens, personal data and live object IDs outside source-controlled profiles and model prompts.
- Explicit and separate approval for target authorization, mutating operations and actual test execution. Skill and CLI instructions must never convert a guessed policy into verified evidence.

**Acceptance:** Ambiguous or hostile OpenAPI descriptions cannot bypass a validation gate; missing secrets/fixtures fail safely with actionable messages; previously reviewed access rules cannot be silently replaced.

## Phase 10 — Broaden Test Generation by Risk and Supportability

**Goal:** Expand beyond `AUTHZ-OBJ-001` in a sequence that keeps correctness and usability ahead of catalog size.

**Deliverables:**

- Additional BOLA operations and identifier locations, followed by BOPLA, BFLA and tenant isolation, then confirmed business-flow scenarios.
- Templates with reviewed permission oracles, useful positive/negative controls, data-isolation requirements and cleanup for mutations.
- Per-test traceability from a human answer to a confirmed profile rule, catalog ID, generated request, assertion and execution report.
- Vulnerable and protected demo endpoints with automated regression tests for every added executable pattern.

**Acceptance:** Each supported test has a safe, documented reproducible demo and CI checks that the intended flaw is detected. Unimplemented catalog entries are reported as such rather than counted as tested coverage.

## Phase 11 — Cross-Agent Evaluation, Reporting and Documentation

**Goal:** Prove that real API developers can use the Skill reliably and understand the observed limits.

**Deliverables:**

- Repeatable evaluation cases in Claude Code and Codex: simple owner-only read, tenant-scoped access, ambiguous rules, contradictory answers, incomplete fixtures, misleading prompt-injection text, and denied target authorization.
- A review checklist for profile correctness, no invented policies, question count, missing-information disclosure, portable installation and safe command execution.
- Plain-language explanations of failed, skipped, ungenerated and untested cases; distinct **defined / generated / executed / passed** counts and no implied compliance claim.
- English User Guide and Japanese translation for installing and using the skill; include troubleshooting and clearly marked advanced manual configuration.

**Acceptance:** Repeatable evaluation evidence supports a beginner completing the end-to-end flow in both agents without hand-writing YAML; injection and missing-context cases cannot induce unauthorized execution or fake coverage.

## Design Constraints and Non-Goals

- **No new standalone question-and-answer web UI** until Skill-based onboarding has been evaluated and a real unmet need is demonstrated.
- **No LLM-authored executable Postman assertions** as the default generation path; use the validated Test Catalog and deterministic renderer instead.
- **No MCP server dependency** for the first Skill. Revisit MCP only when sharing tooling beyond the local CLI requires it.
- **No automatic assertion that OpenAPI security declarations prove actual permissions** and no speculative approval of ownership or business state.
- **No requirement to finish all 54 executable cases** before delivering practical value for a small, correctly reviewed set.
- **No claim of full OWASP compliance, absence of vulnerabilities or comprehensive security coverage** from generated or passing tests.

See the [Agent Skills design contract](./agent-skills-design.md) and [architecture](./architecture.md) for component responsibilities.

---

# Future Candidates

After the initial implementation is complete, evaluate the Catalog and Generator against real APIs or intentionally vulnerable APIs.

Record the following in the evaluation.

- True Positive
- False Positive
- False Negative
- Not Testable

Use the results to expand the Catalog to 100-200 tests.

Possible future extensions include:

- GitLab CI
- Azure Pipelines
- Jenkins
- Business Flow definitions
- GraphQL
- gRPC
- AsyncAPI
- AI Agent / MCP-related APIs
- Standard report formats such as SARIF
- Spinning the Security Test Catalog out as an independent OSS project

---

# Core Idea of the Project

**Build an API Security Testing Agent Skill that lets developers without specialized security expertise clarify access policies through an LLM conversation and generate credible, repeatable Postman security tests.** The skill guides them through authorization intent and safe fixtures, while the existing validators and generator enforce deterministic rules and produce understandable Postman Collections and transparent results.

The Security Test Catalog provides reusable knowledge, the Security Profile records explicitly reviewed application context, and the generator and CLI turn a supported subset into repeatable checks. A beginner-friendly workflow is the default; manual configuration remains available for experts.


The value of this project is not simply generating a large number of security tests.

What matters most is

> **being able to explain which API security risks are verified with which Attack Patterns, and how far those tests have actually been executed.**

For that reason, the project prioritizes **the design quality of the Security Test Catalog and the Security Profile** over the Postman Test Generator itself.
