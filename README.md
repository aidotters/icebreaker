# FirstMessages

マッチングアプリ向けファーストメッセージ生成 API。クリーンアーキテクチャを適用し、Domain レイヤー（Entity, Value Object, Use Case, Gateway IF）を中心とした依存方向の統一を実現。

## セットアップ

### 前提条件

- Python 3.13+
- [uv](https://docs.astral.sh/uv/)

### インストール

```bash
uv sync
```

### 環境変数

`.env.example` をコピーして `.env` を作成し、値を設定してください。

```bash
cp .env.example .env
```

| 変数名 | 説明 | デフォルト |
|--------|------|-----------|
| `LLM_PROVIDER` | LLMプロバイダ (`ollama` / `gemini`) | `ollama` |
| `OLLAMA_BASE_URL` | Ollama 接続先URL | `http://localhost:11434` |
| `OLLAMA_MODEL` | Ollama で使用するモデル名 | `gemma3` |
| `GOOGLE_API_KEY` | Gemini API キー（`LLM_PROVIDER=gemini` 時に必須） | （空） |
| `USE_MOCK_LONGTERM_MEMORY` | 長期記憶モック使用 | `true` |
| `USE_MOCK_USER_ATTRIBUTES` | ユーザー属性モック使用 | `true` |
| `AWS_DEFAULT_REGION` | AWS リージョン | `ap-northeast-1` |
| `AWS_ACCESS_KEY_ID` | AWS アクセスキーID | `testing` |
| `AWS_SECRET_ACCESS_KEY` | AWS シークレットアクセスキー | `testing` |
| `DYNAMODB_TABLE_NAME` | DynamoDB テーブル名 | `first_messages` |
| `DYNAMODB_ENDPOINT_URL` | DynamoDB エンドポイントURL | （空欄で AWS 実サービス） |
| `LOG_LEVEL` | ログレベル (`DEBUG` / `INFO` / `WARNING` / `ERROR`) | `DEBUG` |
| `LOG_FORMAT` | ログ出力形式 (`console` / `json`) | `console` |

## 実行

```bash
uv run python main.py
```

サーバーが `http://localhost:8000` で起動します。

## API エンドポイント

### POST `/api/v1/first-message/messages`

5件のファーストメッセージを生成し DynamoDB に保存します。

- Header: `X-Account-Id: {acid}`

```bash
curl -X POST http://localhost:8000/api/v1/first-message/messages \
  -H "X-Account-Id: testuser001"
```

### GET `/api/v1/first-message/messages`

在庫から最大3件のメッセージを返却します。在庫不足時は自動生成します。

- Header: `X-Account-Id: {acid}`

```bash
curl -X GET http://localhost:8000/api/v1/first-message/messages \
  -H "X-Account-Id: testuser001"
```

### PUT `/api/v1/first-message/messages`

メッセージのステータスを更新します（1:表示中 → 2:選択済み）。

- Header: `X-Account-Id: {acid}`

```bash
curl -X PUT http://localhost:8000/api/v1/first-message/messages \
  -H "X-Account-Id: testuser001" \
  -H "Content-Type: application/json" \
  -d '{"message_id": "9d8a76af-44f0-43c4-93ed-dc03f5d839fe"}'
```

## Docker 開発環境

Docker Compose を使って API・DynamoDB Local・DynamoDB Admin を一括起動できます。

### 前提条件

- Docker / Docker Compose

### 起動

```bash
cp .env.example .env
docker compose up
```

| サービス | URL |
|----------|-----|
| API | http://localhost:8000 |
| DynamoDB Local | http://localhost:8001 |
| DynamoDB Admin (GUI) | http://localhost:8002 |

- `first_messages` テーブルは起動時に自動作成されます
- `src/` 配下のコード変更は uvicorn のホットリロードで自動反映されます

### 停止

```bash
docker compose down
```

## テスト

```bash
uv run pytest tests/ -v
```

## リント・型チェック

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src/
```
