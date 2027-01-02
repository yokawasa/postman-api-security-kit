# 自分の OpenAPI ファイルをオフラインで解析する

[ユーザーガイド](README.md) · [English](../../user-guide/your-openapi.md)

手元での処理が許可されたファイルを使います。AI クライアント、Postman、稼働中の API は不要です。テスト候補、確認用の Security Profile、テストを生成できるかどうかを示すレポートが得られます。

## 1. ファイルを指定する

[初期設定](installation.md)を済ませ、リポジトリ直下の同じターミナルで進めます。初回は下の例をそのまま試してください。自分の仕様書で試す際は `spec=` の行を `spec="$HOME/Documents/My API/openapi.yaml"` のように置き換えます。非公開ファイルは Git の管理外に置き、認証情報、個人情報、実データの ID を除いたローカルコピーを使います。

```bash
source .venv/bin/activate
spec=examples/openapi/orders.yaml
work=$(mktemp -d)
echo "$work"
python scripts/skill_workflow.py readiness --spec "$spec"
```

表示された作業ディレクトリのパスを控えます。一時保存なので、必要な成果物は作業終了前に許可された非公開の場所へ保管してください。

サンプルの5操作のうち、対話で扱えるのは `GET /orders/{orderId}` の1操作です。構造が一致する定義は55件中19件で、この操作の候補は所有者限定とテナント内共有の2種類です。どちらが適用されるかは仕様書だけでは分かりません。目的の操作が候補にない場合は、ドラフト作成を止めて対象範囲を確認してください。

## 準備状況をまとめて確認する

Profile がなければ確認待ちの件数は不明です。付属の注文サンプルと対応する Profile を使って違いを確認できます。

```bash
python scripts/skill_workflow.py readiness --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml
```

この例ではルール確認待ちは0件ですが、利用者2件と注文1件のテストデータが未検証で、実行許可と環境分離も未確認のため、1件が `blocked` です。自分のファイルでは両方のパスを置き換えてください。件数は Profile 全体が対象で、同じデータの重複は除きます。

`--json` を付けると、`profile.bindings[].index` で元のルール、`missing` で不足項目を確認できます。番号は0始まりです。一致するルールがない操作と、対象外のルールしかない操作は別々に表示されます。結果には操作パスが含まれるため非公開で扱います。終了コード0は診断完了を示します。`ready` は申告上の状態で、生成可否や実行許可は別途確認が必要です。

エージェントには「この仕様書と Profile の準備状況をローカルで確認し、未確認事項と次の作業を一つ教えてください。ファイル変更と API 通信は禁止です」と依頼できます。

## 2. ひな形を確認する

```bash
profile="$work/profile.yaml"
python scripts/security_profile.py init --spec "$spec" --output "$profile"
python scripts/security_profile.py validate --spec "$spec" --profile "$profile"
python scripts/profile_review.py status --spec "$spec" --profile "$profile"
```

作業ディレクトリの `profile.yaml` を手元で開きます。仕様書だけでは分からないルールを記録するファイルです。編集する前に API 担当者に以下を確認します。

| 質問 | 確認する内容 |
| --- | --- |
| データの所有者は誰か | 所有者とリソースの別名が管理下のテストデータと対応しているか。 |
| 他に誰が閲覧できるか | ロール、テナントの境界、共有のルール。 |
| 拒否時に何を返すか | 仕様で定められた応答だけを記録します。対応する拒否コードは 403 と 404 です。 |
| 誰がどの環境でのテストを許可したか | 許可の範囲、環境の隔離、テストデータの確認状況を別々に確認します。 |

トークンや実際のオブジェクト ID は書き込まず、分からない項目は未確定のままにします。編集後は `validate` と `status` だけを再実行します。`init` は新規作成用です。[Security Profile の項目説明](security-profile.md)と[設定例](../../../examples/security-profile.example.yaml)も参照してください。

## 3. 生成結果を確認する

サンプルでは未編集のひな形を使います。自分の仕様書の場合は対応する設定を先に確認します。出力先は毎回、新しいディレクトリを指定してください。

```bash
python scripts/generate_postman.py --spec "$spec" --profile "$profile" --output "$work/package"
python -m json.tool "$work/package/coverage-manifest.json" | sed -n '1,40p'
```

注文サンプルの初期状態では形式検証に通っても実行準備済みの項目は 0 件で、Collection は空です。出力例は `Generated scenarios: 0 (0 requests)` です。

| `package/` のファイル | 見るところ |
| --- | --- |
| `coverage-manifest.json` | `outcomes` で操作を探し、生成を止めた理由や対象外の理由を確認します。 |
| `security.collection.json` | `item` が空の配列なら、実行できるシナリオは生成されていません。 |
| `security.environment.json` | 初期値は空です。値を入れたコピーは非公開で管理します。 |

Collection を埋めるために承認フラグを変更しないでください。シナリオを生成した段階では合否は分かりません。実行まで試す場合は別の[ローカルデモ](getting-started.md)を使います。[テストの生成](generating-tests.md)と[結果の読み方](interpreting-results.md)も参照してください。
