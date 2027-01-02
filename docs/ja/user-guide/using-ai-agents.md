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

手順3で確認したドラフトを使い、本人と別の利用者で同じ注文を取得します。A は不要です。[Postman CLI の準備](installation.md)を済ませ、手元のサンプル API への通信と Postman CLI の実行が許可されている場合だけ進めてください。

AI とのセッションを終了します。ここからは自分でコマンドを実行します。ターミナルを2つ用意し、どちらもリポジトリ直下で操作してください。

#### B-1. ターミナル A でサンプル API を起動する

```bash
source .venv/bin/activate
python examples/demo/server.py --mode secure-404 --port 8765
```

`Local demo: http://127.0.0.1:8765 (mode=secure-404)` と表示されたら、起動したままにします。`secure-404` は別の利用者に 404 を返すモードです。起動できなかった場合は先に進まず、ポート 8765 が空いているか確認してください。

#### B-2. ターミナル B で Postman Collection を生成する

`draft-xxxxxxxx` を手順3で開いたフォルダ名に置き換えます。`draft` は入力フォルダ、`work` は今回の出力用に作る一時フォルダです。

```bash
source .venv/bin/activate
draft=".postman-security/draft-xxxxxxxx"
work=$(mktemp -d)
echo "$work"
python examples/demo/prepare.py --port 8765 --order-draft "$draft" --output "$work/package"
```

`prepare.py` はサンプル API の起動モードを確認し、`$draft/security-profile.yaml` からテストを生成します。手順2の例どおりの未編集のドラフトだけが対象です。デモ専用の承認情報はメモリ上のコピーにだけ補うため、元の設定と手順3の `blocked = 1` は変わりません。

`Prepared 1 scenario(s), 2 requests` と表示されたら、`$work/package` に次の3ファイルができます。

- `security.collection.json` に本人と別の利用者のリクエストと検証内容が入ります。
- `security.environment.json` に接続先と架空の利用者・注文の値が入ります。
- `coverage-manifest.json` に生成したテストの内訳が記録されます。

#### B-3. 同じターミナル B でテストを実行する

次のコマンドが Postman CLI を呼び出し、生成した2件のリクエストを送ります。`--demo-local` は手元のデモ専用です。

```bash
python scripts/run_security_tests.py --demo-local --package "$work/package" --output "$work/results"
```

次の3行が表示されれば成功です。

```text
Execution: passed
Generated scenarios: 1 (2 requests)
JUnit assertions: 3 reported, 3 passed, 0 failed, 0 errors, 0 skipped
```

本人が注文を取得できること、別の利用者には 404 が返ること、その応答に本人専用の確認用文字列が含まれないことを検証しています。`unknown` はカタログ単位の合否を集計していないという意味です。実行結果は `$work/results/security-execution.json` に保存されます。詳しくは[結果の読み方](interpreting-results.md)を参照してください。

#### B-4. ターミナル A でサーバーを停止する

テストが終わったら、ターミナル A で **Ctrl+C** を押します。`Stopped local demo` が表示されたら終了です。途中で作業をやめる場合も停止してください。再度試すときは B-1 からやり直すと、新しいフォルダに結果が保存されます。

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
