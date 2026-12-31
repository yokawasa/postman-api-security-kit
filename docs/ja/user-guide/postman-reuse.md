# 既存の Postman テストを活用する

[ユーザーガイド](README.md) · [English](../../user-guide/postman-reuse.md)

[インストール](installation.md)後、リポジトリのルートで[サンプル Collection](../../../examples/postman/tenant-checks.json) を試します。Postman CLI、認証情報、サーバーは不要です。ローカルファイルを読み取り、スクリプトの実行、変数の展開、リクエストの送信は行いません。

## 対応候補を探す

```bash
work=$(mktemp -d)
review_tenant_checks() {
  python scripts/review_postman.py --spec examples/openapi/orders-tenant.yaml \
    --profile examples/security-profile-tenant.example.yaml \
    --collection examples/postman/tenant-checks.json "$@"
}
review_tenant_checks --save "$work/review.json"
echo "$work/review.json"
```

所有者向けのテスト1件が同じ操作の3ルールに候補として表示され、最初はどれも未選択です。2番目のリクエストにテストはありません。位置は1から数えます。`root.1.1#1` は最初のフォルダの最初の項目にある1番目のイベントです。継承したイベントには定義元のフォルダや Collection の位置が表示されます。元のファイルの該当箇所を確認してください。

OpenAPI のメソッドとパスで照合し、区間全体がパラメータの経路より固定パスを優先します。ホストとクエリは無視し、先頭のベース URL 変数、ドメイン名、localhost に対応します。ポートも指定できます。曖昧な一致は除外します。パスの接頭辞は揃え、できるだけ完全な HTTP URL を使ってください。スキームを省く場合、ドメイン名は3区分以上にするかポートを明記します。ドットを含む相対パスはホスト名と区別しにくいため、元のパスを確認してください。変数のスキーム（`{{protocol}}://`）、先頭に連続する変数（`{{base_url}}{{prefix}}/`）、`localhost` 以外の1区分のホスト名（`api:8080/`）は照合されません。有効なテストスクリプトに内容があっても、コメント、準備処理、無関係な検証だけの場合があります。利用者、実行時の URL、結果、検証の意味は推測しません。

## 判断を記録する

作業ファイルを手元で開き、候補ごとに利用者、認証情報の参照元、テナント、対象データ、期待ステータス、データの検証内容を[認可マトリクス](authorization-matrix.md)と照合します。編集するのは `review` と準備時間の `seconds` だけです。この例では所有者を `reuse`、他の2件を `reject` にします。判断を保留する場合は `pending` のままにします。方針が不明な場合は先に確認してください。

```bash
review_tenant_checks --review "$work/review.json"
```

編集後は3ルール中1件が選択済みになります。同じルールで複数のテストを選択しても1件と数えます。レポートを JSON で出力する場合は `--format json` を使います。再入力できるのは `--save` で作成した作業ファイルです。リクエストの移動や方針の変更に古い判断を引き継がないよう、入力ファイルの内容が変わったら作り直します。この整合性チェックには署名や承認の効力はありません。`fixture_status` の変更もプロファイルの変更にあたるため、計測と確認を終えてから編集してください。

## 準備時間を測る

プロファイル上の各利用者とリソースを、共用・未使用のものも含めて1回ずつ表示します。準備や再確認にかかった秒数を整数で記録するか、以下のタイマーを使います。Enter で各作業の計測を開始・終了します。開始前に `s` を入力するとスキップできます。練習には架空のデータを使い、認証情報は入力しないでください。

```bash
review_tenant_checks --review "$work/review.json" --time --save "$work/timed.json"
review_tenant_checks --review "$work/timed.json" --format json
```

計測には `--save` で新しい保存先を指定します。入力待ちで中断しても計測済みの時間は保存されます。`--time` を付け、そのファイルを `--review` に指定し、新しい `--save` パスで再開できます。計測済みの項目は再度尋ねません。0 は計測済み、`null` は未計測です。同じ対象と計測範囲で未計測の項目がない場合に合計を比較します。承認待ちや実行の時間は分けてください。準備だけを確認する場合は最初から `--collection` を省略します。

自分のプロジェクトでは OpenAPI、確認済みのプロファイル、非公開の Collection v2.1 JSON を指定します。候補が5万組を超える場合は入力を分割してください。作業ファイルやレポートは非公開で管理してください。プロファイルのラベル、操作パス、位置、入力ファイルのハッシュ値を含みます。Collection の名前、本文、URL、スクリプト、ヘッダーは出力しません。計測や選択は準備状態、テスト生成、カバレッジを変更しません。[独立した実行承認](running-tests.md)は引き続き必要です。
