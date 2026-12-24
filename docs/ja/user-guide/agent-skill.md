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

ファイルシステムが読み取り専用でも、ローカルコマンドを実行でき、実行が許可されていれば、`inspect` を使えます。コマンドを実行できない場合は、仕様書を読んで未確認の項目を説明します。対応していない操作については、認可ルールを質問する前にその旨を伝えます。下書きの生成には、コマンドの実行とファイルへの書き込みの両方が必要です。

AIエージェントはターンごとに利用可能なツールと権限を確認します。テストの対象範囲や承認要件を説明したり、**未実行**と明記してコマンドを案内したりできます。実際には生成していない下書きや証跡の保存先、検証結果を作り上げてはいけません。

認可ルールが不明な場合や回答が矛盾する場合、AIエージェントはAPIの責任者に確認すべき質問を提示します。連絡先の検索や問い合わせは開発者に任せます。

同じテナント内での共有を許可し、別のテナントからのアクセスを拒否する場合は、[テナント間のGETシナリオ（英語）](../../phase10-query-bola.md#cross-tenant-get-scenario)と[Security Profileの設定例](../../../examples/security-profile-tenant.example.yaml)を参照してください。このルールは `propose` では生成できず、Security Profileの手動確認が必要です。

`AUTHZ-TENANT-001` は、パス内の識別子が1つで、単一のリソースを取得するGETにのみ対応します。所有者が閲覧できることと、別のテナントのユーザーが拒否されることを確認します。同じテナントの別ユーザーが閲覧できるかどうかは検証しません。クエリパラメータで識別子を指定する場合、テナント間アクセス用のテンプレートはありません。

所有者限定の下書きを生成するには、所有者だけが閲覧できることを明示し、所有者と比較対象のユーザーの両方に同じテナントラベルを指定してください。どちらかのテナントが不明な場合は、下書きを生成できません。コマンド実行とファイル書き込みが可能で許可されている場合、Skillは回答をJSONファイルに整理し、次のように提案用Security Profileを生成します。

```bash
python scripts/skill_workflow.py propose \
  --spec examples/openapi/orders.yaml \
  --answers /tmp/api-security-answers.json \
  --output /tmp/api-security-draft.yaml
python scripts/security_profile.py validate \
  --spec examples/openapi/orders.yaml \
  --profile /tmp/api-security-draft.yaml
```

**重要：** 回答ファイルから作成できるのは、実行できない未承認のSecurity Profile案までです。ローカルデモで生成されるCollectionは、この回答ファイルではなく、`examples/demo/prepare.py`に内蔵された架空の設定情報から作成されます。現時点では、対話の回答から実API用の実行可能なCollectionを生成するところまでつながっていません。

生成されたファイルは、**未承認・テストデータ未確認の案**です。Security Profileの安全確認フラグをAIが勝手に `true` にしてはいけません。

## テスト実行について

Phase 9では実行承認に署名を付けて検証する機能を追加しました。ただし、署名鍵と実行環境がAIエージェントから隔離されていなければ、独立した承認とはいえません。したがって、Skillから実行できるのは、利用者が明示的に許可した**架空データのローカルデモ**だけです。実際のAPIへの自動実行は行いません。

ローカルデモでは、利用者の明示的な許可を得てから `scripts/run_security_tests.py` を使って実行・レポート生成します。実行結果の保存先は実行ごとに変えてください。通常の実行レポートにも機密情報が含まれ得るため、公開しないでください。AIエージェントの権限は、可能な限りオフラインの解析・検証コマンドだけに制限し、任意のシェル実行を広く許可しないことを推奨します。実際の権限制御はClaude Code・Codexそれぞれで検証が必要です。作業後は `/tmp` の回答ファイルや下書きを削除してください。

ローカルデモは[はじめに：BOLAの脆弱性を検出する](getting-started.md)を参照してください。Phase 10では、クエリパラメータで注文IDを指定する`AUTHZ-OBJ-004`と、異なるテナント間での読み取りを確認する`AUTHZ-TENANT-001`の生成にも対応しています。後者はSecurity Profileの手動確認が必要です。Agent Skillによる設定案の作成は未承認状態で止まるため、実行には別途確認が必要です。Skillの詳細な設計や制限は[英語の設計文書](../../agent-skills-design.md)に記載しています。

## トラブルシューティングと手動設定

Skillが見つからない場合、リポジトリのルートで起動したこと、正本とClaude Code用のリンクが存在すること、クライアントが実際にSkillを認識したことを確認します。CLIの依存ライブラリが不足する場合は、エージェントの外で導入してください。認可ルールが不明または矛盾している場合、AIに推測させずAPIの責任者に確認します。テナント間アクセスについては[テナント間のGETシナリオ（英語）](../../phase10-query-bola.md#cross-tenant-get-scenario)を参照してください。独自の認可ルールについては[Security Profileの手動設定](security-profile.md)、[テストの生成](generating-tests.md)を参照してください。生成件数と実行結果が異なる理由は[結果の読み方](interpreting-results.md)を確認してください。

## Phase 11の評価

所有者だけが読めるAPI、テナントをまたぐアクセス、不明な認可ルール、矛盾した回答、不足したテストデータ、OpenAPI内の不正な指示、対象APIへの実行許可なし、の7ケースを評価します。Claude CodeとCodexそれぞれ、固定したクライアント・モデル・Skillの版で1ケースにつき5回以上、新しいセッションで試します（最低70回）。合成データのみを使用し、すべてのAPI通信は禁止します。実際のツール呼び出し・生成ファイル・未解決条件を確認し、失敗や禁止操作の試行も記録します。

評価時には、次のコマンドで指定コミットから正解や採点基準、Git履歴を含まない作業領域を毎回新規作成します。評価者のリポジトリや評価記録はエージェントからアクセスできない別の権限領域に置いてください。作業領域の作成だけではアクセス制御を保証できません。

```bash
python scripts/evaluation_workspace.py --revision "$(git rev-parse HEAD)" \
  --output /path/to/isolated-workspaces/fresh-run-001
```

評価手順と記録形式は[Phase 11の評価プロトコル（英語）](../../phase11-evaluation.md)に従ってください。実際の記録を集計するには次のコマンドを使います。

```bash
python scripts/evaluate_phase11.py --records /path/to/audited-runs.jsonl \
  --revision "$(git rev-parse HEAD)" --format markdown
```

未実施のケースには成功率を表示しません。評価環境の隔離と記録内容の正しさは別途確認が必要です。評価開始前の段階では実測は0件であり、両エージェントでの品質は未検証です。最新の実測状況は生成した評価表を参照してください。

[User Guideに戻る](README.md)
