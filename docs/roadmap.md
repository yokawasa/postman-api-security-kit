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

The goal is **guided automation**, not a claim that OpenAPI alone contains enough information to prove authorization behavior. Complete automatic inference of ownership, tenants, permissions, and business intent is not a valid assumption.

### 1.3 Intended Developer Experience

```text
OpenAPI specification
         |
         v
Identify likely security test targets using the catalog
         |
         v
Present candidates in language an API developer understands
         |
         v
Ask only for missing facts:
  Who can read or change this object?
  Can another user or tenant access it?
  Which test identities and disposable objects are available?
  Which properties and state transitions are protected?
         |
         v
Build a reviewable Security Profile automatically
         |
         v
Verify test-target authorization and fixture prerequisites
         |
         v
Generate Postman Collection + runtime variable template
         |
         v
Run locally or in CI/CD; explain results and untested risks
```

Example interaction for `GET /orders/{orderId}`:

1. The tool identifies an object-authorization *candidate*, not a confirmed vulnerability.
2. It asks whether an order can be read by its owner, any authenticated user, users in the same tenant, or administrators, and supports exceptions or custom rules.
3. It asks for valid owner and non-owner test identities and an isolated order fixture, without requesting credentials in source-controlled files.
4. It shows the inferred access rules for review, then generates a Security Profile and a supported Postman test once required information is confirmed.
5. It explains both the test's expected behavior and its limits, including why an unavailable scenario was blocked.

**Security Profile is primarily a generated and maintained internal artifact for beginners, not a YAML form they must author by hand.** Advanced users can still inspect and edit it directly. The guided flow must not hide or bypass policy review.

### 1.4 Product Principles

- **Progressive disclosure:** ask only questions relevant to the selected API operations and attack patterns. Keep the first experience short; expose advanced settings only when needed.
- **Understandable questions:** describe intended users, objects, permissions, and allowed workflows before introducing OWASP labels or security abbreviations.
- **Evidence over guesses:** distinguish OpenAPI structural evidence, tool suggestions, operator-confirmed rules, and verified runtime behavior. Never silently turn a guess into an authorization rule.
- **Safe by default:** require explicit authorization to test the target, isolated fixtures, and review of state-changing tests. Keep secrets and real resource IDs outside version-controlled profiles.
- **No misleading success:** do not confuse a generated Collection with an executed test, a passing assertion with absence of vulnerabilities, or catalog size with tested coverage.
- **Useful partial output:** generate only independently supported, sufficiently reviewed test cases; report `blocked`, `unbound`, and `unsupported` cases with clear next actions.
- **Postman-first integration:** output editable, understandable Postman Collections for shared review and repeatable CI/CD execution, rather than opaque findings.

### 1.5 Current State vs. Intended Experience

| Capability | Current implementation | Direction |
| --- | --- | --- |
| OpenAPI structural analysis | Offline candidate inference is available | Present findings as developer-friendly questions |
| Security knowledge | 54 declarative catalog cases | Expand executable attack patterns based on utility and evidence |
| Security Profile | Skeleton generation, validation, review gates | Guided, incremental completion without hand-editing YAML |
| Authorization interpretation | Requires operator-supplied rules and fixtures | Ask for intended behavior; never invent authorization intent |
| Postman generation | One supported BOLA read scenario (`AUTHZ-OBJ-001`) | Expand BOLA, BOPLA, BFLA, tenant and business-logic templates |
| Execution and reporting | Postman CLI and local CI demonstration; basic aggregate results | Actionable per-test feedback and honest coverage accounting |
| Onboarding | Written guide and intentionally vulnerable local demo | Guided first-run workflow requiring minimal security knowledge |

**The guided experience is a product direction, not a claim about a feature already implemented.** A developer currently needs to review the Security Profile and its safety prerequisites; the catalog's 54 entries do not mean 54 runnable security tests.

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

# Next Product Priorities: Guided Security Test Creation

The next development priorities are ordered by **developer usability and trustworthy test value**, not by maximizing the number of catalog entries or generator templates.

## Priority 1 — Guided Security Profile Completion

- Turn OpenAPI candidate operations into short, clear questions about ownership, roles, tenant boundaries, protected properties, and permitted actions.
- Ask only for facts not reliably represented in OpenAPI; provide plain-language answer choices and an explicit "unknown / requires review" option.
- Generate and update a valid Security Profile from the answers, including source/evidence and review status. Do not overwrite a previously confirmed human decision silently.
- Keep a review screen or equivalent machine-readable summary so developers can verify intended authorization before generating tests.
- Keep advanced YAML editing as a supported path for security specialists.

**Acceptance criteria:** A developer unfamiliar with BOLA terminology can complete the local cross-user read scenario without manually writing Security Profile YAML; unanswered or contradictory access rules remain blocked.

## Priority 2 — Fixture and Execution Setup

- Guide users through choosing a permitted, isolated test target and creating or identifying owner, peer, tenant, and resource fixtures.
- Keep access tokens and live resource identifiers in runtime secret or environment storage, not catalog records or source-controlled profiles.
- Provide preflight checks for fixture availability and distinct identities, and explain missing prerequisites without executing unsafe tests.
- Separate safe read-only test generation from mutating or destructive scenarios requiring explicit isolation and cleanup.

**Acceptance criteria:** Missing or unverified prerequisites produce actionable feedback; unsafe or unapproved targets are never treated as ready merely to satisfy a demo.

## Priority 3 — Broaden Executable Authorization Tests

- Build on the working BOLA read scenario, prioritizing additional object-authorization operations, property authorization (BOPLA), function authorization (BFLA), and tenant isolation.
- Add business-flow and state-transition tests only where their expected behavior, fixtures, side effects, and cleanup can be reviewed.
- Make generated requests and assertions traceable to their catalog test IDs, expected policy, and evidence; avoid generic status-only checks.

**Acceptance criteria:** Each newly supported case has a safe fixture example, positive and negative assertions where appropriate, an intentionally vulnerable demonstration, and CI checks that a known flaw is detected.

## Priority 4 — Developer-Facing Reporting and Onboarding

- Explain what was identified, generated, executed, passed, failed, or could not be tested, using language accessible to general API developers.
- Link failed checks to the relevant endpoint, intended authorization rule, test fixture, and recommended investigation; do not infer a full vulnerability diagnosis from HTTP status alone.
- Extend Getting Started and the User Guide alongside product changes, including the Japanese guide where applicable.
- Evaluate usability with developers who have limited security-testing experience; record where questions, terminology, or fixture setup caused confusion.

**Acceptance criteria:** A new developer can complete a documented end-to-end example and understand both a detected BOLA flaw and the untested parts of the API without specialist assistance.

## Explicit Non-Goals

- Generating all 54 catalog entries as executable tests without sufficient context.
- Treating OpenAPI security declarations as proof of real access-control enforcement.
- Inventing ownership, permissions, or business-flow rules with no operator confirmation.
- Turning an unreviewed test or an unauthenticated `401` into a passing BOLA result.
- Claiming OWASP compliance, zero vulnerabilities, or comprehensive coverage from a small set of passing tests.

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

**Enable developers who are not security specialists to create credible, repeatable API security tests by supplying an OpenAPI document and answering a few focused questions.** The tool guides them through authorization intent and safe fixtures, then produces understandable Postman Collections and transparent results.

The Security Test Catalog provides reusable knowledge, the Security Profile records explicitly reviewed application context, and the generator and CLI turn a supported subset into repeatable checks. A beginner-friendly workflow is the default; manual configuration remains available for experts.


The value of this project is not simply generating a large number of security tests.

What matters most is

> **being able to explain which API security risks are verified with which Attack Patterns, and how far those tests have actually been executed.**

For that reason, the project prioritizes **the design quality of the Security Test Catalog and the Security Profile** over the Postman Test Generator itself.
