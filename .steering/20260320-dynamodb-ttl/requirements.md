# 要求内容

## 概要

DynamoDBレコードにTTLを導入し、REALTIMEフラグに基づいて有効期限を設定する。期限切れレコードはGET時にアプリ側でフィルタして返さない。

## 背景

- DynamoDBにTTLが設定されておらず、古いレコードが永続的に残り続けている
- 不要なレコードの蓄積によるストレージコスト増加
- 古いメッセージが有効なものとして返却される可能性がある

## 実装対象の機能

### 1. TTL・expire_at の付与

レコード作成時（`save_messages`）に以下の2属性を追加設定する:

- `ttl`: Unixタイムスタンプ（DynamoDB TTL属性用、整数値）
- `expire_at`: ISO 8601形式の日時文字列（`created_at`と同一フォーマット）

**有効期限ルール:**
- `realtime=True`: 作成時刻 + 2時間（7200秒）
- `realtime=False`: 作成時刻 + 7日（604800秒）

### 2. GET時の有効期限フィルタ

`get_messages_by_acid` の返却結果に対して、`expire_at` が現在時刻を過ぎたレコードを除外する。

## 受け入れ条件

### TTL付与
- [x] `realtime=True` のレコード作成時、`ttl` が作成時刻+7200秒のUnixタイムスタンプとして保存される
- [x] `realtime=False` のレコード作成時、`ttl` が作成時刻+604800秒のUnixタイムスタンプとして保存される
- [x] `expire_at` が `created_at` と同じISO 8601フォーマット（例: `2026-03-20T14:34:56.789012+00:00`）で保存される
- [x] `ttl` と `expire_at` の示す時刻が一致する

### GETフィルタ
- [x] `expire_at` が現在時刻より過去のレコードが `get_messages_by_acid` の返却リストに含まれない
- [x] `expire_at` が現在時刻より未来のレコードは `get_messages_by_acid` で正常に取得できる
- [x] `expire_at` が存在しない既存レコード（マイグレーション前）は除外せず正常に取得できる
- [x] `count_inventory` が期限切れレコードを在庫数としてカウントしない

### テスト
- [x] `save_messages` のテストで `ttl` と `expire_at` が正しく設定されることを検証
- [x] `realtime=True` / `realtime=False` それぞれのTTL値がテストされている
- [x] 期限切れレコードがフィルタされるテストが存在する
- [x] 既存レコード（`expire_at`なし）が除外されないテストが存在する

## 成功指標

- 全テストがパスする（`uv run pytest` が成功）
- `ruff check .` でリントエラーが0件
- `mypy src/` で型エラーが0件

## スコープ外

以下はこのフェーズでは実装しません:

- 更新時のTTLリセット
- DynamoDB TTLによる自動削除の監視
- TTL値の環境変数化
- 既存レコードへのマイグレーション（バッチ更新）

## 参照ドキュメント

- `docs/ideas/20260320-dynamodb-ttl.md` - アイデアファイル
- `docs/core/architecture.md` - アーキテクチャ設計書
- `docs/core/functional-design.md` - 機能設計書
