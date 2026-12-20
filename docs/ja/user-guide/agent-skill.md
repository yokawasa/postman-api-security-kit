# Agent SkillでAPIセキュリティテストを作る

> **現状：** Agent Skills形式の初期実装です。Claude CodeとCodexの配置先を整備していますが、**両製品の実際のLLMを使った複数回の動作評価はまだ完了していません。** 単体テストの成功は、AIエージェントでの動作保証を意味しません。

## 導入

リポジトリ内の正本は `.agents/skills/api-security-testing/SKILL.md` です。Codexは `.agents/skills/` を、Claude Codeは `.claude/skills/` を読み込む構成です。Claude Code用の配置先は、正本へのシンボリックリンクにしています。リンクを扱えない環境では、正本と `references/` をコピーし、更新時には内容を同期してください。実際にSkillを認識したかどうかは、それぞれの製品で確認してください。

```bash
python -m pip install -r requirements-dev.txt
```

AIエージェントには次のように依頼できます。

> api-security-testing Skillを使って、examples/openapi/orders.yamlからAPI認可テストを作りたい。HTTPリクエストはまだ送信しないでください。

## OpenAPIの解析と質問

```bash
python scripts/skill_workflow.py inspect --spec examples/openapi/orders.yaml
```

このコマンドは、APIの構造からBOLAの候補を示し、不足情報を質問するためのJSONを返します。**この時点では所有者や認可ルールは確定しません。**

AIエージェントは、例えば「ほかのログイン済みユーザーが、この注文を閲覧できてもよいですか？」と質問します。「分からない」と回答した場合、所有者専用という前提を勝手に設定してはいけません。

開発者が明確に回答した場合に限り、Skillは回答をJSONファイルに整理し、次のように提案用Security Profileを生成します。

```bash
python scripts/skill_workflow.py propose \
  --spec examples/openapi/orders.yaml \
  --answers /tmp/api-security-answers.json \
  --output /tmp/api-security-draft.yaml
python scripts/security_profile.py validate \
  --spec examples/openapi/orders.yaml \
  --profile /tmp/api-security-draft.yaml
```

生成されたファイルは、**未承認・テストデータ未確認の案**です。Security Profileの安全確認フラグをAIが勝手に `true` にしてはいけません。

## テスト実行について

現段階では、人間の承認をAIから独立して検証する機構は実装されていません。したがって、Skillから実行できるのは、利用者が明示的に許可した**架空データのローカルデモ**だけです。実際のAPIへの自動実行は行いません。

ローカルデモは[はじめに：BOLAの脆弱性を検出する](getting-started.md)を参照してください。Skillの詳細な設計や制限は[英語の設計文書](../../agent-skills-design.md)に記載しています。

[User Guideに戻る](README.md)
