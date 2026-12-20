# 日本語ドキュメント

[日本語 User Guide](user-guide/README.md)では、ローカルのBOLA検証から、許可されたAPIに対するセキュリティテストの準備・実行までを説明します。

## User Guide

- [はじめに：BOLAの脆弱性を検出する](user-guide/getting-started.md)
- [インストールと動作環境](user-guide/installation.md)
- [Security Profileの設定](user-guide/security-profile.md)
- [テストの生成](user-guide/generating-tests.md)
- [テストの実行](user-guide/running-tests.md)
- [結果の読み方](user-guide/interpreting-results.md)
- [トラブルシューティング](user-guide/troubleshooting.md)

仕様や内部設計については[英語の技術ドキュメント](../README.md)を参照してください。

**現在の制限：** Postmanで実行可能なテストの生成に対応しているのは `AUTHZ-OBJ-001` のみです。ほかのカタログ項目はテスト定義であり、実行済みのセキュリティ検証を意味しません。
