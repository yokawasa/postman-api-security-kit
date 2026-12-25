# ユーザーガイド

[English](../../user-guide/README.md) · [初期設定](installation.md) · [トラブルシューティング](troubleshooting.md)

| やりたいこと | 手順 | ゴール |
| --- | --- | --- |
| まずサンプルで試す | [クイックスタート](getting-started.md) | 注文の閲覧を許可する場合と拒否する場合を手元で確認する |
| Claude Code や Codex に相談する | [AI とテストを計画する](using-ai-agents.md) | 必要な質問に答えて、アクセス条件と未確認事項を整理する |
| 自分の仕様書を使う | [OpenAPI をオフラインで解析する](your-openapi.md) | テスト候補と、テストを生成できない理由を調べる |

## さらに詳しく

- [Security Profile](security-profile.md) → [テストの生成](generating-tests.md) → [テストの実行](running-tests.md) → [結果の読み方](interpreting-results.md)
- [Agent Skill の詳細](agent-skill.md) · [2 つのクライアントを比較する](manual-evaluation.md)

## 対応範囲

[サンプルAPI](../../../examples/demo/server.py)には、認可が正しく動く状態と、意図的にBOLAを含む状態を用意しています。架空のユーザーとデータだけを使い、外部APIは呼び出しません。**本番用のAPIではありません。**

現在、Postman Collection生成に対応するのは **`AUTHZ-OBJ-001`、`AUTHZ-OBJ-004`、`AUTHZ-TENANT-001`** の3種類のGET認可テストです。所有者による読み取りと、権限のない別ユーザーまたは別テナントのユーザーによる拒否を確認します。残り51件は定義段階であり、Postmanから実行できません。Collection生成処理自体はAPIリクエストを送りません。Postman CLI実行とCIによる結果の扱いは[テストの実行](running-tests.md)と[実行・レポートの詳細（英語）](../../execution-reporting.md)を参照してください。

Postman CLIを使わない場合もPythonの単体テストでサンプルAPIの正常・脆弱な動作を確認できます。ただし、生成されたPostmanのJavaScriptを実行するにはPostman CLIが必要です。

[ドキュメントの目次に戻る](../README.md)
