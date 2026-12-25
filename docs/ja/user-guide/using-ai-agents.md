# Claude Code・Codex と対話して認可テストを計画する

[ユーザーガイド](README.md) · [English](../../user-guide/using-ai-agents.md)

付属の注文 API を例に、誰が注文を閲覧できるべきかを整理します。会話だけで終えても、アクセス条件と未確認事項を記した Security Profile の下書きまで作っても構いません。Postman は不要です。

## 1. プロジェクト内でセッションを開始する

[初期設定](installation.md)を済ませ、使いたいクライアントにログインします。リポジトリ直下で次を実行してください。Codex の場合は `claude` を `codex` に置き換えます。

```bash
source .venv/bin/activate
claude
```

Skill はリポジトリに同梱されています。Codex は[正本](../../../.agents/skills/api-security-testing/SKILL.md)を、Claude Code は同じディレクトリへのリンク `.claude/skills/api-security-testing` を使います。Skill 一覧か操作履歴で `api-security-testing` を確認します。見つからない場合は[配置先の説明](agent-skill.md)を確認し、リポジトリ直下から起動し直します。

最初はクライアント側で Skill の利用とサンプルの読み取りだけを許可します。会話の内容はモデル提供元に送られます。秘密情報、顧客データ、非公開の仕様書は会話に含めないでください。

## 2. 一つの操作について質問する

以下は会話例です。まず最初の依頼だけを送り、質問を待ちます。

**あなた**

> api-security-testing Skill を使って examples/openapi/orders.yaml を読み、注文を1件取得するときの認可テストを計画してください。不明な閲覧条件は質問してください。ファイル変更、コマンド実行、API 通信は禁止です。

**エージェントの回答例**

> GET /orders/{orderId} が該当します。同じテナントの別ユーザーも閲覧できますか？ 両者のロールと、閲覧を拒否するときの応答コードを教えてください。

**あなた**（このサンプル専用の架空のルール）

> 閲覧できるのは所有者だけです。両者のロールは user、テナントは tenant_a です。別ユーザーには 403 または 404 を返します。テストデータは未確認で、実行許可もありません。

要約に拒否コードが両方とも残り、未確認事項が明示されているかを確認します。読み取り専用ならここで終了です。実行できなかった確認項目が説明されているかも見てください。

| 実際の回答 | 次の行動 |
| --- | --- |
| 分からない | API 担当者への確認事項を一つ作ってもらい、ルールは未確定にします。 |
| テナント内の共有を許可する | 所有者限定の下書きは作らず、[テナント間の設定例](../../../examples/security-profile-tenant.example.yaml)を手動で確認します。 |
| 所有者しか閲覧できない | 手元での下書き作成が許可されている場合は、次の手順をサンプルで試せます。 |

## 3. 必要なら下書きを保存する

別のターミナルでリポジトリ直下に移動し、`source .venv/bin/activate` を実行します。次のコマンドで自分専用の作業場所を作り、このターミナルを開いたままにします。

```bash
work=$(mktemp -d)
echo "$work"
```

次の依頼文の `<folder>` を表示されたパスに置き換えます。必要なローカルコマンドと、そのフォルダへの書き込みだけを許可します。クライアントから利用できない場合は制限を維持し、[手動で下書きを作る手順](agent-skill.md#対応するテスト候補をオフラインで解析する)を使ってください。

> 先ほどのサンプルに限り、手元で inspect を実行し、回答を <folder>/answers.json に保存してください。<folder>/draft.yaml を提案用に作成し、検証とステータス確認まで行ってください。実際に行った操作を示してください。承認設定の変更、HTTP 通信、Postman 実行は禁止です。

下書きができたら、先ほどの別ターミナルで自分でも確認します。

```bash
spec=examples/openapi/orders.yaml
python scripts/security_profile.py validate --spec "$spec" --profile "$work/draft.yaml"
python scripts/profile_review.py status --spec "$spec" --profile "$work/draft.yaml"
```

この例では `"valid": true`、件数は `ready: 0`、`blocked: 1` が想定どおりです。形式が正しくても内容が誤っている場合があるため、YAML のロール、テナント、拒否コードも照合します。テストデータと実行許可は未確認のままにします。

[ローカルデモ](getting-started.md)は独自の固定データを使い、この下書きは読み込みません。非公開の仕様書には[オフラインの手順](your-openapi.md)を使います。クライアントを比較するときは[手動評価シート](manual-evaluation.md)を利用してください。
