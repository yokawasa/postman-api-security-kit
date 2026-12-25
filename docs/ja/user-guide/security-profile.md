# 実際のAPI向けSecurity Profile

[ユーザーガイド](README.md) · [English](../../user-guide/security-profile.md)

OpenAPIでは通常、**どのAPIがあるか**は分かっても、**誰がデータを所有し、誰のアクセスを拒否するべきか**までは分かりません。Security Profileは、ユーザーの役割、テナント、リソース所有権、認可ルール、業務フロー、テストデータの参照名を補います。形式の詳細は[JSON Schema](../../../schema/security-profile.schema.json)と[技術仕様（英語）](../../security-profile.md)を参照してください。

## 雛形の生成

```bash
python scripts/security_profile.py init --spec your-openapi.yaml --output /tmp/your-profile.yaml
```

雛形の初期値は安全側に設定されます。例えば `authorization_confirmed: false`、`isolated_environment: false`、テストデータの状態 `missing` です。各テストとAPIの対応を確認し、実際の認可ポリシーを入力してください。**テストを生成したいという理由だけで確認済みフラグを変更してはいけません。**

## BOLAテストに必要な情報

対象リソースの**所有者**と**別ユーザー**、それぞれの有効な認証情報、所有者のリソース、明示的な `deny` ルールが必要です。現在のBOLA生成処理で認める拒否応答は、対象APIの仕様で確認した `403` または `404` です。

テストデータの状態を `verified` にするのは、所有関係などを実際に確認した後だけにしてください。ソース管理に含める設定には参照名だけを記述し、アクセストークンや実際のオブジェクトIDを含めないでください。

## 検証と適用判定の精緻化

```bash
python scripts/security_profile.py validate --spec your-openapi.yaml --profile /tmp/your-profile.yaml
python scripts/security_profile.py refine --spec your-openapi.yaml --profile /tmp/your-profile.yaml --output /tmp/refined-plan.json
```

`ready` は、**必要な条件が設定上確認された状態**を表すだけです。APIリクエストが実行されたことや、認可テストが成功したことは意味しません。

架空データで動作を試したい場合は、実API向けのフラグを手動変更せず、[はじめに](getting-started.md)の手順を使ってください。

[テストの生成](generating-tests.md)
