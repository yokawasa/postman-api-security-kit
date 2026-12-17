# API Security Test Package - MVP Roadmap

## 1. プロジェクト概要

### 1.1 目的

OpenAPI Specification（OAS）を入力として、APIセキュリティの観点に基づいたテストを生成し、PostmanおよびCI/CDで継続的に実行できるパッケージを作成する。

特に、一般的なWAFやSIEMでは検知しにくい、次のようなAPI固有のセキュリティ問題を重点的に扱う。

- オブジェクト単位の認可不備
- プロパティ単位の認可不備
- 機能単位の認可不備
- テナント間のアクセス制御不備
- 権限昇格
- APIの業務ロジックに起因する不備
- 業務フローや状態遷移の不備

MVPでは、単なる「OpenAPIからPostman Collectionを生成するツール」ではなく、**API Security Test Catalogを中核としたセキュリティテスト生成基盤**を構築する。

---

## 2. MVPの基本コンセプト

MVPは次の3層で構成する。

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

最も重要なのは1のSecurity Knowledgeであり、PostmanのテストコードやCI/CDは、その知識を実行可能な形に変換する実装層として位置付ける。

---

## 3. MVPの対象範囲

### 3.1 対象API

- REST API
- OpenAPI 3.xで記述されたAPI

### 3.2 重点対象

OWASP API Security Top 10などの既存ガイドラインを基礎としつつ、MVPでは特に以下を重点対象とする。

- BOLA: Broken Object Level Authorization
- Broken Authentication
- BOPLA: Broken Object Property Level Authorization
- BFLA: Broken Function Level Authorization
- Sensitive Business Flows
- Cross-Tenant Authorization
- Privilege Escalation

### 3.3 MVPで対象外とする領域

初期MVPでは、次の領域は主対象としない。

- OSやミドルウェアの脆弱性
- コンテナイメージの脆弱性
- ライブラリや依存関係のCVE
- ネットワークレベルの脆弱性
- WAF設定
- TLS設定全般
- インフラストラクチャ設定

既存の脆弱性スキャナやインフラセキュリティ製品が強い領域よりも、**APIの認可・データ所有権・役割・状態・業務ルールを理解しないと検出しにくい問題**を優先する。

---

# Phase 0: Project Definition

## 目的

プロジェクトが解決する問題と、MVPの境界を明確にする。

## 実施内容

- プロジェクトの目的を定義する
- 想定ユーザーを定義する
- 対象APIを定義する
- 対象セキュリティ領域を定義する
- MVPの非対象領域を明確にする
- 「網羅性」の意味を定義する

## 網羅性の定義

本プロジェクトでは「すべての攻撃を100%検出する」という意味ではなく、次を可視化できることを網羅性と定義する。

```text
定義済みSecurity Test Catalog
        ↓
APIに適用可能なテスト
        ↓
生成可能なテスト
        ↓
実際に実行されたテスト
        ↓
成功 / 失敗 / 未実行
```

## 成果物

- `PROJECT.md`
- MVP Scope
- Security Testing Principles

---

# Phase 1: Security Taxonomy

## 目的

複数のAPIセキュリティ標準・ガイドラインを統合し、本プロジェクトで利用する分類体系を作成する。

## 基礎とする情報源

主に次を利用する。

- OWASP API Security Top 10
- OWASP API Security Testing Framework（ASTF）
- OWASP Web Security Testing Guide（WSTG）
- OWASP Application Security Verification Standard（ASVS）
- CWE
- 必要に応じてOWASP Cheat Sheet Seriesなど

## 考え方

各標準の役割を分けて扱う。

```text
OWASP API Security Top 10
    何が危険か

OWASP ASVS
    何を満たすべきか

OWASP WSTG
    どうテストするか

OWASP ASTF
    どのように自動化できるか

CWE
    脆弱性をどう分類するか
```

## 例

```text
OWASP API1: BOLA
        ↓
WSTG Authorization Testing
        ↓
CWE Authorization Weakness
        ↓
AUTHZ-BOLA Test Family
```

## 成果物

- `catalog/taxonomy.yaml`
- `mappings/owasp-api-top10.yaml`
- `mappings/wstg.yaml`
- `mappings/asvs.yaml`
- `mappings/cwe.yaml`

---

# Phase 2: Security Test Catalog Schema

## 目的

API Security Test Catalogを、単なる文章ではなく機械が処理できるデータとして定義する。

## 基本方針

Security Test CatalogはMarkdownだけで管理せず、YAMLまたはJSON形式で構造化する。

## Catalog Entryの例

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

## 必須で持たせたい属性

- Test ID
- Test Name
- Category
- Attack Pattern
- Security References
- 対象HTTP Method
- 必要なActor
- 必要なResource
- 事前条件
- 攻撃手順
- 期待結果
- OpenAPIから自動生成可能か
- Security Profileが必要か
- Business Flow情報が必要か
- 破壊的テストか
- 本番環境で実行可能か

## 成果物

- `schema/catalog.schema.json`
- Catalog Authoring Guide
- Test ID Naming Convention

---

# Phase 3: Security Test Catalog v0.1

## 目的

AuthorizationとBusiness Logicを中心に、MVPで利用する最初のSecurity Test Catalogを作成する。

## 初期目標

約40〜60テストを作成する。

目安として次のように配分する。

| Category | Test数の目安 |
|---|---:|
| BOLA / Object Authorization | 10〜15 |
| BOPLA / Property Authorization | 8〜10 |
| BFLA / Function Authorization | 8〜10 |
| Tenant Isolation | 5〜8 |
| Authentication | 5〜8 |
| Business Flow / Business Logic | 8〜10 |

## BOLAの分解例

BOLAを1つのテストとして扱わず、具体的な攻撃パターンに分解する。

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

## このPhaseで重視すること

単純にテスト数を増やすのではなく、以下を確認する。

- 1つのリスクを具体的なAttack Patternに分解できているか
- 各テストが機械的に実行可能な形にできるか
- OpenAPIから判断できる情報と、追加情報が必要な情報が分離されているか
- 同じ意味のテストが重複していないか

## 成果物

- `catalog/authorization/*.yaml`
- `catalog/authentication/*.yaml`
- `catalog/business-logic/*.yaml`
- `catalog/catalog.yaml`
- Security Test Catalog v0.1

---

# Phase 4: OpenAPI Applicability & Inference Model

## 目的

各Security Testについて、OpenAPI Specificationからどこまで自動的に適用判断・テスト生成できるかを分類する。

## 分類

各テストを次の4段階に分類する。

### AUTOMATIC

OpenAPIだけで十分な情報が得られる。

例:

- 認証なしアクセス
- 必須Parameter欠落
- 型違反
- 不正なContent-Type
- Unexpected Property

### INFERRED

OpenAPIからテスト対象候補として推測できるが、完全には判断できない。

例:

```http
GET /users/{userId}
GET /orders/{orderId}
DELETE /orders/{orderId}
```

このようなAPIはBOLA対象候補と判断できるが、実際の所有権モデルはOpenAPIだけでは判断できない。

### CONTEXT_REQUIRED

認可ルールやユーザー関係の追加情報が必要。

例:

- リソースの所有者
- Role
- Tenant
- Admin専用操作
- 更新禁止プロパティ

### FLOW_REQUIRED

業務フローや状態遷移情報が必要。

例:

- 支払済み注文の再支払
- 承認前の出金
- 完了済み処理の再実行
- クーポンの再利用

## 成果物

- `generation/applicability.yaml`
- OpenAPI Inference Rules
- Test Applicability Matrix

---

# Phase 5: Security Profile

## 目的

OpenAPIだけでは表現できない認可・所有権・テナント・業務ルールを定義する補助仕様を作成する。

## 方針

ユーザーに巨大な設定ファイルを書かせない。

まずOpenAPIを解析してSecurity Profileの雛形を生成し、不足している情報だけユーザーに補完してもらう。

## 例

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

## Security Profileで表現する情報

- Actor
- Role
- Tenant
- Resource Ownership
- Function Permission
- Protected Properties
- Allowed / Denied Operations
- 必要に応じてState / Business Flow

## 成果物

- `schema/security-profile.schema.json`
- `security-profile.example.yaml`
- Security Profile Generator

---

# Phase 6: Postman Security Test Generator

## 目的

Security Test Catalog、OpenAPI、Security Profileを元に、実行可能なPostman Security Testを生成する。

## 入力

```text
OpenAPI Specification
        +
Security Profile
        +
Security Test Catalog
```

## 出力

```text
Postman Collection
Postman Environment
Test Data
Coverage Manifest
```

## BOLAテスト生成例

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

## Generatorが行う処理

1. OpenAPIを解析する
2. Security Test Catalogから適用可能なテストを選ぶ
3. Security ProfileからActor / Resource / Permissionを取得する
4. リクエストを生成する
5. Postman Test Scriptを生成する
6. テストケースとOWASP等のReferenceを紐付ける
7. Coverage Manifestを生成する

## 成果物

- Generator CLI
- Postman Collection Generator
- Postman Environment Generator
- Test Data Generator
- Coverage Manifest Generator

---

# Phase 7: CI/CD & Security Coverage

## 目的

生成したSecurity TestをCI/CDパイプラインから実行し、テスト結果とSecurity Coverageを可視化する。

## 初期対象

MVPではGitHub Actionsを最初のCI/CD実装とする。

## 実行イメージ

```bash
api-security generate openapi.yaml \
  --profile security-profile.yaml \
  --output ./security-tests

api-security test ./security-tests
```

内部ではPostman CLIを利用してCollectionを実行する構成を想定する。

## Coverageの考え方

単純なPassed / Failedだけではなく、少なくとも次を分ける。

### Catalog Coverage

定義済みCatalog全体のうち、対象APIに関連するテストの割合。

### Applicability Coverage

対象APIに適用可能と判断できたテストの割合。

### Executable Coverage

適用可能なテストのうち、必要な情報が揃い実行可能になった割合。

### Execution Coverage

実行可能なテストのうち、実際にCI/CDで実行された割合。

## Report例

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

## CI/CD成果物

- `.github/workflows/api-security-test.yml`
- Test execution command
- Machine-readable result
- Human-readable report
- CI Exit Code

---

# MVP完成条件

以下が揃った段階をMVP完成とする。

## Input

- OpenAPI 3.x
- Security Profile

## Security Knowledge

- 約40〜60件のSecurity Test Catalog
- OWASP API Security Top 10 / ASTF / WSTG / ASVS / CWEとのMapping

## Generator

- OpenAPI解析
- Test Applicability判定
- Postman Collection生成
- Environment生成
- Test Data生成

## Execution

- Postman CLIによる実行
- GitHub Actions対応
- CI Exit Code対応

## Reporting

- Passed / Failed
- Test ID
- 対象Endpoint
- Security Category
- OWASP等のReference
- Security Coverage
- 未実行テストとその理由

---

# MVPの成果物イメージ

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

# MVPまでの開発順序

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
MVP
```

---

# MVP後の候補

MVP完成後は、実APIまたは意図的に脆弱なAPIを利用してCatalogとGeneratorを評価する。

評価では次を記録する。

- True Positive
- False Positive
- False Negative
- Not Testable

その結果を元にCatalogを100〜200件規模へ拡張する。

将来的な拡張候補としては以下が考えられる。

- GitLab CI
- Azure Pipelines
- Jenkins
- Business Flow定義
- GraphQL
- gRPC
- Async API
- AI Agent / MCP関連API
- SARIF等の標準レポート形式
- Security Test Catalogの独立OSS化

---

# プロジェクトの中心的な考え方

このプロジェクトの価値は、単に大量のセキュリティテストを生成することではない。

最も重要なのは、

> **どのAPIセキュリティリスクを、どのAttack Patternで検証し、どこまで実行できているのかを説明可能にすること**

である。

そのため、MVPではPostman Test Generatorそのものよりも、**Security Test CatalogとSecurity Profileの設計品質を優先する。**
