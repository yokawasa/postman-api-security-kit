# User Guide

[Claude Code と Codex で Agent Skill を試す](manual-evaluation.md) — 3 つの会話例と結果の記録表があります。

Agent Skillsの利用方法は[Agent SkillによるAPIセキュリティテスト](agent-skill.md)を参照してください。Claude Code・Codexでの実地評価は未完了です。[Phase 11の評価手順](agent-skill.md#phase-11の評価)を参照してください。

このガイドは、API開発者がローカルのBOLA（オブジェクト単位の認可不備）検証を体験し、許可された自分のAPIに対してセキュリティテストを準備するためのものです。

まずは[はじめに：BOLAの脆弱性を検出する](getting-started.md)を読み、その後、[Security Profileの設定](security-profile.md)、[テストの生成](generating-tests.md)、[テストの実行](running-tests.md)、[結果の読み方](interpreting-results.md)へ進んでください。初期設定は[インストール](installation.md)、問題が発生した場合は[トラブルシューティング](troubleshooting.md)を参照します。

[サンプルAPI](../../../examples/demo/server.py)には、認可が正しく動く状態と、意図的にBOLAを含む状態を用意しています。架空のユーザーとデータだけを使い、外部APIは呼び出しません。**本番用のAPIではありません。**

現在、Postman Collection生成に対応するのは **`AUTHZ-OBJ-001`、`AUTHZ-OBJ-004`、`AUTHZ-TENANT-001`** の3種類のGET認可テストです。所有者による読み取りと、権限のない別ユーザーまたは別テナントのユーザーによる拒否を確認します。残り51件は定義段階であり、Postmanから実行できません。Collection生成処理自体はAPIリクエストを送りません。Postman CLI実行とCIによる結果の扱いは[テストの実行](running-tests.md)と[実行・レポートの詳細（英語）](../../execution-reporting.md)を参照してください。

Postman CLIを使わない場合もPythonの単体テストでサンプルAPIの正常・脆弱な動作を確認できます。ただし、生成されたPostmanのJavaScriptを実行するにはPostman CLIが必要です。

[ドキュメントの目次に戻る](../README.md)
