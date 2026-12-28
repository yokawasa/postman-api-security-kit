# はじめに：BOLAの脆弱性を検出する

[ユーザーガイド](README.md) · [English](../../user-guide/getting-started.md)

この手順では、**自分のPC内だけで動く**サンプルAPIを使い、オブジェクト単位の認可不備（BOLA）のテストを体験します。正しい状態では別ユーザーのアクセスが拒否され、脆弱な状態では同じアクセスが許可されます。

## オフラインで6パターンを比較

Python 3.12 以上があれば、リポジトリ直下で次のコマンドを実行できます。標準ライブラリと架空データだけを使います。サーバーの起動や認証は不要です。

```bash
python3 examples/demo/read_patterns.py
```

各行の `OK` は、保護ありの結果が期待どおりで、保護が欠けた比較例でも想定した違いを検出できたことを示します。このデモでは実際の API の安全性は判断できません。Postman の実行件数にも含まれません。

| ケース | 期待する動作 | 比較例で検出する違い |
| --- | --- | --- |
| `parent`（BOLA） | 注文明細は所属する注文からだけ読める | 別の注文でも同じ明細が見える |
| `owner`（BOLA） | 領収書は所有者だけが読める | 別の利用者にも見える |
| `field`（BOPLA） | 一般会員には注文 ID だけが見える | 内部メモも含まれる |
| `role`（BFLA） | 監査担当者だけが集計を読める | 一般会員にも見える |
| `tenant` | 自テナントの全注文だけが見える | 別テナントの注文が1件混ざる |
| `approval` | 承認済みの領収書だけ公開される | 承認待ちでも公開される |

1件だけ詳しく見るには、次の `field` を表のケース名に置き換えます。

```bash
python3 examples/demo/read_patterns.py --case field
```

結果のペアは `Inputs` の順です。`field` では左がスタッフ、右が一般会員です。`Protected` と `Comparison` の右側で `internal_note` の有無を比べてください。選んだ例がすべて期待どおりなら終了コード0、期待と異なる結果があれば1を返します。ここで終了しても構いません。続く手順はローカル API を使う別の演習です。

## 準備するもの

[初期設定](installation.md)を終え、リポジトリ直下で仮想環境を有効にします。ポート 8765 が空いていることを確認してください。手順 3 と 4 には設定済みの Postman CLI が必要です。未導入の場合は[Python だけで確認](#postman-cliがない場合)できます。

## 1. 正常なサンプルAPIを起動する

**ターミナルA**で実行します。

```bash
python examples/demo/server.py --mode secure --port 8765
```

サーバーは `127.0.0.1` でのみ待ち受けます。別のターミナルを開く間も起動したままにしてください。

動作を確認します。

```bash
curl -sS http://127.0.0.1:8765/health
curl -i -H 'Authorization: Bearer demo-owner-token' http://127.0.0.1:8765/orders/order-1001
curl -i -H 'Authorization: Bearer demo-peer-token' http://127.0.0.1:8765/orders/order-1001
```

所有者には `200` が返り、応答に `DEMO-OWNER-CANARY-DO-NOT-SHARE` が含まれます。別ユーザーには `403` が返ります。ここで使うトークンは**サンプル専用の架空の値**です。

## 2. Postmanテストを生成する

リポジトリのルートで、**ターミナルB**から次を実行します。

```bash
source .venv/bin/activate
demo=$(mktemp -d)
echo "$demo"
python examples/demo/prepare.py --port 8765 --output "$demo/package"
```

この補助スクリプトは、ローカルAPIの `/health` にある識別子と動作モードを確認し、架空データ専用のSecurity Profileを組み立てます。Collectionの生成には、実API向けと同じ生成処理を使います。

```text
$demo/package/
├── security.collection.json
├── security.environment.json
└── coverage-manifest.json
```

**1シナリオ・2リクエスト**が生成される想定です。ほかのカタログ項目は未設定としてマニフェストに記録されます。環境ファイルには架空のデモ用の値だけが入ります。実際の認証情報と置き換えたり、Gitにコミットしたりしないでください。

ターミナル B を開いたままにしてください。後の手順でも同じ `$demo` を使います。

## 3. Postman CLIでテストする

```bash
postman collection run "$demo/package/security.collection.json" \
  -e "$demo/package/security.environment.json" \
  --no-report-events --ignore-redirects
```

正常なAPIでは、所有者による読み取りは `200`、別ユーザーによる読み取りは `403` です。所有者の応答に確認用文字列があり、別ユーザーの応答にはないことを含む**3つの検証が成功**する想定です。

## 4. 意図的な脆弱性を検出する

ターミナルAで `Ctrl+C` を押して停止し、同じポートで脆弱なモードを起動します。

```bash
python examples/demo/server.py --mode vulnerable --port 8765
```

手順3と**同じCollectionと環境ファイル**を使って、再度Postman CLIを実行します。今度は別ユーザーに本来見せてはいけない注文データが `200` で返り、確認用文字列も漏えいします。そのため、**セキュリティテストは失敗し、終了コードは非0**になる想定です。

この失敗はデモの失敗ではありません。意図的に混入したBOLAの問題を検出したことを示します。

## 5. 生成内容を確認する

```bash
python -m json.tool "$demo/package/coverage-manifest.json"
```

ここには**生成されたテスト**の情報が記録されています。実行時の合否は含まれません。詳しくは[結果の読み方](interpreting-results.md)を参照してください。

## Postman CLIがない場合

```bash
python -m unittest discover -s tests -p test_demo_api.py -v
```

Pythonの単体テストで、正常な `200/403/401`、脆弱な `200`、Collection生成を確認できます。ただし、**生成したPostmanのJavaScript自体は実行しません**。CLIをインストールした後に実行できる追加テストは[テストの実行](running-tests.md)を参照してください。

## 安全上の注意

このサンプルは意図的に脆弱なAPIを含みます。サーバーは `127.0.0.1` にのみ接続し、データベースや実際の資格情報は使いません。共有ネットワークや本番環境に公開・配置しないでください。

補助スクリプトは `127.0.0.1` への直接接続のみを許可し、プロキシ設定と転送を無視し、想定するサービス識別子と動作モードを確認します。ただし、この識別子は認証ではないため、別のローカルプロセスが同じ応答を模倣できる可能性があります。**自分で起動したデモサーバーにのみ接続してください。**

## 終了する

ターミナル A で `Ctrl+C` を押してサーバーを停止します。続けて[AI とテストを計画する](using-ai-agents.md)か、[自分の OpenAPI を解析する](your-openapi.md)手順に進めます。
