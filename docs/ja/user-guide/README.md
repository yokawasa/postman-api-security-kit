# ユーザーガイド

[ドキュメント](../README.md) · [English](../../user-guide/README.md)

このツールは、OpenAPI 仕様書だけでは判断できない認可ルールを **Security Profile** に明記し、Postman で実行できるセキュリティテストに変換します。

たとえば、仕様書から「注文番号を指定して注文を取得できる」と分かっても、「本人だけが閲覧でき、別の利用者には 404 を返す」とは限りません。このルールと、検証に使う利用者や注文の情報を Security Profile に記録します。

まず[インストールと動作環境](installation.md)を確認してください。

[1操作に絞ってレビューし、後で再開する](project.md)

## 1. Security Profile の作成方法を選ぶ

**1-A と 1-B はどちらか一方を選びます。** 初めてなら、どちらも付属の注文サンプルで試せます。

| 比較項目 | 1-A　AI エージェントを利用 | 1-B　OpenAPI をオフライン解析 |
| --- | --- | --- |
| 手順書 | [AI とドラフトを作る](using-ai-agents.md) | [CLI でドラフトを作る](your-openapi.md) |
| 操作方法 | Claude Code または Codex との対話 | ターミナルでコマンドを実行 |
| テスト候補の抽出 | AI が解析結果をもとに候補選びを支援 | ツールが仕様書から候補を抽出 |
| 認可ルールの設定 | AI が質問し、回答をドラフトに反映 | 利用者が YAML を編集 |
| 成果物 | Security Profile のドラフト、回答、認可マトリクス、未確認事項の一覧 | Security Profile のドラフト |
| AI の必要性 | 必要 | 不要 |

所有者だけが閲覧できるルールを対話で整理するなら **1-A**、自分の仕様書を外部に送らずに複数の候補を調べるなら **1-B** が適しています。

## 2〜5. ドラフト作成後の共通手順

どちらの方法でも、ドラフトの内容は人が確認します。注文サンプルでは、別の利用者が本人の注文を読めないことを次の順に確かめます。

| 手順 | 作業 | 確認すること |
| --- | --- | --- |
| 2 | [Security Profile を確認・編集・検証する](reviewing-security-profile.md) | 誰が何を閲覧できるか、テストデータと実行許可を確認したか |
| 3 | [Postman Collection を生成する](generating-tests.md) | 予定したリクエストが含まれるか |
| 4 | [Postman CLI でテストを実行する](running-tests.md) | 許可された環境で本人と別の利用者の応答を取得できたか |
| 5 | [テスト結果を確認する](interpreting-results.md) | 応答と返されたデータが認可ルールどおりか |

## 用意された例だけを試す場合

| 目的 | チュートリアル | 学べること |
| --- | --- | --- |
| 1コマンドで認可の仕組みを試す | [オフラインで6パターンを比較](getting-started.md#オフラインで6パターンを比較) | Python だけで、保護の有無による結果の違いを見る。 |
| まず動く例を試す | [はじめに：BOLA の脆弱性を検出する](getting-started.md) | 架空データを使うローカル API のテストを生成・実行する。 |

## 設定と変更のレビュー

- [Security Profile の設定](security-profile.md) — 認可ルールとテストデータを定義・確認する。
- [認可マトリクス](authorization-matrix.md) — 認可ルールの変更と検証漏れを確認する。
- [既存の Postman テストの活用](postman-reuse.md) — 対応候補を確認し、テストデータの準備時間を記録する。
- [認可の変更をレビューする](authorization-regression.md) — プルリクエストで失われる検証と未解決の課題を確認する。

## 補足情報

- [チームで変更レビューを試す](external-pilot.md) — ブラウザーでサンプルを読み、手元でレビューの負担を計測する。
- [Agent Skill の詳細](agent-skill.md) — 認識方法、対応する認可ルール、権限、手動でのドラフト作成。
- [Claude Code と Codex を比較する](manual-evaluation.md) — サンプル仕様書を使った任意の手動評価。
- [追加の認可テスト例（英語）](../../read-authorization-templates.md) — クエリの識別子を使う BOLA とテナント間の読み取り。
- [トラブルシューティング](troubleshooting.md)

## 対応範囲

[サンプルAPI](../../../examples/demo/server.py)には、認可が正しく動く状態と、意図的にBOLAを含む状態を用意しています。架空のユーザーとデータだけを使い、外部APIは呼び出しません。**本番用のAPIではありません。**

GET の生成対象は単一オブジェクトの取得（`AUTHZ-OBJ-001`、`AUTHZ-OBJ-004`、`AUTHZ-TENANT-001`）、一覧の範囲（`AUTHZ-TENANT-003`）、フィールド単位の表示制御（`AUTHZ-PROP-005`、`AUTHZ-PROP-006`）、ロール制限（`AUTHZ-FUNC-008`）の7種類です。残り48件は定義のみです。生成時に通信は行いません。[テストの実行](running-tests.md)と[実行・レポートの詳細（英語）](../../execution-reporting.md)を参照してください。

Postman CLIを使わない場合もPythonの単体テストでサンプルAPIの正常・脆弱な動作を確認できます。ただし、生成されたPostmanのJavaScriptを実行するにはPostman CLIが必要です。
