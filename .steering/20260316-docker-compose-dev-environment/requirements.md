# 要求内容

## 概要

開発環境を Docker Compose で構築し、API・DynamoDB Local・DynamoDB Admin の3コンテナを `docker compose up` 一発で立ち上げて動作確認できるようにする。

## 背景

- DynamoDB は moto でモックしているため、実際の DynamoDB 互換環境での動作確認ができない
- 開発者がローカルで動作確認する際に、各サービスを個別に起動する手間がある
- DynamoDB のデータを GUI で確認する手段がない

## 実装対象の機能

### 1. Docker Compose 定義
- 3コンテナ（api, dynamo-local, dynamo-admin）を定義する `docker-compose.yml` を作成
- ポートマッピング: api=8000:8000, dynamo-local=8001:8000, dynamo-admin=8002:8001
- 依存関係: api → dynamo-local, dynamo-admin → dynamo-local

### 2. API用 Dockerfile
- Python 3.13 ベースの開発用 Dockerfile を作成
- uv でパッケージ管理し、ソースコードはボリュームマウントでホットリロード対応
- uvicorn `--reload` で起動

### 3. テーブル自動作成スクリプト
- api コンテナ起動時に DynamoDB Local へ `first_messages` テーブルを自動作成する `scripts/init_dynamodb.py` を作成
- 既存の `src/db/dynamo.py` の `create_table()` を呼び出す Python スクリプト
- api コンテナの entrypoint で API 起動前に実行

### 4. DynamoDB Local 接続設定
- 既存の `config.py` の `dynamodb_endpoint_url` を活用し、Docker 環境では `http://dynamo-local:8000` を向くよう `.env` で設定
- 既存の `src/db/dynamo.py` の `get_dynamodb_resource()` は既にエンドポイント URL のオーバーライドに対応済み

## 受け入れ条件

### コンテナ起動
- [x] `docker compose up` で3コンテナ（api, dynamo-local, dynamo-admin）が正常に起動する
- [x] api コンテナが dynamo-local の起動完了を待ってから起動する（depends_on で制御）

### API 動作
- [x] POST `/api/v1/first-message/messages` でメッセージが生成され DynamoDB Local に保存される
- [x] GET `/api/v1/first-message/messages` で在庫状況に応じた返却が動作する
- [x] PUT `/api/v1/first-message/messages` で status 更新が動作する

### DynamoDB
- [x] `first_messages` テーブルがコンテナ起動時に自動作成される
- [x] dynamo-admin（localhost:8002）からテーブル・データを GUI で確認できる

### 開発体験
- [x] `src/` 配下のソースコード変更時に uvicorn のホットリロードが動作する
- [x] `.env` ファイルで環境変数を管理できる

## 成功指標

- `docker compose up` から全コンテナ起動完了まで60秒以内
- API エンドポイントへのリクエストが DynamoDB Local 経由で正常にレスポンスを返す

## スコープ外

以下はこのフェーズでは実装しません:

- 本番用 Dockerfile（マルチステージビルド等）
- CI/CD パイプラインとの連携
- ヘルスチェックやログ設定の細かい調整
- テストの Docker 対応（テストは引き続き moto で実行）

## 参照ドキュメント

- `docs/ideas/20260316-docker-compose-dev-environment.md` - アイデアファイル（元ネタ）
- `.env.example` - 環境変数サンプル
