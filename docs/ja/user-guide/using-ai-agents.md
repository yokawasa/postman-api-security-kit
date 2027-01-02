# Claude Code・Codex と認可テストの下書きを作る

[ユーザーガイド](README.md) · [English](../../user-guide/using-ai-agents.md)

付属の注文 API で、質問に答えて **Security Profile と認可マトリクスを手元に残す**ところまで試します。ターミナルは1つで済みます。Postman や稼働中の API は不要です。

## 1. セッションを開始する

[初期設定](installation.md)後、リポジトリ直下で起動します。Codex の場合は `claude` を `codex` に置き換えます。

```bash
source .venv/bin/activate
claude
```

クライアントで Skill とサンプルの読み取り、下記のローカル処理、`.postman-security/` 内の新規作成を許可してください。許可を求められたら対象のコマンドと保存先を確認します。会話やツールの出力はモデル提供元に送られることがあります。秘密情報、顧客データ、非公開の仕様は入力しません。

## 2. 最初にこの依頼を送る

> api-security-testing Skill を使い、examples/openapi/orders.yaml の GET /orders/{orderId} の下書きを作ってください。ローカルで inspect と draft_review.py を実行し、.postman-security/ の下に新規保存して検証することを許可します。不明な認可条件だけ質問し、回答が揃ったら保存先と検証結果を示してください。既存ファイルの上書き、承認設定の変更、API 通信、Postman 実行は禁止です。

誰が閲覧できるか聞かれたら、次の架空の条件を伝えます。最初の依頼と一緒に送っても構いません。

> 所有者だけが閲覧できます。両者のロールは user、テナントは tenant_a です。別ユーザーは 404 のみです。テストデータは未確認で、API の実行許可はありません。

## 3. 作成されたファイルを確認する

エージェントが返した `.postman-security/draft-…/` をエディタで開きます。実行ごとに新しいフォルダができ、前の下書きは残ります。Git の追跡対象外ですが、機密情報は保存しないでください。

| ファイル | この例での確認点 |
| --- | --- |
| `answers.json` | 回答は所有者限定、拒否は `[404]` のみ |
| `security-profile.yaml` | `AUTHZ-OBJ-001` が `proposed` で、承認は未設定 |
| `authorization-matrix.md` | 所有者は許可、別ユーザーは拒否。他の操作の未定義ルールも表示 |
| `readiness-report.md` | `ready = 0`、`blocked = 1` とその理由 |

**下書きの検証成功とテストの実行は別です。** ルールのレビュー、テストデータ、隔離環境、実行許可が未確認なので、ここで止まります。Collection は保存されません。[テスト生成](generating-tests.md)には別途確認済みの設定を使います。[ローカルデモ](getting-started.md)にも専用のデータがあります。

次回は、以前の `answers.json` のパスと同じ仕様書を指定して「この回答で新しい下書きを作って」と依頼できます。設定ファイルを直接編集した内容は回答ファイルから復元できません。

## 計画だけで終わった場合

以前の依頼でコマンドや書き込みを禁止した場合は、同じ会話で次のように範囲を変更します。

> 先ほどのローカルコマンドと書き込みの禁止を、このサンプルの inspect、draft_review.py、.postman-security/ 内の新規作成と検証に限り解除します。回答済みの条件をそのまま使い、不足分だけ質問して、下書きを保存してください。API 通信、Postman 実行、承認設定の変更は禁止のままです。

クライアント側でツールが制限されている場合は、文章だけでは許可を変更できません。[Skill の認識](agent-skill.md#skill-check)と権限を確認します。エージェントに書き込みを許可しない場合も、手元での作成が許されていれば、セッション終了後に同じターミナルで次の1コマンドを実行できます。

```bash
python -B scripts/draft_review.py --spec examples/openapi/orders.yaml --path '/orders/{orderId}' --policy owner_only --owner user tenant_a --peer user tenant_a --deny 404
```

読み取り専用で相談したい場合だけ「ファイル変更、コマンド実行、API 通信は禁止。計画のみ説明してください」と指定します。成果物は作られません。方針が不明なら下書きは保留し、テナント内共有の場合は[対応する条件](agent-skill.md)を確認します。非公開の仕様書には[オフライン手順](your-openapi.md)を使います。[クライアントの手動評価](manual-evaluation.md)は別の手順です。
