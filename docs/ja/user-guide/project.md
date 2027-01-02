# 認可ルールのレビューを再開する

[ユーザーガイド](README.md) · [English](../../user-guide/project.md)

[セットアップ](installation.md)後、信頼できるリポジトリ直下で実行します。匿名化した仕様書と架空のラベルを使い、パスや回答に認証情報や実データを含めないでください。

```bash
.venv/bin/python scripts/pask.py init --spec examples/openapi/orders.yaml
.venv/bin/python scripts/pask.py draft
.venv/bin/python scripts/pask.py review
```

注文の例では `owner_only`、`user`、`team`、`user`、`team`、`404` を順に入力します。[AI との対話](using-ai-agents.md)で回答ファイルを作った場合は、2行目の `draft` を `draft --answers "$answers"` に置き換えます。どちらも同じ処理で提案と検証を行います。全候補を[手動で編集](your-openapi.md)する場合は `draft --inventory` を使い、別のコピーで作業します。

マトリクスで対象と未設定の操作を確認します。`confirm` で確定、`edit` で拒否コードを変更し、差分を確認して `save` を入力すると、検証済みのコピーができます。`skip` と `unresolved` は後で再確認できます。それ以外は取り消しです。不明点や矛盾は API の担当者に確認します。確定するのは認可ルールだけです。テストデータ、隔離、実行許可は[共通レビュー](reviewing-security-profile.md)で別々に確認します。

新しいターミナルで同じディレクトリに移り、`.venv/bin/python scripts/pask.py status` を実行します。ドラフト、確認済みコピー、マトリクス、準備状況のパスが分かります。`.postman-security/` は非公開で Git 管理から除外し、匿名化して確認したルールのコピーや仕様書だけを共有します。ファイルの変更や紛失は終了コード 1、状態の異常は 2 です。元のファイルを復元するか別の場所で開始します。初期化し直すときは過去の記録を消さず、ディレクトリ全体を安全な場所へ退避します。作業ディレクトリごとに1プロジェクトを使います。

## 7種類のサンプル

例ごとに別のディレクトリを使い、Python、スクリプト、仕様書は絶対パスで指定します。他のリポジトリでは先に `.gitignore` に `.postman-security/` を追加します。仕様書は `examples/openapi/` にあります。表示が想定と一致した場合だけ確定します。データと対象環境は未確認のままです。

| 仕様書 | draft のオプション | 順番に入力する回答 |
| --- | --- | --- |
| orders.yaml | なし | owner_only, user, team, user, team, 404 |
| orders-query.yaml | なし | owner_only, user, team, user, team, 404 |
| orders-tenant.yaml | 任意で `--shared-reader-role reader` | tenant_shared_cross_denied, user, a, user, b, 404 |
| tenant-list.yaml | `--policy tenant_list` | a, user, yes |
| field-visibility.yaml | `--policy fields_detail` | 1, a, owner, reader, id description, unitCost, yes |
| field-visibility.yaml | `--policy fields_list` | 0, a, owner, reader, id description, unitCost, yes |
| role-read.yaml | `--policy admin_only` | a, 404, yes |

Codex と Claude Code の動作確認では、各クライアントに表の1行をオフラインで進め、不足情報を質問し、操作と期待するアクセスを表示して確定前に止まるよう依頼します。保存したマトリクスと拒否コードを手動入力の場合と比較します。AI も同じ対話型 CLI を使えます。回答ファイルは最初の3行に対応します。CLI 自動テストは7種類を対象とし、両クライアントの実測は未実施です。
