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
