# 設計書

## アーキテクチャ概要

既存のDataレイヤー（`src/db/dynamo.py`）を修正し、TTLとexpire_atの付与・フィルタリングを追加する。レイヤー構成の変更はなく、Dataレイヤー内の修正のみで完結する。

```
Router レイヤー (変更なし)
    ↓
Service レイヤー (変更なし)
    ↓
Data レイヤー ← ★ここを修正
    - save_messages: ttl, expire_at を追加付与
    - get_messages_by_acid: expire_at による事後フィルタを追加
```

## コンポーネント設計

### 1. src/db/dynamo.py - save_messages 関数

**責務**:
- レコード保存時に `ttl` と `expire_at` を計算・付与する

**実装の要点**:
- `now` は既存の `datetime.now(timezone.utc)` を再利用
- `realtime` フラグに応じて有効期限を算出:
  - `realtime=True`: `timedelta(hours=2)`
  - `realtime=False`: `timedelta(days=7)`
- `ttl`: `int(expire_datetime.timestamp())` でUnixタイムスタンプに変換
- `expire_at`: `expire_datetime.isoformat()` で `created_at` と同一フォーマット
- `put_item` の `Item` dict に `ttl` と `expire_at` を追加

### 2. src/db/dynamo.py - get_messages_by_acid 関数

**責務**:
- クエリ結果から期限切れレコードを除外する

**実装の要点**:
- クエリ結果の `items` に対して、Pythonの事後フィルタを適用
- `expire_at` が存在しないレコード（既存データ）は有効として扱う（除外しない）
- `expire_at` が存在する場合、現在時刻と比較して未来のもののみ残す
- フィルタはDynamoDB側ではなくアプリ側で実行（DynamoDB TTLの削除遅延を回避）

### 3. src/api/v1/services/constants.py - TTL定数

**責務**:
- TTLの秒数を定数として定義

**実装の要点**:
- `REALTIME_TTL_SECONDS = 7200`（2時間）
- `NON_REALTIME_TTL_SECONDS = 604800`（7日）

## データフロー

### レコード作成時（save_messages）
```
1. now = datetime.now(timezone.utc)
2. msg["realtime"] を参照
3. realtime=True → expire = now + 2時間, realtime=False → expire = now + 7日
4. ttl = int(expire.timestamp())
5. expire_at = expire.isoformat()
6. Item に ttl, expire_at を追加して put_item
```

### レコード取得時（get_messages_by_acid）
```
1. DynamoDB query 実行（既存ロジック）
2. 取得した items をループ
3. item に expire_at がなければ → 有効（既存レコード互換）
4. item["expire_at"] を datetime にパース
5. expire_at > now なら有効、そうでなければ除外
6. フィルタ済みリストを返却
```

## エラーハンドリング戦略

### expire_at パースエラー
- `expire_at` が不正な値の場合、そのレコードは有効として扱う（安全側に倒す）
- ログにwarningを出力

### 既存レコード互換
- `expire_at` フィールドが存在しないレコードは除外しない
- 追加のマイグレーション処理は不要

## テスト戦略

### ユニットテスト
- `save_messages` で `realtime=True` のレコードに `ttl` = now+7200, `expire_at` が付与される
- `save_messages` で `realtime=False` のレコードに `ttl` = now+604800, `expire_at` が付与される
- `get_messages_by_acid` で期限切れレコードが除外される
- `get_messages_by_acid` で `expire_at` なしの既存レコードが除外されない

### 統合テスト
- `count_inventory` が期限切れレコードを在庫としてカウントしないことを検証

## 依存ライブラリ

新規ライブラリの追加はなし。既存の `datetime`, `boto3` のみ使用。

## ディレクトリ構造

```
src/
├── api/v1/services/
│   └── constants.py          # ★ TTL定数を追加
└── db/
    └── dynamo.py              # ★ save_messages, get_messages_by_acid を修正
tests/
    └── test_api.py            # ★ TTL関連テストを追加
```

## 実装の順序

1. `constants.py` にTTL定数を追加
2. `save_messages` に `ttl` / `expire_at` の計算・付与ロジックを追加
3. `get_messages_by_acid` に期限切れフィルタを追加
4. テストを追加・実行
5. リント・型チェック

## セキュリティ考慮事項

- TTL値はサーバー側で算出するため、クライアントからの改ざんリスクはない
- タイムゾーンは一貫して UTC を使用（`timezone.utc`）

## パフォーマンス考慮事項

- フィルタはアプリ側で実施するため、DynamoDBクエリの結果セットが大きい場合にオーバーヘッドがある
- ただし在庫上限が INVENTORY_LIMIT=6 であり、レコード数は少数のため影響は無視できる
- DynamoDB TTL による自動削除（最大48時間遅延）がバックグラウンドで不要レコードを物理削除する

## 将来の拡張性

- TTL秒数を環境変数で変更可能にする（Settings に追加）
- 更新時のTTLリセット対応
