# Docker Compose 開発環境構築

> 作成日: 2026-03-16
> ステータス: implemented
> 実装日: 2026-03-16
> ステアリングディレクトリ: .steering/20260316-docker-compose-dev-environment/

## 概要

開発環境を Docker Compose で構築し、API・DynamoDB Local・DynamoDB Admin の3コンテナを同時に立ち上げて動作確認できるようにする。

## 背景

### 現状の課題

- DynamoDB は moto でモックしているため、実際の DynamoDB 互換環境での動作確認ができない
- 開発者がローカルで動作確認する際に、各サービスを個別に起動する手間がある
- DynamoDB のデータを GUI で確認する手段がない

### 解決したいこと

- `docker compose up` 一発で開発環境が立ち上がる状態にする
- DynamoDB Local に接続して実際の DynamoDB 互換環境で動作確認できるようにする
- DynamoDB Admin でテーブル・データを GUI で確認できるようにする

## 解決策

### アプローチ

Docker Compose で以下の3コンテナを定義し、同一ネットワーク上で連携させる。

| コンテナ | イメージ | ポート | 役割 |
|---------|---------|--------|------|
| api | カスタム（Dockerfile） | 8000 | FastAPI アプリケーション |
| dynamo-local | amazon/dynamodb-local | 8001 | DynamoDB 互換ローカルDB |
| dynamo-admin | aaronshaf/dynamodb-admin | 8002 | DynamoDB GUI 管理ツール |

### 設計方針

1. **既存の切替機構を活用**: `config.py` + `factory.py` の環境変数切替をそのまま使い、Docker環境では実装クライアント（`*_impl.py`）が DynamoDB Local のエンドポイントを向く
2. **テーブル自動作成**: コンテナ起動時に `first_messages` テーブルを自動作成するスクリプトを用意
3. **ホットリロード対応**: ソースコードをボリュームマウントし、uvicorn の `--reload` で変更を即時反映

## 実装する機能

### 機能1: Docker Compose 定義

3コンテナ（api, dynamo-local, dynamo-admin）の `docker-compose.yml` を作成。

**ポートマッピング:**
- api: `8000:8000`
- dynamo-local: `8001:8000`
- dynamo-admin: `8002:8001`

**依存関係:**
- api → dynamo-local（depends_on）
- dynamo-admin → dynamo-local（depends_on）

### 機能2: API用 Dockerfile

開発用 Dockerfile を作成。

- ベースイメージ: Python 3.13 系
- パッケージ管理: uv
- ソースコードはボリュームマウント（ホットリロード用）
- uvicorn `--reload` で起動

### 機能3: テーブル自動作成スクリプト

コンテナ起動時に DynamoDB Local に `first_messages` テーブルを作成する初期化スクリプト。

**テーブル定義:**
- テーブル名: `first_messages`
- PK: `acid` (String)
- SK: `message_id` (String)

### 機能4: DynamoDB Local 接続設定

既存の `config.py` に DynamoDB Local のエンドポイント設定を追加し、Docker 環境では `dynamo-local:8000` を向くようにする。

## 受け入れ条件

### コンテナ起動
- [ ] `docker compose up` で3コンテナが正常に起動する
- [ ] api コンテナが dynamo-local の起動を待ってから起動する

### API 動作
- [ ] POST `/api/v1/first-message/messages` でメッセージが生成され DynamoDB Local に保存される
- [ ] GET `/api/v1/first-message/messages` で在庫状況に応じた返却が動作する
- [ ] PUT `/api/v1/first-message/messages` で status 更新が動作する

### DynamoDB
- [ ] `first_messages` テーブルがコンテナ起動時に自動作成される
- [ ] dynamo-admin（localhost:8002）からテーブル・データを GUI で確認できる

### 開発体験
- [ ] ソースコード変更時にホットリロードが動作する
- [ ] `.env` ファイルで環境変数を管理できる

## スコープ外

### 今回対象外
- 本番用 Dockerfile（マルチステージビルド等）
- CI/CD パイプラインとの連携
- ヘルスチェックやログ設定の細かい調整
- テストの Docker 対応（テストは引き続き moto で実行）

### 将来対応予定
- 本番デプロイ用の Docker 構成
- CI での Docker Compose を使った統合テスト

## 技術的考慮事項

### 追加ファイル

```
project/
├── Dockerfile              # API用（開発用）
├── docker-compose.yml      # 3コンテナ定義
├── scripts/
│   └── init_dynamodb.py    # テーブル自動作成スクリプト（Python）
└── .env.example            # 環境変数サンプル（更新）
```

### 既存コードとの関係

- `src/api/v1/config.py`: DynamoDB エンドポイント設定の追加
- `src/api/v1/infra/factory.py`: 既存の切替機構をそのまま活用
- `src/db/dynamo.py`: エンドポイント URL を設定可能にする
- `.env.example`: Docker 用の環境変数を追記

### 依存コンポーネント

| コンポーネント | 用途 |
|--------------|------|
| amazon/dynamodb-local | DynamoDB 互換ローカルDB |
| aaronshaf/dynamodb-admin | DynamoDB GUI 管理ツール |
| Docker / Docker Compose | コンテナオーケストレーション |

### リスクと対策

| リスク | 影響度 | 対策 |
|-------|--------|------|
| DynamoDB Local と本番 DynamoDB の挙動差異 | 低 | 基本的な CRUD では差異はほぼないため、現時点では許容 |
| コンテナ起動順序の問題 | 中 | depends_on + テーブル作成スクリプトでのリトライ処理 |

## 更新履歴

- 2026-03-16: 初版作成（ブレインストーミングセッション）
