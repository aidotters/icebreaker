# 要求内容

## 概要

アカウント識別子（acid）の受け渡し方法を、クエリパラメータ/リクエストボディからHTTPヘッダー（`X-Account-Id`）に統一する。

## 背景

- GET/POSTではクエリパラメータ、PUTではリクエストボディとして acid を受け取っており、エンドポイントごとに受け渡し方法が異なる
- 認証・識別情報がURLに含まれることで、ログやブラウザ履歴に残るリスクがある
- 全エンドポイントで acid の受け渡し方法を統一し、関心事を分離する

## 実装対象の機能

### 1. ヘッダーからの acid 取得

各エンドポイント（GET/POST/PUT）のハンドラで `X-Account-Id` ヘッダーから acid を取得するように変更する。FastAPI の `Depends` を活用し、共通の依存関数で統一的に取得する。

### 2. 既存パラメータの削除

- GET/POST の `validate_acid` 依存関数からクエリパラメータ定義（`Query`）を削除し、ヘッダー取得（`Header`）に変更
- PUT の `UpdateStatusRequest` リクエストモデルから `acid` フィールドを削除し、ヘッダー経由で取得

## 受け入れ条件

### ヘッダー統一

- [x] GET `/messages` エンドポイントが `X-Account-Id` ヘッダーから acid を取得する
- [x] POST `/messages` エンドポイントが `X-Account-Id` ヘッダーから acid を取得する
- [x] PUT `/messages` エンドポイントが `X-Account-Id` ヘッダーから acid を取得する
- [x] クエリパラメータ（GET/POST）から acid パラメータが削除されている
- [x] リクエストボディ（PUT）から acid フィールドが削除されている

### エラーハンドリング

- [x] `X-Account-Id` ヘッダーが未指定の場合、HTTP 422 でエラーメッセージ `"X-Account-Id header is required"` を返す
- [x] `X-Account-Id` ヘッダーの値が `^[a-zA-Z0-9]{1,64}$` に一致しない場合、HTTP 422 でバリデーションエラーを返す

### テスト

- [x] GET エンドポイントのテストが `X-Account-Id` ヘッダー方式に更新されている
- [x] POST エンドポイントのテストが `X-Account-Id` ヘッダー方式に更新されている
- [x] PUT エンドポイントのテストが `X-Account-Id` ヘッダー方式に更新されている
- [x] ヘッダー未指定時のエラーレスポンステストが存在する
- [x] ヘッダー値が不正な場合のバリデーションエラーテストが存在する

## 成功指標

- 全エンドポイントで acid の受け渡し方法が `X-Account-Id` ヘッダーに統一されている
- 既存テストがすべてパスする

## スコープ外

以下はこのフェーズでは実装しません:

- 認証・認可の仕組みの導入
- ヘッダー値のバリデーション強化（現行の正規表現 `^[a-zA-Z0-9]{1,64}$` を維持）

## 参照ドキュメント

- `docs/core/architecture.md` - アーキテクチャ設計書
- `docs/core/development-guidelines.md` - 開発ガイドライン
- `docs/ideas/20260320-acid-header-migration.md` - アイデアファイル
