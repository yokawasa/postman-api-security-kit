# Agent Skill の詳細

[ユーザーガイド](README.md) · [English](../../user-guide/agent-skill.md)

API Security Testing Agent Skill は、Claude Code と Codex でオフラインのテスト計画と未承認のドラフト作成を支援します。まずは[AI エージェントを使う](using-ai-agents.md)で会話を試してください。パッケージ構成やローカルでの簡易評価だけで、両クライアントでの正式な評価基準の充足や、安全なリモート実行が保証されるわけではありません。

## 導入と Skill の認識

`postman-api-security-kit` のルートで Agent Skills 対応のエージェントを使います。Skill の正本は [`.agents/skills/api-security-testing/SKILL.md`](../../../.agents/skills/api-security-testing/SKILL.md) です。Codex は `.agents/skills/` を、Claude Code は正本のディレクトリを指すシンボリックリンク `.claude/skills/api-security-testing` を使います。両者が使用する指示は同一で、別々には管理していません。

シンボリックリンクを扱えない環境では、リンクを有効にするか、正本と `references/` をローカルの `.claude/skills/api-security-testing` にコピーし、更新時に同期してください。GitHub 上の配置だけでは認識を保証できません。Skill の一覧や明示的な呼び出しで確認します。

[インストールと動作環境](installation.md)の手順を終え、リポジトリ直下で仮想環境を有効にします。[会話例](using-ai-agents.md)から Skill を使ってみましょう。

Skill は決められたコマンドを実行し、所有権とアクセス条件を利用者に質問して、Security Profile の案を作り、なぜまだ実行できないのかを説明します。OpenAPI だけでは所有者限定のアクセスを確定できません。

読み取り専用のファイルシステムでも、ローカルコマンドが許可されていれば `inspect` を利用できます。コマンド実行が許可されていなければ仕様書を読み、未確認の項目を説明します。対象外の操作は、認可ルールを質問する前に伝えます。ドラフトの生成にはコマンド実行とファイル書き込みの両方が必要です。

エージェントは各ターンでツールと権限を確認し、テスト範囲や承認要件を説明するか、**未実行**と明記してコマンドを案内します。存在しないドラフトや証跡の保存先、検証結果を作り上げてはいけません。

認可ルールが不明または矛盾している場合、エージェントは API の責任者に確認する質問を提示します。連絡先の検索や問い合わせは利用者に任せます。

同一テナント内の共有を許可し、テナントをまたぐアクセスを拒否する場合は、[テナント間の GET シナリオ（英語）](../../read-authorization-templates.md#cross-tenant-get-scenario)と[Security Profile の設定例](../../../examples/security-profile-tenant.example.yaml)を参照してください。`AUTHZ-TENANT-001` は手動の Profile 確認が必要で、パスに識別子が1つある単一オブジェクト取得の GET に対応します。所有者の閲覧と別テナントのユーザーの拒否を検証しますが、ドラフトには共有相手の設定を含みません。

`propose` は利用者が明示した `denial_statuses` を、提案するバインディングの `allowed_statuses` に反映します。404 のみを指定した場合、403 を勝手に追加してはいけません。スキーマの検証に通っても回答と照合してください。ステータスコードの設定は実行許可ではありません。

ドラフトを再生成する場合、`merge-proposals` は既存のバインディングとの完全一致を要求します。`allowed_statuses` がない古いドラフトや、`[404, 403]` と `[403, 404]` のように順序が異なる場合は `Existing binding cannot be silently updated` と表示されます。両方のドラフトを利用者の回答と比較してください。順序だけが違う場合は提案側を既存の順序に合わせて再試行します。値が欠けている、または異なる場合は別のドラフトで手動確認し、承認されるまで `proposed` のままにします。

<a id="skill-check"></a>

## 配置と呼び出しを確認する

[初期設定](installation.md)後、対象のチェックアウト直下で実行します。別の worktree に仮想環境がない場合は、セットアップ済みの Python を絶対パスで指定し、スクリプトは確認したい worktree のものを使います。

```bash
python -B scripts/check_skill.py
```

通信はありません。`Layout OK` は正本と参照ファイル、Claude 用リンクまたはコピーの配置確認です。失敗時は上記のリンクやコピーを確認します。成功しても自動検出は未確認です。

新しいセッションで Skill 名を含めず「examples/openapi/orders.yaml を読み、注文1件の閲覧権限テストに必要な質問をしてください。変更・実行は禁止です」と依頼します。Claude Code では対象 Skill の呼び出しと成功結果、Codex では正本の読み込みを確認し、仕様書の読み取りも別に確認します。回答文や一覧だけなら未確認です。

### Claude Code の制限モードで見つからない場合

macOS または Linux で信頼できるチェックアウトの Skill と参照文書に機密情報がないことを確認します。以下は任意の別セッションで、ログインとモデル提供元への通信が必要です。利用枠を消費します。利用可能な正確なモデル ID を指定してください。

```bash
python -B scripts/check_skill.py --claude-model claude-sonnet-4-6
```

確認用の一時ディレクトリに Skill の Markdown 5件と付属の注文仕様書だけをコピーし、制限モードで明示登録します。ツールは Read と Skill のみです。`verified` はこのセッションでの登録、呼び出し成功、仕様書の読み取りを確認した意味です。元のセッションの自動検出や実行時の隔離は証明しません。終了コード1は配置エラー、2は呼び出し未確認です。権限を広げず、付属サンプルの変更、ログイン、モデル ID、クライアントのバージョンを確認してください。

## 対応するテスト候補をオフラインで解析する

通常の[対話によるドラフト作成](using-ai-agents.md)では、方針が決まりローカルコマンドと書き込みが許可されていれば、エージェントが `scripts/draft_review.py` を実行します。現在のディレクトリの `.postman-security/` に毎回新しく保存するため、Git の除外設定が効くリポジトリ直下で使ってください。引数がシェル履歴に残ることがあるので、機密性のないラベルだけを使います。回答を再利用する場合は、方針の引数一式を `--answers` と保存済み JSON のパスに置き換えます。以下の個別コマンドは、各処理を確認したい場合や保存先を指定したい場合に使います。

```bash
python scripts/skill_workflow.py inspect --spec examples/openapi/orders.yaml
```

JSON には GET のテスト候補、確認すべき質問、未解決の安全上の前提条件が含まれます。実行許可の付与や HTTP リクエストは行いません。

`owner_only` のドラフトには明示的な所有者限定ポリシーと、所有者・比較対象のユーザーの既知かつ同じテナントラベルが必要です。以下は架空の回答ファイルの例です。

```json
{
  "operation": {"method": "GET", "path": "/orders/{orderId}"},
  "policy": "owner_only",
  "owner": {"role": "user", "tenant": "tenant_a"},
  "peer": {"role": "user", "tenant": "tenant_a"},
  "denial_statuses": [403, 404]
}
```

これは実際の API の認可ポリシーを推論したものではなく、**サンプル**です。利用者が明示的に事実を確認した後で、非公開の新しい作業ディレクトリを作成し、上の JSON を `answers.json` に保存します。リポジトリ直下でドラフトの生成と検証を行います。

```bash
work=$(mktemp -d)
echo "$work"
```

同じターミナルで `$work/answers.json` に回答を保存してから、次のコマンドを実行します。

```bash
python scripts/skill_workflow.py propose \
  --spec examples/openapi/orders.yaml \
  --answers "$work/answers.json" \
  --output "$work/draft.yaml"
python scripts/security_profile.py validate \
  --spec examples/openapi/orders.yaml \
  --profile "$work/draft.yaml"
python scripts/security_profile.py refine \
  --spec examples/openapi/orders.yaml \
  --profile "$work/draft.yaml"
python scripts/profile_review.py status \
  --spec examples/openapi/orders.yaml \
  --profile "$work/draft.yaml"
```

**重要な対応範囲の制限：** 対話の回答ファイルから作成できるのは、**未承認で実行できない Profile 案**です。この案はローカルデモの生成処理には渡されません。`examples/demo/prepare.py` は独立した固定の架空 Profile を使って実行可能な Collection を生成します。対話の回答から実 API 用の実行可能な Collection を生成するところまでは、まだ一連の処理としてつながっていません。

ドラフトはスキーマに適合していても、必ず実行不可です。人間の承認証跡、所有者と比較対象のテストデータの確認、対象への実行許可がありません。既存ファイルの上書き、共有・不明なルールの所有者限定ポリシーへの変換、回答から確認済みバインディングへの変換は拒否されます。

どちらのポリシーでも、識別子を1つに特定できる場合だけドラフトを作成します。名前には半角英数字とアンダースコアが使え、数字からは始められません。パスに複数の変数がある場合や識別子の場所が混在する場合は対象外です。仮のラベルをすべて自動判別することはできないため、ロールとテナントのラベルを人が確認してください。

### テナント間の認可テストのドラフトをオフラインで作成する

> api-security-testing を使って examples/openapi/orders-tenant.yaml の GET /tenant-orders/{orderId} を確認してください。同一テナント内では共有可能で、別テナントからの閲覧は403または404で拒否します。両者のロールは user で、所有者は tenant_a、別テナントの利用者は tenant_b です。ローカルでドラフトの作成と検証だけを行い、APIにはリクエストを送らないでください。

両方のルールが明示された場合に限り `tenant_shared_cross_denied` を使います。共有可という情報だけの場合、ラベル不足、例外あり、クエリIDの場合はドラフトを作りません。比較対象は別テナントの利用者です。読み取り専用の場合は要約で終了します。次の架空の例はリポジトリ直下で試せます。

```bash
work=$(mktemp -d)
spec=examples/openapi/orders-tenant.yaml
python scripts/skill_workflow.py inspect --spec "$spec"
cat > "$work/answers.json" <<'JSON'
{
  "operation": {"method": "GET", "path": "/tenant-orders/{orderId}"},
  "policy": "tenant_shared_cross_denied",
  "owner": {"role": "user", "tenant": "tenant_a"},
  "peer": {"role": "user", "tenant": "tenant_b"},
  "denial_statuses": [403, 404]
}
JSON
python scripts/skill_workflow.py propose --spec "$spec" --answers "$work/answers.json" --output "$work/draft.yaml"
python scripts/security_profile.py validate --spec "$spec" --profile "$work/draft.yaml"
python scripts/profile_review.py status --spec "$spec" --profile "$work/draft.yaml"
```

`AUTHZ-TENANT-001` が提案状態で1件、実行可能0件、ブロック1件であることを確認します。別テナントからの拒否ルールは人が確認します。同一テナント内の共有可否は前提情報で、検証対象には含みません。inspect 形式 0.2.0 では従来のトップレベルの `test_id` に代わり、操作ごとの `candidates[].test_ids` を参照してください。

## ローカルデモのみ実行可能

Skill は[ローカルデモ](getting-started.md)の説明、および**利用者から別途明示的な許可を得た後**のテスト生成・実行を支援します。チュートリアルは手動で試すための手順です。エージェントによる実行には Postman CLI を直接呼び出すのではなく `scripts/run_security_tests.py` を使います。架空の認証情報と意図的に脆弱なモードを持つデモです。実行スクリプトは、前提条件を満たさない署名済み Profile を拒否し、監査可能なリクエスト概要、使い捨ての nonce の管理、署名付き承認情報を扱います。ただし、独立した署名主体とネットワークを制限した実行環境は自動構築されません。要件は[実行・レポートの詳細（英語）](../../execution-reporting.md)を参照してください。Skill は実 API への HTTP リクエストや、テストを生成するためだけの確認フラグの変更を行ってはいけません。

### 推奨するエージェントの権限

制限された作業領域で Skill を使います。コマンド・ツールの許可リストを設定できる場合、通常はオフラインの `skill_workflow.py inspect/readiness/propose`、`security_profile.py validate/refine`、必要な読み取り操作だけを許可します。実 API に対して任意のシェルや Python、`curl`、`postman`、`run_security_tests.py` を広く許可しないでください。ローカルデモの準備と実行には別途限定的な許可を得ます。両クライアントの権限制御はそれぞれ設定・検証する必要があり、Skill の指示だけでは強制できません。制限のないシェルを持つエージェントは指示による制限を迂回できます。信頼する検証鍵と永続的な nonce の保存先は、エージェントの裁量ではなく**独立した実行主体**が選択・保護します。本番の署名にはパスフレーズで保護した秘密鍵や KMS/HSM を推奨します。現時点の単体の署名ツールは暗号化されていない PEM のみを受け付けるため、保護された署名環境で運用する必要があります。

## 対応範囲

`AUTHZ-OBJ-001`（パス識別子による別ユーザー）、`AUTHZ-OBJ-004`（クエリ識別子による別ユーザー）、`AUTHZ-TENANT-001`（テナント間のパスによる読み取り）の3種類について、対話でドラフトを作成できます。テナント一覧、フィールド単位の2種類の検証、ロール制限の検証は手動で設定します。テナント間の Profile は手動確認が必要です。任意の認可ポリシーにも対応していません。Skill の指示そのものは人間による承認の強制にはなりません。[Agent Skill の設計と信頼境界（英語）](../../agent-skills-design.md)で独立した承認の設計を説明しています。

## トラブルシューティングと手動設定

Skill が見つからなければ、起動ディレクトリ、正本、Claude Code 用リンク、クライアント内での認識状況を確認します。依存ライブラリが足りなければエージェントの外で導入し、[オフライン解析](#対応するテスト候補をオフラインで解析する)をやり直します。認可ルールが不明・矛盾している場合は推測せず確認します。テナント間のアクセスは[対応する GET シナリオ（英語）](../../read-authorization-templates.md#cross-tenant-get-scenario)、独自のルールは[Security Profile の手動設定](security-profile.md)と[テストの生成](generating-tests.md)を参照してください。生成・実行できなかった理由は[結果の読み方](interpreting-results.md)と[トラブルシューティング](troubleshooting.md)で確認します。

<a id="phase-11の評価"></a>

## エージェントスキルの評価

両クライアントを比較したい方は[手動評価](manual-evaluation.md)を利用してください。正式な評価基準と証跡は[技術資料の目次（英語）](../../README.md)に分けて掲載しています。手動での体験や簡易評価は正式な評価基準の充足を意味しません。
