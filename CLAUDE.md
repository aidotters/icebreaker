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
  - `router/`: Router レイヤー（Use Case 経由でドメインロジックを呼び出す）
  - `domain/`: Domain レイヤー（誰にも依存しない中心層）
    - `entities/`: エンティティ（`FirstMessage`）
    - `value_objects/`: 値オブジェクト（`MessageStatus`, `Inventory`）
    - `gateways/`: Gateway インターフェース（`SourceGateway`, `LlmGateway`, `MessageRepository` ABC）
    - `use_cases/`: ユースケース（`GenerateFirstMessages`, `GetFirstMessages`）
    - `constants.py`: ドメイン定数（`SYSTEM_PROMPT`, `INVENTORY_LIMIT`, TTL定数等）
  - `services/`: Service レイヤー（LangGraphワークフロー）
    - `state.py`: グラフの状態定義（`FirstMessageState` TypedDict / `SourceState` dataclass）
    - `graph.py`: LangGraph StateGraph の構築・コンパイル
    - `llm_client.py`: JSONLレスポンスパース（`SYSTEM_PROMPT`は`domain/constants.py`に移動済み）
    - `guardrail.py`: コンテンツフィルタリング
    - `common.py`: 共通ユーティリティ
    - `constants.py`: 定数定義（`domain/constants.py`から一部re-export）
    - `nodes/`: グラフベースの処理ノード
  - `infra/`: Infrastructure レイヤー（Gateway アダプター実装）
    - `factory.py`: クライアントファクトリ + Use Case ファクトリ
    - `llm/`: LlmGateway アダプター（Ollama/Gemma3 or Gemini切替、`LLM_PROVIDER` 環境変数で制御）
    - `longterm_memory/`: SourceGateway アダプター（長期記憶）
    - `user_attributes/`: SourceGateway アダプター（ユーザー属性）
- `src/db/`: データベース層（DynamoDB）
    - `dynamo.py`: 低レベルDB操作（テーブル作成、CRUD関数）
    - `dynamo_repository.py`: `MessageRepository` アダプター実装（`DynamoMessageRepository`、Entity ↔ dict 変換）
- `tests/`: テストコード
- `docs/`: ドキュメント

### Design Patterns
- クリーンアーキテクチャ: Router → Domain ← Services/Infra/DB の依存方向（Domain が中心、誰にも依存しない）
- Gateway/Repository パターン: `domain/gateways/` で ABC 定義、`infra/` と `db/` でアダプター実装
- グラフベース処理: `services/graph.py` + `services/nodes/` でノードベースの処理フロー

### Data Flow
1. `router/` がHTTPリクエストを受信し、Factory 経由で Use Case を取得・実行
2. Use Case が在庫確認・グラフ実行・Entity 変換・保存を統括
3. `services/graph.py` がグラフベースの処理フローを実行
4. 各 `nodes/` がデータ取得・LLM呼び出し・ガードレール適用・リトライ判定などを実行
   - ガードレール通過後、有効メッセージが `RETURN_COUNT` 未満の場合は `next_round` → `make_first_messages_all` のループで再生成（最大 `MAX_RETRY_COUNT` 回）
5. `infra/` が外部サービス（LLM、長期記憶、ユーザー属性）と通信
6. `db/dynamo_repository.py` の `DynamoMessageRepository` が `FirstMessage` Entity を受け取り、`dynamo.py` 経由で DynamoDB に保存（`expire_at` → TTL 変換）。取得時に期限切れレコードをフィルタ

### Configuration
- 環境変数: `.env` (`.env.example` を参照)
- パッケージ: `pyproject.toml`
- Python バージョン: 3.13

## Testing
- テストフレームワーク: pytest
- テストディレクトリ: `tests/`
