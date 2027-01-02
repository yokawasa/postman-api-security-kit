# 2. Security Profile を確認・編集・検証する

[ユーザーガイド](README.md) · [English](../../user-guide/reviewing-security-profile.md)

[1-A の AI との対話](using-ai-agents.md)か [1-B のオフライン解析](your-openapi.md)で作ったドラフトを1つ用意します。対象の操作、誰に何を許可するか、拒否時の応答、テストデータの所有関係、実行環境と許可の範囲を確認します。

**注文サンプル**を使う方は、[下の手順2-1](#order-demo)へ進みます。

## 自分の API

1. API 担当者と認可ルールを確認し、[設定項目](security-profile.md)を参照してドラフトのコピーを編集します。実際のトークンや注文番号は記入しません。
2. 未確認の項目は未承認のままにします。設定を保存し、[1-B の手順4](your-openapi.md#step-4)で `spec` と `profile` に自分の仕様書と編集したコピーのパスを指定して再検証します。
3. 形式が正しく、対象のテストに必要な条件を確認できたら、[手順3でテストを生成](generating-tests.md)します。以降の注文サンプルの設定は使いません。

<a id="order-demo"></a>

## 注文サンプル

**ここからは、付属の `examples/openapi/orders.yaml` と自分で起動するサンプル API だけを使います。** 注文 `order-1001` は本人だけが閲覧でき、別の利用者には 404 を返すルールをテストします。[Postman CLI の準備](installation.md)を済ませ、ローカルでの実行が許可されている場合だけ進めてください。

以降、今使っているターミナルを **B** と呼びます。**A** をもう1つ開き、どちらもリポジトリ直下で操作します。

### 2-1. ターミナル A でサンプル API を起動する

```bash
source .venv/bin/activate
python examples/demo/server.py --mode secure-404 --port 8765
```

`Local demo: http://127.0.0.1:8765 (mode=secure-404)` と表示されたら、起動したままにします。`secure-404` は別の利用者に 404 を返すモードです。起動できなかった場合は先に進まず、ポート 8765 が空いているか確認してください。

### 2-2. ターミナル B でドラフトをコピーする

自分の開始地点に合う **どちらか一方** を実行します。

**1-A（AI）** は、`draft-xxxxxxxx` を確認済みのフォルダ名に置き換えます。

```bash
draft=".postman-security/draft-xxxxxxxx/security-profile.yaml"
```

**1-B（オフライン解析）** は、作成した `profile.yaml` を使います。

```bash
draft="$profile"
```

ここからは共通です。新しい一時フォルダにコピーし、表示されたファイルだけを編集します。元のドラフトは残ります。

```bash
source .venv/bin/activate
demo=$(mktemp -d)
cp "$draft" "$demo/profile.yaml" && echo "$demo/profile.yaml"
```

パスが表示されなければ先に進まず、`echo "$draft"` でコピー元を確認してください。

### 2-3. コピーをエディタで開き、接続先と利用者を確認する

[サンプル API の定義](../../../examples/demo/server.py)で、注文 `order-1001` の所有者が `owner` で、`demo-owner-token` と `demo-peer-token` が別の利用者を表すことを確認します。自分で起動した隔離されたデモに限り、実行許可とデータを確認できた場合だけ次の変更を行います。実 API にこれらの値を流用しないでください。

**接続先** — `target:` から `notes:` までを置き換えます。

```yaml
target:
  base_url: http://127.0.0.1:8765
  authorization_confirmed: true
  isolated_environment: true
  notes: Local demo only.
```

**テストデータ** — 次の3項目だけを表の値に合わせます。`owner` は注文した本人、`non_owner` は同じ会社の別の利用者です。すでに一致する値はそのままにします。

| 編集する場所 | 確認後の値 |
| --- | --- |
| `actors` → `owner` | `role: user`、`tenant: tenant_a`、`fixture_status: verified` |
| `actors` → `non_owner` | `role: user`、`tenant: tenant_a`、`fixture_status: verified` |
| `resources` → `owner_resource` | `owner_actor: owner`、`tenant: tenant_a`、`fixture_status: verified` |

### 2-4. 本人の許可と別の利用者の拒否を設定する

`authorization: []` を次の内容に置き換えます。AI 経由ですでに2件ある場合は、内容を照合し、重複して追加しません。

```yaml
authorization:
- actor: non_owner
  resource: owner_resource
  operation: GET /orders/{orderId}
  decision: deny
- actor: owner
  resource: owner_resource
  operation: GET /orders/{orderId}
  decision: allow
```

次に `bindings:` の中で **`test_id: AUTHZ-OBJ-001` かつ `GET /orders/{orderId}` の項目だけ**を編集します。`review_state: proposed` からその項目の `reason` までを次の内容に置き換えます。行頭の半角スペース2つを残し、ほかの候補は `proposed` のままにします。

```yaml
  review_state: confirmed
  oracle: Only the owner can read the order.
  isolation_verified: true
  allowed_statuses:
  - 404
  reason: Reviewed for this local demo only.
```

保存後に差分を確認し、設定を検証します。`diff` の終了コード 1 は差分があるという意味です。

```bash
diff -u "$draft" "$demo/profile.yaml"
python scripts/security_profile.py validate --spec examples/openapi/orders.yaml --profile "$demo/profile.yaml"
```

`"valid": true` を確認します。エラーが出たら YAML の字下げや、同じ項目を二重に追加していないかを確認してください。

確認できたら、ターミナル A と B を開いたまま[手順3で注文サンプルの Collection を生成](generating-tests.md#order-demo)します。途中でやめる場合は A で **Ctrl+C** を押してください。
