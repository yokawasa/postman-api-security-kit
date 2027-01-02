# 5. テスト結果の読み方

[ユーザーガイド](README.md) · [English](../../user-guide/interpreting-results.md)

注文サンプルを続ける場合は[このページの注文サンプル](#order-demo)へ進んでください。

**「生成された」「実行された」「成功した」は別々の状態です。** 数字を混同しないでください。

## レポートのサンプル

セットアップなしで、同じ注文取得 API の出力を比較できます。まず Markdown の **Execution** を開き、集計処理に使う項目は JSON の `execution` で確認してください。

| 例 | 生成リクエスト数 | `execution.status` | アサーションの結果 | ファイル |
| --- | ---: | --- | --- | --- |
| 実行条件が未充足 | 0 | `unknown` | 未実行 | [HTML](../../../examples/coverage/blocked.html) · [Markdown](../../../examples/coverage/blocked.md) · [JSON](../../../examples/coverage/blocked.json) |
| デモでアクセスを拒否 | 2 | `passed` | 3件成功、0件失敗 | [HTML](../../../examples/coverage/passed.html) · [Markdown](../../../examples/coverage/passed.md) · [JSON](../../../examples/coverage/passed.json) |
| デモでアクセスを誤って許可 | 2 | `failed` | 1件成功、2件失敗 | [HTML](../../../examples/coverage/failed.html) · [Markdown](../../../examples/coverage/failed.md) · [JSON](../../../examples/coverage/failed.json) |

1行目は下のコマンドで生成した例です。最初のバインディングの状態（`bindings[0].status`）は `blocked` です。足りない条件は `bindings[0].missing` で確認できます。残りの2行は[デモCI](https://github.com/yokawasa/postman-api-security-kit/actions/runs/52240199096)で同じテストを異なる設定のローカルサーバーで実行した結果です。失敗したのはアサーション2件です。シナリオごとの成否は判定できないため、どちらも `scenario_results` の各値は `null` です。

## カバレッジを確認する

[初期設定](installation.md)後、リポジトリ直下で次を実行します。付属のサンプルには実行許可がなく、ブロック理由を確認できます。API への送信や Postman の起動はありません。

```bash
work=$(mktemp -d)
python scripts/generate_postman.py --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml --output "$work/package"
python scripts/coverage_report.py --package "$work/package"
python scripts/coverage_report.py --package "$work/package" --format json > "$work/coverage.json"
python scripts/coverage_report.py --package "$work/package" --format html > "$work/coverage.html"
```

**ブラウザで見る場合**は `$work/coverage.html` を開きます。GitHub 上の HTML サンプルは「Download raw file」で保存してから開いてください。外部通信や JavaScript は不要です。グラフは実行結果がある場合にアサーションの内訳を示します。最初は各ルールの詳細が開いています。見出しを選ぶと、不足条件や検査予定の項目を折りたたんだり再表示したりできます。印刷時は必要なルールを開いておきます。

Markdown は標準出力、JSON は `$work/coverage.json` に出ます。例では1件がブロックされ、生成リクエストは0件です。構造上の候補は、操作が1つ以上一致した定義の数です。テンプレート対応数や Profile のルール数とは別に読みます。1つの定義に複数の操作を紐付けられるため、各行を合計しないでください。

- ドラフトの照合には `--answers ANSWERS --spec SPEC --profile DRAFT` の3点を追加します。元の回答から未承認のドラフトと生成物を再現し、一致した場合だけ方針を表示します。編集・承認後の Profile には使えません。
- 実行済みのパッケージでは `--execution PATH/TO/security-execution.json` を追加します。ランナーが記録したマニフェストと Collection のダイジェストで取り違えを検出します。同じ生成物を使う複数の実行や対象環境は区別できません。実行記録の真正性も証明しません。対応しない旧形式はエラーになります。レポートのために無断で再実行しないでください。
- 終了コード0はレポート作成の成功です。テストの成否は JSON の `execution.status` で確認します。環境ファイルは読みませんが、レポートには操作パスなどが含まれるため非公開で扱ってください。
- `bindings[0]` はプロファイルの最初のバインディングです。フォルダーとリクエストの位置も 0 始まりです。

## 認可ルールごとの実行結果

認可マトリクスとカバレッジレポートで同じ `rule_id` を探します。同じプロファイルの履歴内で、操作・リソースの別名・利用者の別名の組み合わせを識別します。いずれかを改名すると ID が変わります。並べ替えや許可・拒否の変更では変わりません。ID は非公開で管理してください。テスト定義には別途カタログ ID があります。

`rule_evidence.confirmed` は、確認済みバインディングと一致する宣言済みルールの数です。生成が保留されたものも含みます。所有者の許可ルールは、所有者の事前確認に対応します。該当するバインディングがないルールも未確認として表示します。従来の `--tenant-id` デモでは同一テナントの別利用者の結果は不明です。

`fully_observed` は、予定した検査すべての結果が揃ったルール数で、成功と失敗の両方を含みます。一部の検査で失敗が確認できれば、残りが未実施でもルールは `failed` と表示します。この場合は集計に含めません。所有者の事前確認が失敗すると拒否の判定は不明です。JUnit の結果に欠落・重複・スキップ・認識できない形式があれば、その実行全体でルールとの対応付けを見送ります。上のサンプルは集計値のみを再現したためルールごとの結果は不明です。照合できたアサーションの結果は JSON の `bindings[].requests[].outcomes` で確認できます。

## 生成結果

`coverage-manifest.json` にはカタログの件数、Postmanのリクエストを生成できたシナリオ数、そして各項目が `blocked`、`unbound`、`unsupported`、`not_applicable`、`generated` となった理由が記録されます。**実行時の成功・失敗や脆弱性を報告するファイルではありません。**

ローカルBOLAの例では、1シナリオから2リクエストが生成されます。正常なAPIでは所有者が `200`、別ユーザーが `403` を受け取り、検証が成功します。脆弱なAPIでは別ユーザーに `200` と所有者専用の確認用文字列が返るため、**テストが失敗することが期待されます**。

成功した場合に確認できるのは、「所有者が確認用文字列を含むデータを正常に取得できた」「別ユーザーは指定した拒否応答を受け取った」「別ユーザーの応答にその文字列が含まれなかった」という限られた範囲だけです。別の機密情報が漏れていないこと、すべてのエンドポイントが安全であること、OWASPなどの要件を全面的に満たすことは証明しません。

`no_structural_match` は対象外であることの証明ではありません。また、Security Profileの `ready` はPostmanテストの実装済みや実行済みを意味しません。外部基準ごとの実行網羅率も、現段階では算出できません。

## 実行結果

`scripts/run_security_tests.py` を実行したら、出力先の `security-execution.json` を確認します。

このファイルでは、生成したシナリオ数とJUnitの検証項目数を分けて扱います。JUnitの集計だけではテストID単位で実行完了を証明できないため、**シナリオ単位の実行網羅率は不明のまま**にしています。

集計形式の詳細は[実行・レポートの仕様（英語）](../../execution-reporting.md)を参照してください。

| 状態 | 意味と次の対応 |
| --- | --- |
| `unbound` | 対象操作の明示的な設定がない。操作と認可ルールを確認する。 |
| `blocked` | 承認やテストデータが不足している。フラグを勝手に変更せず、不足条件を解消する。 |
| `unsupported` | 生成処理が未実装。別途レビューした手動テストを検討する。 |
| `not_applicable` | 確認した設定では対象外。実行結果ではない。 |
| `generated` | リクエストを生成しただけで、実行済みとは限らない。 |
| 検証の失敗・エラー | 実際の応答と所有者側の事前確認、テストデータを調査する。全ての失敗が脆弱性とは限らない。 |
| スキップ・レポートなし | 検証できていない。原因を解消して再実行する。 |

CLIは、カタログ定義数、生成シナリオ・リクエスト数、JUnitの検証項目数と結果を分けて表示します。カタログのシナリオ単位の実行・成功件数は不明のままです。実行結果が存在しない場合に「失敗0件」と解釈してはいけません。[エージェントスキルの評価](agent-skill.md#エージェントスキルの評価)はAIの動作評価であり、APIの実行網羅率とは別です。

<a id="order-demo"></a>

## 注文サンプル

ターミナル B で、2件の GET の応答と各検証の `Pass` 表示を確認します。確認用文字列の有無は Postman が自動で検証します。

- [ ] 本人の注文取得は `200 OK` で、本人専用の確認用文字列が含まれます。
- [ ] 別の利用者には `404 Not Found` が返り、確認用文字列は含まれません。
- [ ] 集計表の `assertions` 行が実行3件、失敗0件です。

すべて一致すれば、今回の注文と2人の利用者について、設定どおりに閲覧が制限されました。本人が 200 にならなければ注文番号とトークンを、別の利用者が 403 なら起動モードを確認してください。

テストが終わったら、ターミナル A で **Ctrl+C** を押します。`Stopped local demo` が表示されたら終了です。途中で作業をやめる場合も停止してください。実行結果はターミナル B に表示されます。ファイルには保存されません。
