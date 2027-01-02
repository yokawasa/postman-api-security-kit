# 4. セキュリティテストの実行

[ユーザーガイド](README.md) · [English](../../user-guide/running-tests.md)

注文サンプルを続ける場合は[このページの注文サンプル](#order-demo)へ進んでください。

実際のAPIを検証するときは、ソース管理の外にあるPostman環境ファイルへ、許可されたベースURL、所有者と別ユーザーの有効なトークン、確認済みの所有者リソースID、所有者の応答に含まれる固有の確認用文字列を設定します。

現在のBOLAテストが使う変数名は次のとおりです。

```text
base_url
actor_owner_token
actor_non_owner_token
fixture_owner_resource_id
canary_owner_resource
```

## Postman CLIで実行する

```bash
postman collection run /tmp/my-security-tests/security.collection.json \
  -e /tmp/my-security-tests/security.environment.json
```

最初に所有者の読み取りが成功し、その後、別ユーザーへのアクセスで確認済みの `403` または `404` が返る必要があります。`401` は**BOLAテストの成功として扱いません**。無効な認証情報ではオブジェクト単位の認可を検証できないためです。

[ローカルデモ](getting-started.md)では、補助スクリプトが作成した環境ファイルを使用し、`--no-report-events --ignore-redirects` を指定してください。Collectionの**生成処理自体はHTTPリクエストを送信しません**。

実際のAPIに対しては、Postmanへの実行結果の送信が適切か事前に判断してください。ログイン済みのCLIでは、テストデータや応答内容がレポートに含まれる可能性があります。外部へのレポート送信が不要なら `--no-report-events` を追加してください。ローカルの実行結果もGitには含めないでください。

## 実行レポートの作成

```bash
python scripts/run_security_tests.py --demo-local \
  --package /tmp/my-security-tests \
  --output /tmp/my-security-results
```

上記の `--demo-local` は**架空データの127.0.0.1専用**です。実際のAPIに対しては[署名付きの実行承認（英語）](../../execution-reporting.md)を使い、AIエージェントから隔離された実行環境で検証してください。現時点の仕組みは、エージェントがPostman CLIを直接実行することまでは防げません。

このコマンドはPostman CLIでテストを実行し、集計用の `security-execution.json` とJUnit形式のXMLファイルを生成します。[実行・レポートの仕様（英語）](../../execution-reporting.md)も参照してください。

JUnitファイルには失敗したテストの詳細が含まれる可能性があります。実APIのJUnit結果を確認せずに公開成果物としてアップロードしないでください。

## ローカルの追加テスト

Postman CLIがインストールされている場合は、ループバック上の一時サーバーで次のテストも実行できます。

```bash
RUN_POSTMAN_SMOKE=1 python -m unittest discover -s tests -p test_postman_runtime.py -v
```

このテストは実際のデモ用パッケージを用意し、正常なAPIで成功することと、脆弱なAPIで失敗することを確認します。通常の単体テストでは、この追加テストは明示的に有効化しない限りスキップされます。GitHub ActionsのBOLAデモ用ワークフローでも正常・脆弱の両状態を検証します。

[結果の読み方](interpreting-results.md)

<a id="order-demo"></a>

## 注文サンプル

手順3で1シナリオ・2リクエストを確認してから、同じターミナル B で実行します。

ターミナル A で起動したサーバーが動いていることを確認します。

```bash
curl --noproxy '*' -fsS http://127.0.0.1:8765/health
```

応答の `service` が `postman-api-security-kit-demo`、`mode` が `secure-404` の場合だけ進みます。通信に失敗した場合や値が違う場合はテストを実行せず、2-1 の起動状態を確認してください。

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

[手順5で結果を確認し、サーバーを停止](interpreting-results.md#order-demo)します。
