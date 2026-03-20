# 設計書

## アーキテクチャ概要

Docker Compose で3コンテナを同一ネットワーク上に配置し、API コンテナから DynamoDB Local コンテナへ接続する構成。既存の環境変数による切替機構（`config.py` + `dynamodb_endpoint_url`）をそのまま活用する。

```
┌─────────────────────────────────────────────────┐
│  Docker Compose Network (default)               │
│                                                 │
│  ┌─────────┐    ┌──────────────┐               │
│  │   api   │───▶│ dynamo-local │               │
│  │  :8000  │    │    :8000     │               │
│  └─────────┘    └──────┬───────┘               │
│                        │                        │
│                 ┌──────┴───────┐               │
│                 │ dynamo-admin │               │
│                 │    :8001     │               │
│                 └──────────────┘               │
│                                                 │
└─────────────────────────────────────────────────┘

ホストからのアクセス:
  - localhost:8000 → api
  - localhost:8001 → dynamo-local
  - localhost:8002 → dynamo-admin
```

## コンポーネント設計

### 1. docker-compose.yml

**責務**:
- 3コンテナの定義と起動順序の制御
- ネットワーク・ボリューム・環境変数の管理

**実装の要点**:
- `depends_on` で dynamo-local → api, dynamo-local → dynamo-admin の起動順序を保証
- api コンテナは `.env` ファイルを `env_file` で読み込む
- ソースコード（`src/`, `main.py`）をボリュームマウントしてホットリロード対応
- dynamo-admin の `DYNAMO_ENDPOINT` 環境変数で dynamo-local を指定

### 2. Dockerfile（開発用）

**責務**:
- Python 3.13 + uv 環境の構築
- 依存パッケージのインストール

**実装の要点**:
- ベースイメージ: `python:3.13-slim`
- uv をインストールし、`pyproject.toml` + `uv.lock` から依存パッケージをインストール
- ソースコードはボリュームマウントのため COPY 不要（`pyproject.toml` と `uv.lock` のみ COPY）
- entrypoint で `scripts/init_dynamodb.py` を実行後、`uvicorn` を起動
- `CMD`: `sh -c "uv run python scripts/init_dynamodb.py && uv run uvicorn src.api.v1.main:app --host 0.0.0.0 --port 8000 --reload"`

### 3. scripts/init_dynamodb.py

**責務**:
- DynamoDB Local 起動後に `first_messages` テーブルを自動作成

**実装の要点**:
- 既存の `src/db/dynamo.py` の `create_table()` を呼び出す Python スクリプト
- DynamoDB Local の起動完了をリトライ付きで待機（最大30秒、3秒間隔で10回）
- テーブルが既に存在する場合はスキップ（冪等性を保証）
- api コンテナの entrypoint で API 起動前に実行

### 4. .env.example の更新

**責務**:
- Docker 環境用の環境変数サンプルを追記

**実装の要点**:
- `DYNAMODB_ENDPOINT_URL=http://dynamo-local:8000` をコメント付きで追加
- `USE_MOCK_LONGTERM_MEMORY=true`, `USE_MOCK_USER_ATTRIBUTES=true` は Docker 環境でもモックを使用（外部サービスは Docker 化しない）

## データフロー

### Docker 環境での API リクエスト処理
```
1. ホストから localhost:8000 へ HTTP リクエスト
2. api コンテナの FastAPI が受信
3. services/graph.py がグラフベース処理を実行
4. infra 層: longterm_memory, user_attributes はモック実装を使用
5. db/dynamo.py が DYNAMODB_ENDPOINT_URL=http://dynamo-local:8000 へ接続
6. DynamoDB Local がデータを処理しレスポンス返却
```

### テーブル自動作成フロー
```
1. docker compose up で dynamo-local コンテナが起動
2. api コンテナの entrypoint で init_dynamodb.py が実行される
3. init_dynamodb.py が dynamo-local:8000 への接続をリトライで待機
4. 接続成功後、src/db/dynamo.py の create_table() で first_messages テーブルを作成
5. テーブル作成完了後（既存の場合はスキップ）、uvicorn が起動
```

## エラーハンドリング戦略

### コンテナ起動順序
- `depends_on` で起動順序を制御
- api コンテナの entrypoint 内で init_dynamodb.py がリトライ付き待機により DynamoDB Local の起動完了を保証

### テーブル作成の冪等性
- `create-table` がエラー（ResourceInUseException）を返す場合はスキップ
- コンテナ再起動時にも問題なく動作

## テスト戦略

### 手動テスト（Docker 環境）
- `docker compose up` でコンテナ起動を確認
- curl で各 API エンドポイントにリクエストし動作確認
- dynamo-admin の GUI でデータ確認

### 既存テスト（変更なし）
- テストは引き続き moto でモックして実行（`uv run pytest`）
- Docker 環境とテスト環境は独立

## 依存ライブラリ

新規追加なし。既存の依存ライブラリで対応可能。

## ディレクトリ構造

```
project/
├── Dockerfile                    # 新規: API用（開発用）
├── docker-compose.yml            # 新規: 3コンテナ定義
├── scripts/
│   └── init_dynamodb.py          # 新規: テーブル自動作成スクリプト（Python）
├── .env.example                  # 更新: Docker用コメント追加
├── main.py                       # 変更なし
├── src/                          # 変更なし（ボリュームマウント対象）
│   ├── api/v1/
│   │   ├── config.py             # 変更なし（既に dynamodb_endpoint_url 対応済み）
│   │   └── infra/factory.py      # 変更なし
│   └── db/dynamo.py              # 変更なし（既に endpoint_url 対応済み）
└── pyproject.toml                # 変更なし
```

## 実装の順序

1. Dockerfile の作成
2. scripts/init_dynamodb.py の作成
3. docker-compose.yml の作成
4. .env.example の更新
5. `docker compose up` で動作確認

## セキュリティ考慮事項

- DynamoDB Local はローカル開発専用。ダミーの AWS 認証情報（`testing`）を使用
- `.env` ファイルは `.gitignore` に含め、リポジトリにコミットしない
- 本番用の認証情報は Docker 環境には一切含めない

## パフォーマンス考慮事項

- ソースコードのボリュームマウントにより、イメージ再ビルドなしでコード変更を反映
- uv の高速な依存解決により、イメージビルド時間を短縮
- DynamoDB Local はインメモリモード（デフォルト）で高速に動作

## 将来の拡張性

- 本番用 Dockerfile への拡張時は、マルチステージビルドで開発用と分離可能
- CI での Docker Compose を使った統合テストへの転用が容易
- 他の外部サービス（Redis 等）のコンテナ追加が容易な構成
