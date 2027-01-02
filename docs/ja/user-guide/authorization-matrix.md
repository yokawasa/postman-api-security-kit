# 認可マトリクスをレビューする

[ユーザーガイド](README.md) · [English](../../user-guide/authorization-matrix.md)

認証情報を用意する前に、どの認可ルールに確認手順があるかを調べます。[インストール](installation.md)後、リポジトリのルートで次のコマンドを実行します。メモリ上でパッケージを生成して表を表示します。ファイルの書き込みや API への通信は行いません。

```bash
python scripts/authorization_matrix.py --spec examples/openapi/orders-tenant.yaml --profile examples/security-profile-tenant.example.yaml
```

## テナント共有の例を読む

[サンプルの Profile](../../../examples/security-profile-tenant.example.yaml) では、`GET /tenant-orders/{orderId}` に3つのルールを定義しています。

| 利用者 | 判断 | 確認内容 |
| --- | --- | --- |
| 所有者 | 許可 | 応答が 2xx で、確認用の文字列を含むこと。 |
| 同一テナントの別ユーザー | 許可 | 対応する確認手順がありません。所有者が読めても、共有できるかは分かりません。 |
| 別テナントのユーザー | 拒否 | 応答が 403 または 404 で、確認用の文字列を含まないこと。 |

計画されている2つの確認は準備不足で生成が止まっています。同一テナントの別ユーザーも確認する場合は、[共有の設定](generating-tests.md)を追加して再度プレビューします。プレビューで生成に成功しても実行結果は得られません。実行には別途承認が必要です。

## 未確定の判断と制約を記録する

[Security Profile](security-profile.md) に利用者とリソースを定義し、操作・リソース・利用者の組み合わせごとに `authorization` を1件追加します。未確定なら `unknown`、条件付きの許可なら `conditional`、閲覧できるレコードや項目の制限なら `filtered` を使います。後者2つでは `notes` に制約を記述します。手動レビューが必要です。[一覧の設定](generating-tests.md)では特定のレコード範囲を検証できます。同一テナントの別ユーザーのルールを次のように置き換えられます。

```yaml
- actor: same_tenant_peer
  resource: tenant_resource
  operation: "GET /tenant-orders/{orderId}"
  decision: conditional
  notes: "Allow only while assigned to this order."
```

対話で作成した共有ルールのドラフトでは、同一テナントの別ユーザーのロールは未確認です。API オーナーに確認してください。表には明示したルールと、対応する単一リソース用テンプレートの2つの確認内容が表示されます。確認手順に対応するルールがなければ `undeclared` と表示し、ルールが1件もない操作は別に列挙します。未定義の利用者や組み合わせを網羅的に発見する機能はありません。

## 新旧の Profile を比較する

テナント共有のサンプルを `current.yaml` にコピーします。拒否応答が 404 のみに変更された場合、コピーの binding の `allowed_statuses` を `[404]` にします。実行前に binding と判定根拠を再確認してください。

```bash
python scripts/authorization_matrix.py --spec examples/openapi/orders-tenant.yaml --profile current.yaml --previous examples/security-profile-tenant.example.yaml --format json
```

別テナントの行が `[403, 404]` から `[404]` に変わり、所有者と同一テナントの別ユーザーの行は変わりません。`--format json` を省略すると Markdown を表示します。両方の Profile が同じ仕様で検証に通る必要があります。利用者やリソースの名前を変更すると行の識別子が変わります。追加と削除の両方を確認してください。どちらの形式にもラベルとルールのメモが表示されるので、機密情報は記載しないでください。

対応する行の `changed_fields` には、表のルールとプレビューのほか、テストデータの参照名、保護対象の項目名、拒否の判定根拠に変更があればその項目名が表示されます。後者3つの値はローカルで比較し、出力しません。対象 URL、実際のテストデータ、実行結果は比較対象外です。Profile 全体の差分はバージョン管理で確認してください。
