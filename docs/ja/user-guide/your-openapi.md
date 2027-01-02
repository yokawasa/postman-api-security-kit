# OpenAPI 仕様書から認可テストを作成し、ローカルで実行する

[ユーザーガイド](README.md) · [English](../../user-guide/your-openapi.md)

注文番号を指定したとき、注文した本人だけが内容を読めるでしょうか。このガイドでは、OpenAPI 仕様書からテストの候補を探し、閲覧ルールを設定して、本人と別の利用者で結果を比較します。

## 作業の全体像

**付属の注文サンプル**では手順1〜8を通して試せます。**自分の API 仕様書**を使う場合は手順1〜4で不足情報を確認します。ここまでは AI、Postman、起動中の API は不要です。[AI エージェントのガイド](using-ai-agents.md)で注文のドラフトを確認した方は、[手順5](#order-demo)から始めてください。

| 手順 | 内容 |
| --- | --- |
| 1 | [OpenAPI 仕様書を指定する](#step-1) |
| 2 | [テスト候補を確認する](#step-2) |
| 3 | [Security Profile のドラフトを作成する](#step-3) |
| 4 | [Security Profile を検証し、不足情報を確認する](#step-4) |
| 5 | [Security Profile に認可ルールとテストデータを設定する](#order-demo) |
| 6 | [Postman Collection を生成する](#step-6) |
| 7 | [Postman CLI でテストを実行する](#step-7) |
| 8 | [テスト結果を確認する](#step-8) |

<a id="step-1"></a>

## 1. OpenAPI 仕様書を指定する

[初期設定](installation.md)を済ませ、リポジトリ直下でターミナルを開きます。最後まで同じターミナルを使います。

- **初めての方**は、下のコマンドをそのまま実行してください。
- **自分の API を調べる方**は、`spec=` の行だけを `spec="$HOME/Documents/My API/openapi.yaml"` のように変更してください。手元での処理が許可された OpenAPI 3.0.x または 3.1.x のファイルを使います。認証情報、個人情報、実データの ID を除いたコピーを Git の管理外に置いてください。

```bash
source .venv/bin/activate
spec=examples/openapi/orders.yaml
work=$(mktemp -d)
echo "$work"
```

`$spec` は入力ファイル、`$work` は新しい一時フォルダです。表示されたパスを控えてください。別の仕様書に切り替えるときは手順1からやり直し、出力を分けます。

<a id="step-2"></a>

## 2. テスト候補を確認する

まず仕様書だけを読みます。結果はターミナルに表示されます。

```bash
python scripts/skill_workflow.py readiness --spec "$spec"
```

注文サンプルの出力から、次の行を探してください。

```text
Operations analyzed: 5
Catalog definitions with structural matches: 19 of 55
Guided operations: 1
Matching template IDs: AUTHZ-OBJ-001, AUTHZ-TENANT-001
  GET "/orders/{orderId}"  AUTHZ-OBJ-001, AUTHZ-TENANT-001
Profile: not supplied. Review and fixture counts unknown.
```

| 表示 | この例で分かること |
| --- | --- |
| `Operations analyzed: 5` | HTTP メソッドとパスの組み合わせが5件あります。 |
| `19 of 55` | 登録されたテスト定義55件のうち19件が仕様書の構造に合います。まだテストは作成していません。 |
| `Guided operations: 1` | 質問に答えながらルールを整理できる操作は、注文を1件取得する `GET /orders/{orderId}` だけです。 |
| 2つの `AUTHZ-` 番号 | 同じ操作に、本人以外の閲覧を拒否する候補と、別テナントからの閲覧を拒否する候補があります。 |
| `Profile: not supplied` | 設定ファイルをまだ渡していないため、確認待ちの件数は不明です。初回は正常です。 |

`Guided operations` は操作の数、`19 of 55` はテスト定義の数です。1つの操作に複数の定義が対応するため、件数は一致しません。

ここからは **`AUTHZ-OBJ-001`（本人以外の閲覧を拒否するケース）** を例に追います。どちらのルールが正しいかは API 担当者に確認します。

**自分の操作が表示されない場合**も、手順3でより広い候補一覧を確認できます。表示されなかった操作に、似た操作のルールを当てはめないでください。

<a id="step-3"></a>

## 3. Security Profile のドラフトを作成する

閲覧ルールやテスト用データを記録する設定ファイルを Security Profile と呼びます。`init` で仕様書からドラフトを作ります。

```bash
profile="$work/profile.yaml"
python scripts/security_profile.py init --spec "$spec" --output "$profile"
echo "$profile"
```

表示された `profile.yaml` をエディタで開き、`bindings:` を検索します。ここには「どの操作にどのテストを対応させるか」が並びます。サンプルでは `test_id: AUTHZ-OBJ-001` の項目を見てください。

- `method: GET` と `path: /orders/{orderId}` が対象の操作です。
- `actor: non_owner` と `decision: deny` は、別の利用者の閲覧を拒否するという案です。
- `review_state: proposed` は、人による確認待ちです。

**初回は編集せずに次へ進みます。** 自分の仕様書ではメソッドとパスの両方で探してください。ここにも該当する操作がなければ、自動で候補を提案できていません。仕様書の `paths` と[対応するテスト](generating-tests.md)を確認し、対象が分かるまでルールの確定は保留します。

<a id="step-4"></a>

## 4. Security Profile を検証し、不足情報を確認する

まず、設定の書き方と仕様書との対応を検証します。

```bash
python scripts/security_profile.py validate --spec "$spec" --profile "$profile"
```

`"valid": true` が表示されたら、次は同じ設定を使い、テストを作る前に何が不足しているかを調べます。エラーが出たら、表示された項目を修正してから再度 `validate` を実行します。

```bash
python scripts/skill_workflow.py readiness --spec "$spec" --profile "$profile"
```

注文サンプルの未編集のドラフトでは次のように表示されます。

```text
Bindings: ready=0, blocked=19, not_applicable=0
Pending binding reviews: 19
Distinct unverified fixtures: 20
```

19件の対応付けがすべて確認待ちで、準備済みは0件です。`fixtures` はテスト用の利用者や注文などのデータです。同じデータを複数のテストで使っても1回だけ数えます。**設定の形式が正しくても、閲覧ルールやデータが確認済みとは限りません。**

出力の `Missing` 行は、設定全体で不足している情報の一覧です。各項目について、次の点を確認します。

| 不足項目 | API 担当者やテスト環境の管理者に確認すること |
| --- | --- |
| `binding_review` | 注文した本人だけが閲覧できるのか。同じ会社の利用者にも共有するのか。拒否時は 403、404、または両方のどれを許すか。 |
| `actor_fixture` | 本人と別の利用者を表すテスト用アカウントがあり、ロールと所属先を確認できるか。 |
| `resource_fixture` | 本人が所有するテスト用の注文を用意できるか。 |
| `isolated_environment`、`target_authorization` | 環境が隔離されているか。誰がどの範囲のテストを許可したか。 |
| `mutation_isolation_review` | 更新や削除を試す場合にデータを隔離できるか。今回の注文の読み取りには不要です。 |

**注文サンプルでは、ここで `ready=0` でも正常です。** 次の手順では、19件の候補のうち注文を1件取得する操作だけに絞り、閲覧ルールとテストデータを設定します。

**自分の API を使っている場合はここで終了です。手順5〜8は注文サンプル専用です。** 件数は仕様書により変わります。対象の操作と不足項目を控え、上の表を使って確認します。回答を得たら[設定項目の説明](security-profile.md)と[記入例](../../../examples/security-profile.example.yaml)を参照して `profile.yaml` を編集し、手順4で再検証します。対象のテストに必要な確認が済んだら、[自分の API 用のテスト生成](generating-tests.md)に進みます。トークンや実際の ID は書かず、不明な項目は未確定のままにします。テストを生成するためだけに承認フラグを変更しないでください。

**後日再開する場合**は、リポジトリ直下で `source .venv/bin/activate` を実行します。`spec` に仕様書のパス、`work` に作業フォルダのパス、`profile` に保存した設定ファイルのパスを再設定します。`init` は繰り返さず、手順4で再検証します。

作業フォルダは一時保存です。設定とレポートには操作パスなどが含まれます。必要なファイルは許可された非公開の場所に保管してください。

<a id="order-demo"></a>

## 5. Security Profile に認可ルールとテストデータを設定する

**ここからは、付属の `examples/openapi/orders.yaml` と自分で起動するサンプル API だけを使います。** 注文 `order-1001` は本人だけが閲覧でき、別の利用者には 404 を返すルールをテストします。[Postman CLI の準備](installation.md)を済ませ、ローカルでの実行が許可されている場合だけ進めてください。

以降、今使っているターミナルを **B** と呼びます。**A** をもう1つ開き、どちらもリポジトリ直下で操作します。

### 5-1. ターミナル A でサンプル API を起動する

```bash
source .venv/bin/activate
python examples/demo/server.py --mode secure-404 --port 8765
```

`Local demo: http://127.0.0.1:8765 (mode=secure-404)` と表示されたら、起動したままにします。`secure-404` は別の利用者に 404 を返すモードです。起動できなかった場合は先に進まず、ポート 8765 が空いているか確認してください。

### 5-2. ターミナル B でドラフトをコピーする

自分の開始地点に合う **どちらか一方** を実行します。

**このページの手順4から来た場合**は、先ほどの `profile.yaml` を使います。

```bash
draft="$profile"
```

**[AI エージェントのガイド](using-ai-agents.md)から来た場合**は、手順1〜4を省略します。`draft-xxxxxxxx` を確認済みのフォルダ名に置き換えます。

```bash
draft=".postman-security/draft-xxxxxxxx/security-profile.yaml"
```

ここからは共通です。新しい一時フォルダにコピーし、表示されたファイルだけを編集します。元のドラフトは残ります。

```bash
source .venv/bin/activate
demo=$(mktemp -d)
cp "$draft" "$demo/profile.yaml" && echo "$demo/profile.yaml"
```

パスが表示されなければ先に進まず、`echo "$draft"` でコピー元を確認してください。

### 5-3. コピーをエディタで開き、接続先と利用者を確認する

[サンプル API の定義](../../../examples/demo/server.py)で、注文 `order-1001` の所有者が `owner` で、`demo-owner-token` と `demo-peer-token` が別の利用者を表すことを確認します。自分で起動した隔離されたデモに限り、実行許可とデータを確認できた場合だけ次の変更を行います。実 API にこれらの値を流用しないでください。

**接続先** — `target:` から `notes:` までを置き換えます。

```yaml
target:
  base_url: http://127.0.0.1:8765
  authorization_confirmed: true
  isolated_environment: true
  notes: Local demo only.
```

**テストデータ** — 次の3項目だけを表の値に合わせます。`owner` は注文した本人、`non_owner` は同じ会社の別の利用者です。すでに一致する値はそのままにします。

| 編集する場所 | 確認後の値 |
| --- | --- |
| `actors` → `owner` | `role: user`、`tenant: tenant_a`、`fixture_status: verified` |
| `actors` → `non_owner` | `role: user`、`tenant: tenant_a`、`fixture_status: verified` |
| `resources` → `owner_resource` | `owner_actor: owner`、`tenant: tenant_a`、`fixture_status: verified` |

### 5-4. 本人の許可と別の利用者の拒否を設定する

`authorization: []` を次の内容に置き換えます。AI 経由ですでに2件ある場合は、内容を照合し、重複して追加しません。

```yaml
authorization:
- actor: non_owner
  resource: owner_resource
  operation: GET /orders/{orderId}
  decision: deny
- actor: owner
  resource: owner_resource
  operation: GET /orders/{orderId}
  decision: allow
```

次に `bindings:` の中で **`test_id: AUTHZ-OBJ-001` かつ `GET /orders/{orderId}` の項目だけ**を編集します。`review_state: proposed` からその項目の `reason` までを次の内容に置き換えます。行頭の半角スペース2つを残し、ほかの候補は `proposed` のままにします。

```yaml
  review_state: confirmed
  oracle: Only the owner can read the order.
  isolation_verified: true
  allowed_statuses:
  - 404
  reason: Reviewed for this local demo only.
```

保存後に差分を確認し、設定を検証します。`diff` の終了コード 1 は差分があるという意味です。

```bash
diff -u "$draft" "$demo/profile.yaml"
python scripts/security_profile.py validate --spec examples/openapi/orders.yaml --profile "$demo/profile.yaml"
```

`"valid": true` を確認します。エラーが出たら YAML の字下げや、同じ項目を二重に追加していないかを確認してください。

<a id="step-6"></a>

## 6. Postman Collection を生成する

ターミナル B で、手順5で検証した設定と注文の仕様書からテストを作ります。ここではまだ API にリクエストを送りません。

```bash
python scripts/generate_postman.py --spec examples/openapi/orders.yaml \
  --profile "$demo/profile.yaml" --output "$demo/package"
echo "$demo/package/security.collection.json"
```

- `Generated scenarios: 1 (2 requests)` と表示されます。手順4から進んだ場合は、残り18件が `blocked` でも正常です。今回は1件だけを確認しました。
- 表示されたファイルを開き、`item` の中に `AUTHZ-OBJ-001` と、`Owner baseline`、`Non-owner access` の2つの GET リクエストがあることを確認します。

**1シナリオ・2リクエスト**を確認できたら手順7へ進みます。0件なら、[Collection が空の場合](#empty-collection)を確認してください。

<a id="step-7"></a>

## 7. Postman CLI でテストを実行する

ターミナル A で起動したサーバーが動いていることを確認します。

```bash
curl --noproxy '*' -fsS http://127.0.0.1:8765/health
```

応答の `service` が `postman-api-security-kit-demo`、`mode` が `secure-404` の場合だけ進みます。通信に失敗した場合や値が違う場合はテストを実行せず、5-1 の起動状態を確認してください。

生成された `security.environment.json` の値は空です。値を入れたコピーは Git の管理外で非公開にしてください。今回は次の `--env-var` で接続先、2人の架空のトークン、注文番号、本人専用の確認用文字列を渡します。

```bash
postman collection run "$demo/package/security.collection.json" \
  -e "$demo/package/security.environment.json" \
  --env-var "base_url=http://127.0.0.1:8765" \
  --env-var "actor_owner_token=demo-owner-token" \
  --env-var "actor_non_owner_token=demo-peer-token" \
  --env-var "fixture_owner_resource_id=order-1001" \
  --env-var "canary_owner_resource=DEMO-OWNER-CANARY-DO-NOT-SHARE" \
  --no-report-events --ignore-redirects
```

<a id="step-8"></a>

## 8. テスト結果を確認する

ターミナル B で、2件の GET の応答と各検証の `Pass` 表示を確認します。確認用文字列の有無は Postman が自動で検証します。

- [ ] 本人の注文取得は `200 OK` で、本人専用の確認用文字列が含まれます。
- [ ] 別の利用者には `404 Not Found` が返り、確認用文字列は含まれません。
- [ ] 集計表の `assertions` 行が実行3件、失敗0件です。

すべて一致すれば、今回の注文と2人の利用者について、設定どおりに閲覧が制限されました。本人が 200 にならなければ注文番号とトークンを、別の利用者が 403 なら起動モードを確認してください。

テストが終わったら、ターミナル A で **Ctrl+C** を押します。`Stopped local demo` が表示されたら終了です。途中で作業をやめる場合も停止してください。実行結果はターミナル B に表示されます。ファイルには保存されません。

## 困ったとき

| 症状 | 対処 |
| --- | --- |
| `Cannot assess readiness` | `echo "$spec"` でパスを確認し、別のターミナルで手順1〜2をサンプルで試します。自分のファイルだけ失敗する場合は、バージョン、YAML の構文、参照先（`$ref`）を確認します。手順4だけ失敗する場合は仕様書と設定の組み合わせを確認します。 |
| 出力先が既にある | 編集済みの設定には `init` を再実行しません。手順6をやり直す場合は、手順6と7の `$demo/package` を両方とも `$demo/package-2` など未使用の名前に置き換えます。 |
| `unbound` または `unsupported` | 前者はテスト定義に対応する設定がありません。後者は生成処理がその条件に対応していません。`reason` を読み、[テスト生成の説明](generating-tests.md)で対応範囲を確認します。 |
| `ready` や `generated` が出た | `ready` は設定上の準備完了、`generated` はテスト作成済みです。どちらも実行許可やテスト合格を意味しません。[結果の読み方](interpreting-results.md)を確認してください。 |

<a id="empty-collection"></a>

### Collection が空の場合

`Generated scenarios: 0 (0 requests)` と表示され、`security.collection.json` が `"item": []` なら、テストは入っていません。手順7に進まず、`$demo/package/coverage-manifest.json` を開きます。

1. `"outcomes"` の中で `"test_id": "AUTHZ-OBJ-001"` を探し、対象が `GET /orders/{orderId}` か確認します。
2. `status` が `blocked` なら `unmet_requirements` を読みます。`binding_review` は手順5-4のルール、`actor_fixture:owner` などのテストデータと `target_authorization`、`isolated_environment` は手順5-3の設定を確認します。ほかの状態は上の表と `reason` を参照してください。
3. コピーを修正して手順5-4の検証をやり直し、手順6で新しい出力先（例：`$demo/package-2`）に生成します。実際に確認できていない項目は承認しないでください。
4. **1シナリオ・2リクエスト**が生成されたら、手順7の Collection と環境ファイルの両方に新しい出力先を指定します。再び0件なら、新しい出力先の `coverage-manifest.json` を確認します。

## 補足：別の設定と比較する

同じ注文仕様書に、付属の設定例を組み合わせるとどうなるでしょうか。次のコマンドは手順3で作ったファイルを変更しません。

```bash
python scripts/skill_workflow.py readiness --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml
```

ここでは `blocked=1`、`Pending binding reviews: 0` です。設定例には確認済みの対応付けが1件だけありますが、利用者2人と注文1件のデータ、隔離環境、実行許可が未確認です。

個別の不足項目を調べるには、手順4の `readiness` に `--json` を付けて `profile.bindings` の `index`（0始まり）と `missing` を確認します。`python scripts/profile_review.py status --spec "$spec" --profile "$profile"` でも設定ごとの状態を確認できます。
