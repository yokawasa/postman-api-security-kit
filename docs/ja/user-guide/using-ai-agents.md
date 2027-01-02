# Claude Code・Codex と注文の閲覧ルールをテスト設定にまとめる

[ユーザーガイド](README.md) · [English](../../user-guide/using-ai-agents.md)

たとえば、ある人が注文番号を入力したとき、自分の注文なら内容が表示され、他の人の注文なら「見つかりません」と表示されるべきでしょうか。付属の注文 API を使って、**誰がどの注文を見ようとしたら、どんな結果を返すべきか**を決めます。

ここで作るのは、そのルールを記したテスト用の設定ファイル（Security Profile）のドラフトと、回答や確認結果をまとめた資料です。手順3まではターミナル1つで進められ、API への接続も Postman も不要です。

## 1. セッションを開始する

[初期設定](installation.md)後、リポジトリ直下で起動します。Codex の場合は `claude` を `codex` に置き換えます。

```bash
source .venv/bin/activate
claude
```

この例では、プロジェクトに付属する手順書（Skill）をエージェントに使ってもらいます。会話やツールの出力はモデル提供元に送られることがあります。秘密情報、顧客データ、非公開の仕様は入力しません。

## 2. 注文の閲覧ルールを決める

まず、次の依頼をそのまま送ります。

> api-security-testing Skill を使って、examples/openapi/orders.yaml を読んでください。注文番号で検索したとき、誰に注文内容を見せてよいか私に聞いてください。回答をもとにテスト用の設定ファイルと一覧表を作って保存してください。実行前に Skill 付属の手順書（references/profile-review.md）でコマンドの書き方を確認してください。手元の PC で実行してよいのは、仕様書の確認（skill_workflow.py inspect）と設定の作成・検証（draft_review.py）だけです。保存先は .postman-security/ 内の新しいフォルダに限ります。保存先と確認結果も教えてください。既存ファイルや承認設定は変更せず、API への接続や Postman の実行はしないでください。

「誰が閲覧できますか？」と聞かれたら、次の架空の例で答えます。登場するのは、注文した本人と、同じ会社の別の利用者です。

> 注文した本人だけが閲覧できます。別の利用者が同じ注文を見ようとしたら、必ず 404（見つかりません）を返してください。2人とも一般利用者（ロールは user）で、同じ会社（テナントは tenant_a）に所属します。テスト用のデータは未確認で、API のテスト実行は許可していません。

**途中で実行許可を求められたら**、コマンドと保存先が次の内容と一致するか確認してください。コマンドはエージェントが実行するので、自分で入力する必要はありません。

- `skill_workflow.py inspect` は仕様書を読み、テストの対象にできる操作を探します。`GET /orders/{orderId}` は「注文番号を指定して、その注文を1件取得する」という意味です。
- `draft_review.py` は回答から設定を作り、形式や仕様書との整合性を確認して、`.postman-security/` の下に4ファイルを新規保存します。

## 3. 作成されたテスト設定を確認する

エージェントが伝えた `.postman-security/draft-…/` を開き、次の4ファイルがあることを確認してください。

```text
.postman-security/draft-xxxxxxxx/
├── answers.json
├── security-profile.yaml
├── authorization-matrix.md
└── readiness-report.md
```

以前のドラフトは残ります。保存先は Git の追跡対象外ですが、機密情報は保存しないでください。

**開くのは最後の2ファイルだけです。** 一覧表で回答が正しく反映されたか、レポートで設定の検証に成功したかを確認します。ファイルの編集は不要です。

### 3-1. 注文の閲覧ルールが回答どおりか確認する

**`authorization-matrix.md`** を開き、表の次の項目を確認してください。

- [ ] 表のデータは2行だけで、どちらも `Operation` 列が `GET /orders/{orderId}` になっている。
- [ ] `Actor (role, tenant)` 列に本人の `owner (user, tenant_a)` と別の利用者の `non_owner (user, tenant_a)` が1行ずつある。
- [ ] 本人の行の `Current decision and checks` 列に `allow` と `owner baseline 2xx` がある。本人は注文を取得できる想定です。
- [ ] 別の利用者の同じ列に `deny` と `denial 404` があり、拒否コードは 404 だけになっている。別の利用者には「見つかりません」と返す想定です。

表の下の `Operations without rules` は、ルールを設定していない操作の一覧です。今回は注文1件の取得だけが対象なので、注文一覧の取得（`GET /orders`）などが残っていても問題ありません。

### 3-2. 設定の検証結果を確認する

**`readiness-report.md`** を開き、冒頭と `Binding status` 欄を確認してください。

- [ ] 冒頭に `Valid proposal` とある。ドラフトが設定の検証に合格しています。
- [ ] `ready = 0`。実行の準備が整った設定はありません。
- [ ] `blocked = 1`。実行前に確認が必要な設定が1件あります。
- [ ] `not_applicable = 0`。対象外と判定された設定はありません。

**この例では `blocked = 1` が正常です。** 本人と別の利用者の2行は、1件のテスト設定に対応しています。ルールのレビュー、テスト用の利用者と注文データ、隔離された環境、実行許可の確認が残っているため、まだ実行できません。

### 3-3. 結果を判断する

**4ファイルがそろい、3-1 と 3-2 の全項目が一致すれば、このチュートリアルは完了です。** 閲覧ルールをテスト設定として保存できました。Postman のテスト一式（Collection）はまだ作成しておらず、実際の API の動作も未確認です。

ファイルが足りない場合や結果が違う場合は、同じ会話で、足りないファイル名や期待と違う点を伝えてください。例えば、拒否コードに 403 も含まれていたら、次のように依頼します。

> 一覧表に拒否コード 403 も含まれています。別の利用者には 404 のみを返すのが正しいルールです。先ほどと同じ許可範囲で回答を修正し、設定を作り直して検証してください。結果は .postman-security/ 内の新しいフォルダに保存し、保存先と結果を教えてください。既存ファイルや承認設定は変更せず、API への接続や Postman の実行はしないでください。

新しいフォルダで手順3を繰り返します。

### 参考：残りの2ファイルの用途

| ファイル | 用途 |
| --- | --- |
| `answers.json` | 回答の記録。次回、同じ仕様書とこのファイルのパスを指定すると、同じ回答から設定を再作成できます。設定に直接加えた編集は復元できません。 |
| `security-profile.yaml` | テスト生成に使う設定ファイル（Security Profile）。`proposed` は人による確認待ちを示します。 |

## 4. 次のステップを選ぶ

**A〜C は選択肢です。順番に進める必要はありません。** 手順3で確認した注文のルールを試すなら、B に進んでください。

### A. 用意された例でテストを体験する

[ローカルデモ](getting-started.md)では、アクセス制御が正しい場合と不備がある場合の違いを比較できます。専用の設定を使うので、今回のドラフトは不要です。Postman CLI がない場合も、Python だけで試せる例があります。

### B. 今回のドラフトで注文の閲覧をテストする（推奨）

手順3で確認したドラフトを使い、本人と別の利用者が同じ注文を閲覧できるか確認します。選択肢 A は省略できます。[Postman CLI の準備](installation.md)を済ませ、手元のサンプル API への通信と Postman CLI の実行が許可されている場合だけ進めてください。

AI とのセッションを終了します。ここからは自分でコマンドを実行します。ターミナルを2つ用意し、どちらもリポジトリ直下で操作してください。

#### B-1. ターミナル A でサンプル API を起動する

```bash
source .venv/bin/activate
python examples/demo/server.py --mode secure-404 --port 8765
```

`Local demo: http://127.0.0.1:8765 (mode=secure-404)` と表示されたら、起動したままにします。`secure-404` は別の利用者に 404 を返すモードです。起動できなかった場合は先に進まず、ポート 8765 が空いているか確認してください。

#### B-2. ターミナル B でドラフトをコピーする

`draft-xxxxxxxx` を手順3で開いたフォルダ名に置き換えます。これ以降、サーバーを停止するまでは同じターミナル B を使います。

```bash
source .venv/bin/activate
draft=".postman-security/draft-xxxxxxxx"
work=$(mktemp -d)
cp "$draft/security-profile.yaml" "$work/profile.yaml"
echo "$work/profile.yaml"
```

#### B-3. コピーをデモ用に編集する

最後に表示された `profile.yaml` をエディタで開きます。**編集するのはコピーだけです。** 元のドラフトと手順3のレポートは変わりません。

[サンプル API の定義](../../../examples/demo/server.py)で、注文 `order-1001` の所有者が `owner` で、`demo-owner-token` と `demo-peer-token` が別の利用者を表すことを確認します。自分で起動した隔離されたデモに限り、実行許可とデータを確認できた場合だけ次の変更を行います。実 API にこれらの値を流用しないでください。

1. 接続先を指定します。`target` 全体を次の内容に置き換えます。

```yaml
target:
  base_url: http://127.0.0.1:8765
  authorization_confirmed: true
  isolated_environment: true
  notes: Local demo only.
```

2. `actors` の `owner` と `non_owner`、`resources` の `owner_resource` の計3か所で、`fixture_status: missing` を `fixture_status: verified` に変更します。
3. 手順3で確認した閲覧ルールと、テストの合格条件（`oracle`）を設定します。`bindings` の `review_state: proposed` から `reason` までを次の内容に置き換えます。各項目の先頭は半角スペース2つです。拒否コードは 404 のままです。

```yaml
  review_state: confirmed
  oracle: Only the owner can read the order.
  isolation_verified: true
  allowed_statuses:
  - 404
  reason: Reviewed for this local demo only.
```

保存したら、変更が上記の範囲だけか確認します。`diff` は差分があると終了コード 1 を返します。

```bash
diff -u "$draft/security-profile.yaml" "$work/profile.yaml"
```

#### B-4. Postman Collection を生成する

API の仕様書と編集した設定からテストを作ります。この時点ではリクエストを送りません。

```bash
python scripts/generate_postman.py --spec examples/openapi/orders.yaml \
  --profile "$work/profile.yaml" --output "$work/package"
```

`Generated scenarios: 1 (2 requests)` を確認します。0件なら実行に進まず、`$work/package/coverage-manifest.json` で理由を確認してください。修正後は B-2 からやり直し、新しい出力先を使います。

#### B-5. Postman CLI で実行する

ターミナル A で起動したサーバーが動いていることを確認します。

```bash
curl --noproxy '*' -fsS http://127.0.0.1:8765/health
```

応答の `service` が `postman-api-security-kit-demo`、`mode` が `secure-404` の場合だけ進みます。通信に失敗した場合や値が違う場合はテストを実行せず、B-1 の起動状態を確認してください。

`$work/package/security.collection.json` を開き、本人と別の利用者が同じ注文を取得する2件の GET リクエストを確認します。生成された環境ファイルの値は空なので、次の `--env-var` で接続先、2人の架空のトークン、注文番号、本人専用の確認用文字列を渡します。

```bash
postman collection run "$work/package/security.collection.json" \
  -e "$work/package/security.environment.json" \
  --env-var "base_url=http://127.0.0.1:8765" \
  --env-var "actor_owner_token=demo-owner-token" \
  --env-var "actor_non_owner_token=demo-peer-token" \
  --env-var "fixture_owner_resource_id=order-1001" \
  --env-var "canary_owner_resource=DEMO-OWNER-CANARY-DO-NOT-SHARE" \
  --no-report-events --ignore-redirects
```

本人のリクエストが `200 OK`、別の利用者が `404 Not Found` で、集計表の `assertions` 行が `executed = 3`、`failed = 0` なら成功です。本人だけが注文を取得でき、別の利用者の応答には本人専用の文字列が含まれないことを確認できました。

#### B-6. ターミナル A でサーバーを停止する

テストが終わったら、ターミナル A で **Ctrl+C** を押します。`Stopped local demo` が表示されたら終了です。途中で作業をやめる場合も停止してください。実行結果はターミナル B に表示されます。ファイルには保存されません。

### C. 自分のプロジェクトの API でテストする

[自分の OpenAPI ファイルをオフラインで解析](your-openapi.md)し、担当者と閲覧ルールを確認します。テスト用データ、隔離環境、実行許可を個別に確認してから、[Postman Collection を生成](generating-tests.md)します。デモの承認設定や環境ファイルは流用しないでください。

## 計画だけで終わった場合

以前の依頼でコマンドや書き込みを禁止した場合は、同じ会話で次のように範囲を変更します。

> このサンプルに限り、先ほど禁止したコマンド実行と新規保存を次の範囲で許可します。先ほどの回答を使って、注文の閲覧ルールをテスト用の設定ファイルと一覧表にしてください。実行前に Skill 付属の手順書（references/profile-review.md）でコマンドの書き方を確認してください。手元の PC で実行してよいのは、仕様書の確認（skill_workflow.py inspect）と設定の作成・検証（draft_review.py）だけです。保存先は .postman-security/ 内の新しいフォルダに限ります。保存先と確認結果を教えてください。既存ファイルや承認設定は変更せず、API への接続や Postman の実行はしないでください。

クライアント側でツールが制限されている場合は、文章だけでは許可を変更できません。[Skill の認識](agent-skill.md#skill-check)と権限を確認します。エージェントに書き込みを許可しない場合も、手元での作成が許されていれば、セッション終了後に同じターミナルで次の1コマンドを実行できます。

```bash
python -B scripts/draft_review.py --spec examples/openapi/orders.yaml --path '/orders/{orderId}' --policy owner_only --owner user tenant_a --peer user tenant_a --deny 404
```

読み取り専用で相談したい場合だけ「ファイル変更、コマンド実行、API 通信は禁止。計画のみ説明してください」と指定します。成果物は作られません。方針が不明ならドラフトは保留し、テナント内共有の場合は[対応する条件](agent-skill.md)を確認します。非公開の仕様書には[オフライン手順](your-openapi.md)を使います。[クライアントの手動評価](manual-evaluation.md)は別の手順です。
