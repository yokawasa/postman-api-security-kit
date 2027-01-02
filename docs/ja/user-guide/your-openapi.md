# OpenAPI 仕様書から認可テストの候補と不足情報を確認する

[ユーザーガイド](README.md) · [English](../../user-guide/your-openapi.md)

注文番号から注文を取得する API があるとします。仕様書には取得方法が書かれていても、「注文した本人以外にも見せてよいか」までは分からないことがあります。

この手順では、仕様書から**どの操作をテストできそうか**を探し、**テストを作る前に何を確認すべきか**を調べます。たとえば、別の利用者が同じ注文を読めないことを検証するには、誰の注文か、誰に閲覧を許すか、拒否時に何を返すかを決める必要があります。

すべて手元のファイルだけで進めます。AI、Postman、起動中の API は不要です。**注文サンプルでは、テストが0件になる理由を説明できたら完了です。** API の動作を試したい方は[ローカルデモ](getting-started.md)に進んでください。

## 1. 読み込む仕様書と保存先を決める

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

## 2. テストしたい操作を探す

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

## 3. 候補を設定ファイルに書き出す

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

## 4. 設定の正しさと準備状況を別々に確認する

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

## 5. テストの生成を試し、結果を確認する

今の設定から Postman 用のテスト一式（Collection）をどこまで作れるか確認します。API にリクエストは送りません。**再生成するときは、先頭行を `package="$work/package-2"` など、まだ存在しないフォルダ名に変更してください。**

```bash
package="$work/package"
python scripts/generate_postman.py --spec "$spec" --profile "$profile" --output "$package"
echo "$package"
```

注文サンプルで `Generated scenarios: 0 (0 requests)` と表示されたら、生成処理は完了しています。同じ出力の `blocked=19` は確認待ちの19件、`unbound=36` は設定に対応付けがない36件です。

表示されたフォルダの **`coverage-manifest.json`** をエディタで開きます。

1. `"outcomes"` を検索し、その中で `"test_id": "AUTHZ-OBJ-001"` を探します。冒頭の対応テスト一覧にも同じ番号があるので注意してください。
2. `operation` が `GET /orders/{orderId}` であることを確認します。
3. `"status": "blocked"` の下にある `unmet_requirements` を読みます。ここに生成を止めた理由が並びます。

| 不足項目 | API 担当者やテスト環境の管理者に確認すること |
| --- | --- |
| `binding_review` | 注文した本人だけが閲覧できるのか。同じ会社の利用者にも共有するのか。拒否時は 403、404、または両方のどれを許すか。 |
| `actor_fixture:owner`、`actor_fixture:non_owner` | 本人と別の利用者を表すテスト用アカウントがあり、ロールと所属先を確認できるか。 |
| `resource_fixture:owner_resource` | 本人が所有するテスト用の注文を用意できるか。 |
| `isolated_environment`、`target_authorization` | 環境が隔離されているか。誰がどの範囲のテストを許可したか。 |

自分の API では、手順3の `test_id`、メソッド、パスがすべて一致する項目を確認します。同じテストが複数の操作に対応する場合があります。

注文サンプルでは同じフォルダの `security.collection.json` は `"item": []` になります。`security.environment.json` は実行時の値を入れるファイルで、初期値は空です。今回はどちらも編集しません。後で値を入れたコピーは Git の管理外で非公開にしてください。

## 6. 完了を判断し、次の作業を決める

**注文サンプル**では、次の3つを確認できたら完了です。

- [ ] 注文を1件取得する操作と、本人以外の閲覧を拒否する候補を見つけた。
- [ ] `profile.yaml` は `valid` でも、ルールは `proposed` のままだと確認できた。
- [ ] Collection が空の理由を `unmet_requirements` から1つ説明できる。

**自分の API** では件数は変わります。対象の操作と不足項目を控え、上の表を使って確認します。回答を得たら[設定項目の説明](security-profile.md)と[記入例](../../../examples/security-profile.example.yaml)を参照して `profile.yaml` を編集し、手順4から再開します。トークンや実際の ID は書かず、不明な項目は未確定のままにします。テストを生成するためだけに承認フラグを変更しないでください。

**後日再開する場合**は、リポジトリ直下で `source .venv/bin/activate` を実行します。`spec` に仕様書のパス、`work` に作業フォルダのパス、`profile` に保存した設定ファイルのパスを再設定します。`init` は繰り返さず、手順4で検証した後、手順5で新しい出力先を指定します。

作業フォルダは一時保存です。設定とレポートには操作パスなどが含まれます。必要なファイルは許可された非公開の場所に保管してください。

## 困ったとき

| 症状 | 対処 |
| --- | --- |
| `Cannot assess readiness` | `echo "$spec"` でパスを確認し、別のターミナルで手順1〜2をサンプルで試します。自分のファイルだけ失敗する場合は、バージョン、YAML の構文、参照先（`$ref`）を確認します。手順4だけ失敗する場合は仕様書と設定の組み合わせを確認します。 |
| 出力先が既にある | 編集済みの設定には `init` を再実行しません。再生成時は手順5の先頭行を `package="$work/package-2"` など未使用の名前に変更します。 |
| `unbound` または `unsupported` | 前者はテスト定義に対応する設定がありません。後者は生成処理がその条件に対応していません。`reason` を読み、[テスト生成の説明](generating-tests.md)で対応範囲を確認します。 |
| `ready` や `generated` が出た | `ready` は設定上の準備完了、`generated` はテスト作成済みです。どちらも実行許可やテスト合格を意味しません。[結果の読み方](interpreting-results.md)を確認してください。 |

## 補足：別の設定と比較する

同じ注文仕様書に、付属の設定例を組み合わせるとどうなるでしょうか。次のコマンドは手順3で作ったファイルを変更しません。

```bash
python scripts/skill_workflow.py readiness --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml
```

ここでは `blocked=1`、`Pending binding reviews: 0` です。設定例には確認済みの対応付けが1件だけありますが、利用者2人と注文1件のデータ、隔離環境、実行許可が未確認です。

個別の不足項目を調べるには、手順4の `readiness` に `--json` を付けて `profile.bindings` の `index`（0始まり）と `missing` を確認します。`python scripts/profile_review.py status --spec "$spec" --profile "$profile"` でも設定ごとの状態を確認できます。
