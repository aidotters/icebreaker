# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

FirstMessages はクリーンアーキテクチャを適用した Python API プロジェクトです。ユーザー向けのファーストメッセージ生成機能を提供します。

## Commands

### Running Tests
```bash
# Run all tests
uv run pytest

# Run specific test file
uv run pytest tests/test_example.py

# Run tests with verbose output
uv run pytest -v
```

### Linting/Formatting
```bash
uv run ruff check .
uv run ruff format .
uv run mypy .
```

## Architecture

### Key Directories
- `src/api/v1/`: API v1 のソースコード
  - `logging_config.py`: structlog 初期化設定（`LOG_LEVEL`/`LOG_FORMAT` 環境変数で制御）
  - `router/`: ルーティング層
  - `services/`: ビジネスロジック層
    - `state.py`: グラフの状態定義（`SourceState` / `FirstMessageState` BaseModel）
    - `graph.py`: LangGraph StateGraph の構築・コンパイル
    - `llm_client.py`: SYSTEM_PROMPT定義・JSONLレスポンスパース（LLM呼び出しは`infra/llm/`に移行済み）
    - `guardrail.py`: コンテンツフィルタリング
    - `common.py`: 共通ユーティリティ
    - `constants.py`: 定数定義
    - `nodes/`: グラフベースの処理ノード
  - `infra/`: インフラストラクチャ層（外部クライアント）
    - `llm/`: LLMクライアント（Ollama/Gemma3 or Gemini切替、`LLM_PROVIDER` 環境変数で制御、デフォルト: `ollama`）
    - `longterm_memory/`: 長期記憶クライアント
    - `user_attributes/`: ユーザー属性クライアント
- `src/db/`: データベース層（DynamoDB）
- `tests/`: テストコード
- `docs/`: ドキュメント

### Design Patterns
- クリーンアーキテクチャ: router → services → infra の依存方向
- インターフェース分離: `*_interface.py` でインターフェース定義、`*_impl.py` で実装、`*_mock.py` でモック
- グラフベース処理: `services/graph.py` + `services/nodes/` でノードベースの処理フロー

### Data Flow
1. `router/` がHTTPリクエストを受信
2. `services/graph.py` がグラフベースの処理フローを実行
3. 各 `nodes/` がデータ取得・LLM呼び出し・ガードレール適用・リトライ判定などを実行
   - ガードレール通過後、有効メッセージが `RETURN_COUNT` 未満の場合は `next_round` → `make_first_messages_all` のループで再生成（最大 `MAX_RETRY_COUNT` 回）
4. `infra/` が外部サービス（LLM、長期記憶、ユーザー属性）と通信
5. `db/dynamo.py` がメッセージ保存時にTTL・expire_atを付与し、取得時に期限切れレコードをフィルタ

### Configuration
- 環境変数: `.env` (`.env.example` を参照)
- パッケージ: `pyproject.toml`
- Python バージョン: 3.13

## Testing
- テストフレームワーク: pytest
- テストディレクトリ: `tests/`
