# 1-B. OpenAPI 仕様書をオフラインで解析し、Security Profile のドラフトを作成する

[ユーザーガイド](README.md) · [English](../../user-guide/your-openapi.md)

付属の注文サンプルか自分の仕様書を使い、テスト候補と不足情報を確認します。AI、Postman、起動中の API は不要です。すでに AI とドラフトを作った方は[共通手順2](reviewing-security-profile.md)へ進んでください。

| 手順 | 内容 |
| --- | --- |
| 1 | [OpenAPI 仕様書を指定する](#step-1) |
| 2 | [テスト候補を確認する](#step-2) |
| 3 | [Security Profile のドラフトを作成する](#step-3) |
| 4 | [Security Profile を検証し、不足情報を確認する](#step-4) |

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
python scripts/pask.py readiness --spec "$spec"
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
python scripts/pask.py readiness --spec "$spec" --profile "$profile"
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

**注文サンプルでは、ここで `ready=0` でも正常です。**

<a id="order-demo"></a>

**次は[共通手順2で Security Profile を確認・編集・検証](reviewing-security-profile.md)します。** ターミナルは開いたままにしてください。注文サンプルでは「1-B」を選び、自分の仕様書では「自分の API」を選びます。

**後日再開する場合**は、リポジトリ直下で `source .venv/bin/activate` を実行します。`spec` に仕様書のパス、`work` に作業フォルダのパス、`profile` に保存した設定ファイルのパスを再設定します。`init` は繰り返さず、[このページの手順4で Security Profile を再検証](#step-4)します。

作業フォルダは一時保存です。設定とレポートには操作パスなどが含まれます。必要なファイルは許可された非公開の場所に保管してください。

## 困ったとき

| 症状 | 対処 |
| --- | --- |
| `Invalid arguments` | `python scripts/pask.py readiness --help` でオプションを確認します。 |
| `Offline analysis failed` | `python3 scripts/quickstart.py` でローカル環境を確認します。 |
| `Cannot read --spec` / `Invalid --spec input` | `echo "$spec"` でパスを確認し、読み取り権限、OpenAPI のバージョン、YAML の構文、参照先（`$ref`）を確認します。 |
| `Cannot read --profile` / `Invalid --profile input` | `echo "$profile"` でパスと対象ファイルを確認し、読み取り権限を確認してから、手順4で仕様書と設定の組み合わせを検証します。 |

## 補足：別の設定と比較する

同じ注文仕様書に、付属の設定例を組み合わせるとどうなるでしょうか。次のコマンドは手順3で作ったファイルを変更しません。

```bash
python scripts/pask.py readiness --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml
```

ここでは `blocked=1`、`Pending binding reviews: 0` です。設定例には確認済みの対応付けが1件だけありますが、利用者2人と注文1件のデータ、隔離環境、実行許可が未確認です。

個別の不足項目を調べるには、手順4の `readiness` に `--json` を付けて `profile.bindings` の `index`（0始まり）と `missing` を確認します。`python scripts/profile_review.py status --spec "$spec" --profile "$profile"` でも設定ごとの状態を確認できます。
