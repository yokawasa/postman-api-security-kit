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

The value of this project is not simply generating a large number of security tests.

What matters most is

> **being able to explain which API security risks are verified with which Attack Patterns, and how far those tests have actually been executed.**

For that reason, the project prioritizes **the design quality of the Security Test Catalog and the Security Profile** over the Postman Test Generator itself.
