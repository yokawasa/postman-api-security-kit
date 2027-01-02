# 3. Postmanテストの生成

[ユーザーガイド](README.md) · [English](../../user-guide/generating-tests.md)

注文サンプルを続ける場合は[このページの注文サンプル](#order-demo)へ進んでください。

許可されたAPIと、担当者による確認が済んだSecurity Profileを用意して実行します。

```bash
python scripts/generate_postman.py \
  --spec your-openapi.yaml \
  --profile /tmp/your-profile.yaml \
  --output /tmp/my-security-tests
```

自分の API では、例のパスを自分の仕様書、検証したコピー、未使用の出力先に置き換えます。予定したテストが生成され、実行許可を確認できたら[手順4](running-tests.md)へ進みます。

生成されるのは、Postman Collection v2.1、**値が空の環境変数ファイル**、生成状況を記録する `coverage-manifest.json` の3ファイルです。既存の出力ディレクトリは上書きしないため、別の保存先を指定してください。

## Collectionが空になる理由

`security.collection.json` の `"item": []` が空なのは、必ずしもエラーではありません。`examples/security-profile.example.yaml` は意図的にテスト生成を止める設定です。対象APIの検証許可、隔離された環境、確認済みのテストデータ、明示的な認可ルール、確認済みの対応付けが揃うまではテストを生成しません。

理由はマニフェストで確認できます。

```bash
python - <<'PY'
import json
p = json.load(open("/tmp/my-security-tests/coverage-manifest.json"))
for row in p["outcomes"]:
    if row["test_id"] == "AUTHZ-OBJ-001":
        print(json.dumps(row, indent=2))
PY
```

GET テンプレートは7種類で、残り48件は定義のみです。生成された環境変数ファイルにはトークン、ベース URL、実際のリソース ID は入りません。

**すぐにリクエスト入りのCollectionを確認したい場合は、[はじめに](getting-started.md)のローカル専用デモ、または[クエリBOLA・テナント間認可デモ（英語）](../../read-authorization-templates.md)を使ってください。** デモ用の承認設定を実際のAPIへコピーしないでください。

[結果の読み方](interpreting-results.md)

## 共有を許可した利用者の読み取りを確認する

[テナントのサンプル](../../../examples/security-profile-tenant.example.yaml)を手元にコピーし、`AUTHZ-TENANT-001` のバインディングに `shared_reader: same_tenant_peer` を追加します。変更は API の管理者とレビューしてください。同じ対象と操作について所有者と別利用者の両方に `allow` が明記され、別利用者に確認用の文字列を見せてよい場合に使います。3人が別の利用者であることと所属テナントを確認します。トークンの違いだけでは別人と判断できません。付属のランナーはトークンが重複していると実行を開始しません。Postman で直接実行した場合は停止せず、スクリプトがエラーになってもリクエストは送信され、アサーションが成功と表示されることがあります。スクリプトエラーがある実行は失敗として扱ってください。設定を省略すると従来どおり2件のリクエストを生成します。

デモでは[ローカルサーバー](getting-started.md)を secure モードで起動し、別の端末で以下を実行します。デモが共有設定を追加するので、ファイルの編集は不要です。

```bash
work=$(mktemp -d)
python examples/demo/prepare.py --shared-read --port 8765 --output "$work/package"
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
python scripts/coverage_report.py --package "$work/package" --execution "$work/results/security-execution.json"
```

3つのルールに対して4件のアサーションが成功します。同じポートで `--mode overrestricted` に切り替えてサーバーを再起動し、新しい作業ディレクトリで同じ手順を繰り返します。実行コマンドが終了コード 1 を返した後もレポートを確認してください。同一テナントの別利用者だけが失敗します。`--mode vulnerable` では別テナントからのアクセス拒否だけが失敗します。所有者の事前確認が失敗した場合は、残りの2つが不明になります。

## 一覧取得でテナントの範囲を確認する

[ローカルデモ](getting-started.md)を secure モードで起動します。別の端末で、テナントの絞り込み条件を送らずに一覧を取得します。

```bash
work=$(mktemp -d)
python examples/demo/prepare.py --list-scope --port 8765 --output "$work/package"
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
python scripts/coverage_report.py --package "$work/package" --execution "$work/results/security-execution.json"
```

GET 1件でアサーション3件が成功します。`--mode vulnerable` で再起動し、新しいディレクトリで繰り返します。別テナントの注文が混ざるため、テナントと ID 集合の検査が失敗します。`--mode overrestricted` では注文が欠けるため、ID 集合の検査だけが失敗します。どちらも終了コードは 1 です。失敗後もレポートのコマンドを実行してください。

自分の API では[仕様](../../../examples/openapi/tenant-list.yaml)と[未承認のプロファイル](../../../examples/security-profile-list.example.yaml)を参考に、`AUTHZ-TENANT-003` のルールとバインディングの両方に `filtered` を指定します。対象は Bearer 認証の固定パスの GET で、文字列の `id` と `tenantId` を持つオブジェクトを JSON 配列で全件返すものです。パラメーターは任意のクエリ `tenantId` に限ります。このパラメーターがない場合は手動レビュー後に構造判定を上書きする理由を記録します。ページ分割、オブジェクトで包んだ一覧、空の一覧は対象外です。

利用者を確認し、少なくとも2テナントにテストデータを用意して、隔離を確認してから `isolation_verified` を設定します。非公開の実行環境で `list_orders_tenant` に期待するテナント、`list_orders_ids` に閲覧できる全 ID を `["a","b"]` のような JSON 文字列で設定します。変数名にはリソースのテストデータの別名が入ります。期待値は応答を見る前にテストデータから決めます。順序は問いません。重複、欠落、想定外の ID は失敗です。実際の API には[独立した承認](running-tests.md)が必要です。

200 以外の応答や JSON 配列以外の本文では、実行は失敗し、一覧の範囲は判定不能になります。複数の一覧を設定すると期待値を区別するため変数名にルール ID の末尾が入ります。生成された変数名を使ってください。

## フィールド単位の表示制御を確認する

[ローカルデモ](getting-started.md)を secure モードで起動します。別の端末で詳細取得を試し、新しいディレクトリで `--fields list` に変えて一覧も確認します。

```bash
work=$(mktemp -d)
python examples/demo/prepare.py --fields detail --port 8765 --output "$work/package"
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
python scripts/coverage_report.py --package "$work/package" --execution "$work/results/security-execution.json"
```

両方の GET が 200 を返し、同じ想定レコードを取得できることが前提です。所有者には公開項目と保護項目の両方に値が入り、閲覧者には全件で `id` と `description` だけが返れば、4件のアサーションが成功します。`--mode vulnerable`（保護項目が null で残る）または `--mode overrestricted`（説明が欠落）で再起動すると、閲覧者のルールが失敗し、終了コードは 1 になります。失敗時もレポートを確認してください。所有者の基準を満たさない場合は判定不能です。基準を満たした場合、閲覧者の 200 応答のいずれかのレコードに保護項目があれば、ID が一致しなくても失敗します。それ以外のレコード不一致は判定不能です。

[仕様](../../../examples/openapi/field-visibility.yaml)と未承認の[詳細用](../../../examples/security-profile-field-detail.example.yaml)・[一覧用](../../../examples/security-profile-field-list.example.yaml)プロファイルを参照してください。同一テナントの異なる2アカウントとデータの隔離を確認してから `isolation_verified` を設定します。別々のトークンと、応答とは独立に確認した `fixture_orders_id` または重複のない文字列の空でない JSON 配列 `list_orders_ids` を用意します。Bearer 認証の GET で、末尾に ID が1つある詳細取得か、パラメータのない全件配列に対応します。`AUTHZ-PROP-006` のバインディングを手書きする場合は、`structural_override: true` と20文字以上の `structural_override_reason` も必要です。カタログの定義がクエリの識別子を前提としているためです。一覧用の例と同様に、ルートを確認してから追加してください。対象はトップレベルのスカラー項目です。ネスト、マスキング、値の一致は検証しません。実環境には[独立した承認](running-tests.md)が必要です。

変数名は生成された `security.environment.json` で確認してください。同じフィールド検証テンプレートに2つ目の `filtered` 設定を追加すると、各変数の `_id` または `_ids` の前にルール固有の文字列が付きます。既存の実行用設定も更新してください。アサーション3件のフィールド検証の試作版を使った場合は、保護項目の独立した検証結果がないため、パッケージを再生成し、改めて承認を受けて再実行してからレポートを作成してください。

## ロールによるアクセス制限を確認する

[ローカルデモ](getting-started.md)を secure モードで起動し、別の端末で次のコマンドを実行します。

```bash
work=$(mktemp -d)
python examples/demo/prepare.py --role-read --port 8765 --output "$work/package"
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
python scripts/coverage_report.py --package "$work/package" --execution "$work/results/security-execution.json"
```

同じレポートを2つのアカウントで取得します。管理者には 200 と `canary` に想定した文字列が返り、一般メンバーにはその文字列を含まない 403 が返れば、3件のアサーションが成功します。`--mode vulnerable` で再起動すると一般メンバーのルールが失敗します。`--mode overrestricted` では管理者のルールが失敗し、一般メンバーの判定は不明になります。新しいディレクトリで手順を繰り返し、終了コードが 1 でもレポートを確認してください。

`AUTHZ-FUNC-008` は[仕様](../../../examples/openapi/role-read.yaml)と[未承認のプロファイル](../../../examples/security-profile-role.example.yaml)を参考に手動で設定します。Bearer 認証の固定パスの GET で、パラメータとリクエストボディは使いません。同一テナントの有効な2アカウント、管理者と一般メンバーのロール、レポートの隔離を確認してから `isolation_verified` を設定します。非公開の実行環境に別々のトークンと、事前に用意した一意の合成文字列 `canary_report` を設定します。複数のレポートでは生成された変数名を使ってください。拒否は仕様で定めた 403 または 404 に限ります。この文字列の検査だけでは他のデータの漏えいや認証情報の有効性は確認できません。実環境には[独立した承認](running-tests.md)が必要です。

<a id="order-demo"></a>

## 注文サンプル

[手順2で検証したコピー](reviewing-security-profile.md#order-demo)を使います。

ターミナル B で、コピーと注文の仕様書からテストを作ります。ここではまだ API にリクエストを送りません。

```bash
python scripts/generate_postman.py --spec examples/openapi/orders.yaml \
  --profile "$demo/profile.yaml" --output "$demo/package"
echo "$demo/package/security.collection.json"
```

- `Generated scenarios: 1 (2 requests)` と表示されます。1-B から進んだ場合は、残り18件が `blocked` でも正常です。今回は1件だけを確認しました。
- 表示されたファイルを開き、`item` の中に `AUTHZ-OBJ-001` と、`Owner baseline`、`Non-owner access` の2つの GET リクエストがあることを確認します。

**1シナリオ・2リクエスト**を確認できたら[手順4（テストの実行）](running-tests.md#order-demo)に進みます。0件なら、[Collection が空の場合](#empty-collection)を確認してください。

### 困ったとき

| 症状 | 対処 |
| --- | --- |
| 出力先が既にある | 編集済みの設定には `init` を再実行しません。手順3をやり直す場合は、手順3と4の `$demo/package` を両方とも `$demo/package-2` など未使用の名前に置き換えます。 |
| `unbound` | このテスト定義に対応する設定がありません。対象にする予定のテストだけ、Security Profile の `bindings` に該当のテスト ID があるか確認します。 |
| `unsupported` | この条件では生成できません。`coverage-manifest.json` の該当する操作の `reason` を読み、仕様書のどの条件が対応範囲外か確認します。 |
| `ready` や `generated` が出た | `ready` は設定上の準備完了、`generated` はテスト作成済みです。どちらも実行許可やテスト合格を意味しません。[結果の読み方](interpreting-results.md)を確認してください。 |

<a id="empty-collection"></a>

### Collection が空の場合

`Generated scenarios: 0 (0 requests)` と表示され、`security.collection.json` が `"item": []` なら、テストは入っていません。手順4に進まず、`$demo/package/coverage-manifest.json` を開きます。

1. `"outcomes"` の中で `"test_id": "AUTHZ-OBJ-001"` を探し、対象が `GET /orders/{orderId}` か確認します。
2. `status` が `blocked` なら `unmet_requirements` を読みます。`binding_review` は手順2-4のルール、`actor_fixture:owner` などのテストデータと `target_authorization`、`isolated_environment` は手順2-3の設定を確認します。ほかの状態は上の表と `reason` を参照してください。
3. コピーを修正して手順2-4の検証をやり直し、手順3で新しい出力先（例：`$demo/package-2`）に生成します。実際に確認できていない項目は承認しないでください。
4. **1シナリオ・2リクエスト**が生成されたら、手順4の Collection と環境ファイルの両方に新しい出力先を指定します。再び0件なら、新しい出力先の `coverage-manifest.json` を確認します。
