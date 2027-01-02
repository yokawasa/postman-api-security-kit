# ユーザーガイド

[ドキュメント](../README.md) · [English](../../user-guide/README.md)

認可テストの計画、Security Profile の作成と確認、Postman テストの生成、明示的にテストが許可された API での実行までを説明します。

## 1. インストール

まずは[インストールと動作環境](installation.md)を確認してください。オフラインの作業には Postman アカウントや対象 API の認証情報は不要です。

## 2. チュートリアルを選ぶ

| 目的 | チュートリアル | 学べること |
| --- | --- | --- |
| 1コマンドで認可の仕組みを試す | [オフラインで6パターンを比較](getting-started.md#オフラインで6パターンを比較) | Python だけで、保護の有無による結果の違いを見る。 |
| まず動く例を試す | [はじめに：BOLA の脆弱性を検出する](getting-started.md) | 架空データを使うローカル API のテストを生成・実行する。 |
| AI エージェントに相談する | [Claude Code・Codex を使う](using-ai-agents.md) | 1回の対話で回答、未承認の Security Profile、認可マトリクス、未確認事項を保存する。 |
| 自分の API 仕様書を使う | [自分の OpenAPI 仕様書を使う](your-openapi.md) | オフラインでテスト候補を抽出し、Profile の初期化とテスト生成の確認を行う。 |
| 注文のドラフトから実行まで進む | [注文サンプルの共通手順](your-openapi.md#order-demo) | OpenAPI または AI 経由のドラフトから2件のリクエストを生成し、ローカルで結果を確認する。 |

## 3. API テストの流れ

1. [Security Profile の設定](security-profile.md) — 認可ルールとテストデータを定義・確認する。
2. [認可マトリクス](authorization-matrix.md) — 認可ルールの変更と検証漏れを確認する。
   - [既存の Postman テストの活用](postman-reuse.md) — 対応候補を確認し、テストデータの準備時間を記録する。
   - [認可の変更をレビューする](authorization-regression.md) — プルリクエストで失われる検証と未解決の課題を確認する。
3. [テストの生成](generating-tests.md) — Postman Collection、環境ファイル、カバレッジ情報を生成する。
4. [テストの実行](running-tests.md) — 明示的な実行許可と確認済みの前提条件がある場合のみ実行する。
5. [結果の読み方](interpreting-results.md) — [レポートのサンプル](interpreting-results.md#レポートのサンプル)で未実行・成功・失敗を比較する。

## 4. 補足情報

- [チームで変更レビューを試す](external-pilot.md) — ブラウザーでサンプルを読み、手元でレビューの負担を計測する。
- [Agent Skill の詳細](agent-skill.md) — 認識方法、対応する認可ルール、権限、手動でのドラフト作成。
- [Claude Code と Codex を比較する](manual-evaluation.md) — サンプル仕様書を使った任意の手動評価。
- [追加の認可テスト例（英語）](../../read-authorization-templates.md) — クエリの識別子を使う BOLA とテナント間の読み取り。
- [トラブルシューティング](troubleshooting.md)

## 対応範囲

[サンプルAPI](../../../examples/demo/server.py)には、認可が正しく動く状態と、意図的にBOLAを含む状態を用意しています。架空のユーザーとデータだけを使い、外部APIは呼び出しません。**本番用のAPIではありません。**

GET の生成対象は単一オブジェクトの取得（`AUTHZ-OBJ-001`、`AUTHZ-OBJ-004`、`AUTHZ-TENANT-001`）、一覧の範囲（`AUTHZ-TENANT-003`）、フィールド単位の表示制御（`AUTHZ-PROP-005`、`AUTHZ-PROP-006`）、ロール制限（`AUTHZ-FUNC-008`）の7種類です。残り48件は定義のみです。生成時に通信は行いません。[テストの実行](running-tests.md)と[実行・レポートの詳細（英語）](../../execution-reporting.md)を参照してください。

Postman CLIを使わない場合もPythonの単体テストでサンプルAPIの正常・脆弱な動作を確認できます。ただし、生成されたPostmanのJavaScriptを実行するにはPostman CLIが必要です。

