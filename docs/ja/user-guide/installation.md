# インストールと動作確認

[ユーザーガイド](README.md) · [English](../../user-guide/installation.md)

macOS のターミナルまたは Linux の Bash で進めます。Git と Python 3.12 以上を用意してください。オフラインでの確認に Postman アカウントや API キーは不要です。

## 1. ファイルを用意する

すでにダウンロード済みなら、`requirements-dev.txt` があるリポジトリ直下に移動します。初めての方は次を実行します。

```bash
git clone https://github.com/yokawasa/postman-api-security-kit.git
cd postman-api-security-kit
```

## 1コマンドで導入と動作確認

信頼できるチェックアウトで、手動の手順 2 の代わりに次を実行できます。初回はパッケージの取得に通信が必要です。既存の `.venv` があれば再利用し、必要に応じて依存パッケージを更新します。なければ Python 3.12 以上を探して作成します。

```bash
python3 scripts/quickstart.py --install
```

2回目からは、次のコマンドでインストールせずにオフラインで確認できます。

```bash
python3 scripts/quickstart.py
```

`Offline checks passed` が表示されたら、`source .venv/bin/activate` を実行して手順 3 に進みます。依存関係、Skill の配置、ドラフト、合成データの読み取り例、レポートを確認します。対象 API への通信やエージェントの応答品質の評価は行いません。失敗したら、下の手順で Python と依存関係を確認してください。既存の仮想環境は自動で作り直しません。

## 2. 初回のみ依存パッケージを導入する

最初の行で Python のバージョンを確認します。3.12 未満なら、最初の 2 行の `python3` を新しい Python のコマンドに置き換えます。利用できる `.venv` があれば作成の行を省略してください。

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
```

最後に `No broken requirements found.` と表示されれば準備完了です。パッケージの導入時には配布元との通信が必要です。新しいターミナルでは毎回、リポジトリ直下に移動して次を実行してください。

```bash
source .venv/bin/activate
```

## 3. サンプルをオフラインで解析する

```bash
python scripts/pask.py --help
python scripts/pask.py inspect --spec examples/openapi/orders.yaml
```

`GET "/orders/{orderId}"` と、誰が注文を読めるかを尋ねる質問が表示されます。仕様書だけでは認可ルールを決められません。[AI との対話](using-ai-agents.md)または[オフライン解析と YAML 編集](your-openapi.md)で Security Profile にルールを記録し、[共通のレビュー](reviewing-security-profile.md)に進みます。

どちらのドラフトも `python scripts/pask.py readiness --spec "$spec" --profile "$profile"` で確認できます。各変数には手元のファイルのパスを指定します。`--profile` を省くと仕様書だけを解析します。既存のスクリプトも引き続き使えます。

両コマンドとも `--json` で機械可読形式になります。終了コード 0 はレポートの出力成功です。候補なしや準備不足も含むため、`next_steps` を確認してください。入力エラーは標準エラー出力に表示され、終了コードは 2 です。テストの実行や承認は行いません。

`Missing Python dependencies` が表示されたら、`python -m pip --version` の出力に `.venv` が含まれるかを確認して手順 2 をやり直します。

## 次に試すこと

- [ローカルデモ](getting-started.md)には空いているローカルポートが必要です。Collection を実行する場合は [Postman CLI](https://learning.postman.com/docs/postman-cli/postman-cli-overview/) を別途導入・設定します。
- [AI と対話する](using-ai-agents.md)場合は、導入済みの Claude Code または Codex にログインしておきます。
- [自分の OpenAPI を解析する](your-openapi.md)場合は、モデルも API への接続も不要です。

作業が終わったら `deactivate` で仮想環境を抜けます。困ったときは[トラブルシューティング](troubleshooting.md)を参照してください。
