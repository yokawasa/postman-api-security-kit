# プルリクエストで認可の変更をレビューする

[ユーザーガイド](README.md) · [English](../../user-guide/authorization-regression.md)

[インストール](installation.md)後、リポジトリのルートで次の例をオフラインで実行します。一時ファイルに操作を追加し、3件の認可判断を残したままテナントの検証を削除します。

```bash
work=$(mktemp -d)
spec=examples/openapi/orders-tenant.yaml
profile=examples/security-profile-tenant.example.yaml
cp "$spec" "$work/new.yaml"
printf '\n  /summary:\n    get:\n      responses: {"200": {description: OK}}\n' >> "$work/new.yaml"
sed '/^bindings:/,$d' "$profile" > "$work/new-profile.yaml"
echo 'bindings: []' >> "$work/new-profile.yaml"
python scripts/authorization_regression.py \
  --previous-spec "$spec" --previous-profile "$profile" \
  --spec "$work/new.yaml" --profile "$work/new-profile.yaml"
```

ルールのない新規操作が1件、失われた検証が2件（所有者の正常系とアクセス拒否）表示されます。どちらも削除前から生成が止まっていました。同じテナントの別の利用者には元々検証がありません。集計結果を誰が閲覧できるか、削除した検証の代わりに何を使うか、なぜ変更するかを確認し、判断の根拠と残る課題の担当者を PR に記録します。

## 自分の変更を確認する

変更前にはマージ先、変更後には提案中の OpenAPI とプロファイルを指定します。両方とも同じバージョンの生成ツールで検証に通る必要があります。自動処理には `--format json` を使います。指摘があっても正常終了します。入力が不正な場合は比較を中止します。

- メソッドとパスで操作を、リソースと利用者で行を照合します。改名は削除と追加になります。判断が未定でもルールが1件あれば、ルールのない操作の一覧から外れます。各行の課題も確認してください。
- OpenAPI の認証要件は継承、上書き、スコープ名の変更を確認します。認証方式の定義、レスポンス仕様、実装の変更は別途確認してください。[認可マトリクス](authorization-matrix.md)の計画の差分から実行時の動作は判断できません。
- 対応テンプレートの検証が行から消えた場合や、生成可能だった検証がブロックまたは未対応になった場合に、失われた検証として表示します。期待値の変更は左右に並びます。既存の課題とは、同じ行で課題の分類が変わっていないことです。メモ、テストデータの参照名、判定根拠の本文は元の差分で確認します。
- 必要に応じて `--previous-collection` と `--previous-review` に変更前のエクスポートと[レビュー済みの確認表](postman-reuse.md)を指定します。変更された行で以前再利用を選んだものだけが表示されます。元の Collection で該当箇所を確認し、新しいエクスポートは別途レビューしてください。スクリプトの比較や承認の引き継ぎは行いません。

このリポジトリの検証ジョブでは、テナントの例についてマージ先とマージ後の想定状態を比較します。流用する場合はワークフローの2つのパスを変更します。ジョブのサマリーに掲載するのは公開可能と確認した入力に限ります。レポートには操作のパス、利用者名、リソース名、フィールド名が含まれます。非公開の比較はローカルで行ってください。
