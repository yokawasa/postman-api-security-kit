# インストールと動作環境

プロジェクトのルートディレクトリから、Python 3.12以降で実行します。

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

このコマンドは、YAMLの処理とJSON Schemaの検証などに必要なPythonライブラリを導入し、単体テストを実行します。**Collectionを生成するだけならPostmanアカウントは必要ありません。** Postman Collectionを実行する場合は、[Postman CLI](https://learning.postman.com/docs/postman-cli/postman-cli-overview/)を別途導入・設定してください。

ローカルのサンプルAPIには利用可能なポートが必要です。APIサーバー自体はPython標準ライブラリだけで動作するため、Docker、クラウドアカウント、データベース、外部APIキーは不要です。

最初の一連の操作は[はじめに](getting-started.md)を参照してください。実際のAPIを検証する場合は[Security Profileの設定](security-profile.md)へ進みます。サンプル専用のトークンや承認済みフラグを実APIへ流用しないでください。

[User Guideへ戻る](README.md)
