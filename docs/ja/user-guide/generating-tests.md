# Postmanテストの生成

[ユーザーガイド](README.md) · [English](../../user-guide/generating-tests.md)

許可されたAPIと、担当者による確認が済んだSecurity Profileを用意して実行します。

```bash
python scripts/generate_postman.py \
  --spec your-openapi.yaml \
  --profile /tmp/your-profile.yaml \
  --output /tmp/my-security-tests
```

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

現在Postmanテストを生成できるのは **`AUTHZ-OBJ-001`（パスでID指定）、`AUTHZ-OBJ-004`（クエリでID指定）、`AUTHZ-TENANT-001`（別テナントからの読み取り）**の3種類です。ほかの51件はカタログ上の定義であり、マニフェストには `unbound` や `unsupported` などが記録されます。生成された環境変数ファイルにはトークン、ベースURL、実際のリソースIDは入っていません。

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
