# 設計書

## アーキテクチャ概要

既存のクリーンアーキテクチャ（router → services → infra → db）の各レイヤーに structlog ベースの構造化ログを横断的に導入する。ログ設定モジュールを `src/api/v1/logging_config.py` に集約し、アプリ起動時に1回だけ初期化する。

```
┌─────────────────────────────────────────────────┐
│  logging_config.py  (structlog 初期化・設定)       │
│  config.py          (LOG_LEVEL, LOG_FORMAT 定義)  │
└─────────────────────────────────────────────────┘
        ↓ 初期化時に1回呼び出し
┌─────────────────────────────────────────────────┐
│  Router レイヤー                                   │
│  - acid を structlog.bind() でバインド              │
│  - リクエスト受信/レスポンス返却をログ出力           │
├─────────────────────────────────────────────────┤
│  Service レイヤー (nodes/)                         │
│  - 各ノードで開始/完了/elapsed_ms をログ出力        │
│  - バインド済み acid が自動伝播                     │
├─────────────────────────────────────────────────┤
│  Infrastructure レイヤー (infra/)                  │
│  - LLM/longterm_memory/user_attributes 通信ログ   │
│  - elapsed_ms, provider, 件数をログ出力            │
├─────────────────────────────────────────────────┤
│  Data レイヤー (db/)                               │
│  - DynamoDB操作ログ（保存/取得/更新/フィルタ）      │
│  - elapsed_ms, acid, 件数をログ出力                │
└─────────────────────────────────────────────────┘
```

## コンポーネント設計

### 1. ログ設定モジュール (`src/api/v1/logging_config.py`)

**責務**:
- structlog の Processor パイプラインを構成する
- `LOG_FORMAT` に応じて出力レンダラーを切り替える
- アプリ起動時に1回だけ `setup_logging()` を呼び出す

**実装の要点**:
- `LOG_FORMAT=console`: `structlog.dev.ConsoleRenderer()` でカラー付き出力
- `LOG_FORMAT=json`: `structlog.processors.JSONRenderer()` でJSON出力
- 共通 Processor: `add_log_level`, `TimeStamper(fmt="iso")`, `StackInfoRenderer`, `format_exc_info`
- 標準 logging との統合: `structlog.stdlib.ProcessorFormatter` で既存の logging 出力も structlog 経由に統一

```python
import structlog
from src.api.v1.config import settings

def setup_logging() -> None:
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if settings.log_format == "json":
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            renderer,
        ],
        logger_factory=structlog.PrintLoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
```

### 2. 設定拡張 (`src/api/v1/config.py`)

**責務**:
- `LOG_LEVEL` と `LOG_FORMAT` の環境変数を Settings クラスに追加

**実装の要点**:
- `log_level: str = "DEBUG"` を追加
- `log_format: str = "console"` を追加（`"console"` or `"json"`）

### 3. acid コンテキストバインド (router層)

**責務**:
- リクエスト処理の冒頭で `structlog.contextvars.bind_contextvars(acid=acid)` を呼び出す
- 以降のログに acid が自動付与される

**実装の要点**:
- `structlog.contextvars` を使用（スレッドセーフ、asyncio対応）
- リクエスト完了時に `structlog.contextvars.clear_contextvars()` を呼び出す
- router の各エンドポイント関数の冒頭で bind する

### 4. 各レイヤーのログ出力パターン

**ノード共通パターン**:
```python
import time
import structlog

logger = structlog.get_logger()

def some_node(state: FirstMessageState) -> dict:
    log = logger.bind(node="some_node")
    log.info("node_started")
    start = time.perf_counter()
    try:
        # 処理
        result = ...
        elapsed_ms = round((time.perf_counter() - start) * 1000)
        log.info("node_completed", elapsed_ms=elapsed_ms)
        return result
    except Exception as e:
        log.error("node_failed", exception=str(e))
        raise
```

**infra共通パターン**:
```python
import time
import structlog

logger = structlog.get_logger()

def call_external_service():
    start = time.perf_counter()
    # 外部呼び出し
    result = ...
    elapsed_ms = round((time.perf_counter() - start) * 1000)
    logger.info("service_response", elapsed_ms=elapsed_ms, count=len(result))
    return result
```

## データフロー

### リクエスト処理時のログフロー

```
1. Router: bind_contextvars(acid=acid) → log.info("request_received")
2. Node: fetch_user_attributes → log.info("node_started") → infra呼び出し → log.info("node_completed", elapsed_ms=45)
3. Node: fetch_longterm_memory → 同上
4. Node: evaluate_fetch_results → 同上 (+ warning if defaults used)
5. Node: parse_for_prompt → 同上
6. Node: make_first_messages_all → infra(LLM)呼び出し → log.info("llm_response", elapsed_ms=3200)
7. Node: evaluate_llm_results → 同上
8. Node: apply_guardrails → 同上 (+ log removed count)
9. Node: close_node / next_round / fail_node → 同上
10. DB: dynamo操作 → log.info("dynamo_put_messages", count=3, elapsed_ms=50)
11. Router: log.info("request_completed", status_code=200, elapsed_ms=4500) → clear_contextvars()
```

## エラーハンドリング戦略

### エラーハンドリングパターン

ログ導入はロジック変更なし。既存のエラーハンドリング（デフォルト値フォールバック、プリセットフォールバック等）はそのまま維持し、各 except ブロックに構造化ログを追加する。

- ログ出力自体の失敗がアプリケーション処理を妨げないよう、ログはあくまで副作用として扱う
- structlog の設定に失敗した場合は標準 logging にフォールバック（structlog のデフォルト動作）

## テスト戦略

### ユニットテスト
- `logging_config.py`: `setup_logging()` が例外なく完了すること
- `config.py`: `LOG_LEVEL`, `LOG_FORMAT` のデフォルト値が正しいこと

### 統合テスト
- 既存テストが全件パスすること（ログ追加による副作用がないことの確認）

### 手動検証
- `LOG_FORMAT=console` で起動し、カラー付きログが出力されることを目視確認
- `LOG_FORMAT=json` で起動し、全ログ行が有効なJSONであることを確認

## 依存ライブラリ

```toml
# pyproject.toml
[project]
dependencies = [
    "structlog>=24.1.0",
]
```

## ディレクトリ構造

```
src/api/v1/
├── logging_config.py       # 新規: structlog 設定・初期化
├── config.py               # 変更: LOG_LEVEL, LOG_FORMAT 追加
├── router/
│   ├── first_message.py            # 変更: structlog 移行 + acid bind + elapsed_ms
│   ├── first_message_generate.py   # 変更: structlog 移行 + acid bind + elapsed_ms
│   └── first_message_state.py      # 変更: structlog 移行 + acid bind + elapsed_ms
├── services/
│   ├── llm_client.py               # 変更: structlog 移行
│   ├── nodes/
│   │   ├── fetch_user_attributes.py      # 変更: structlog 移行 + elapsed_ms
│   │   ├── fetch_longterm_memory.py      # 変更: structlog 移行 + elapsed_ms
│   │   ├── evaluate_fetch_results.py     # 変更: structlog 移行
│   │   ├── parse_for_prompt.py           # 変更: ログ追加（プロンプト文字数）
│   │   ├── make_first_messages_all.py    # 変更: structlog 移行 + elapsed_ms
│   │   ├── evaluate_llm_results.py       # 変更: structlog 移行
│   │   ├── apply_guardrails.py           # 変更: structlog 移行
│   │   ├── next_round.py                 # 変更: structlog 移行
│   │   ├── close_node.py                 # 変更: structlog 移行
│   │   ├── fail_node.py                  # 変更: structlog 移行
│   │   ├── load_preset_first_messages.py # 変更: ログ追加
│   │   └── decide_next_node.py           # 変更: ログ追加（分岐先）
│   └── ...
├── infra/
│   ├── llm/
│   │   ├── llm_client_gemini.py    # 変更: ログ追加 + elapsed_ms
│   │   └── llm_client_ollama.py    # 変更: ログ追加 + elapsed_ms
│   ├── longterm_memory/
│   │   ├── longterm_memory_client_impl.py  # 変更: ログ追加 + elapsed_ms
│   │   └── longterm_memory_client_mock.py  # 変更: ログ追加
│   └── user_attributes/
│       ├── user_attributes_client_impl.py  # 変更: ログ追加 + elapsed_ms
│       └── user_attributes_client_mock.py  # 変更: ログ追加
└── first_messages.py               # 変更: structlog 移行

src/db/
└── dynamo.py                       # 変更: structlog 移行 + elapsed_ms

main.py                             # 変更: setup_logging() 呼び出し追加
.env.example                        # 変更: LOG_LEVEL, LOG_FORMAT 追記
```

## 実装の順序

1. structlog を依存に追加（`pyproject.toml` + `uv sync`）
2. `config.py` に `LOG_LEVEL`, `LOG_FORMAT` を追加
3. `logging_config.py` を作成し、`setup_logging()` を実装
4. `main.py` で `setup_logging()` を呼び出す
5. 既存15ファイルの `logging` → `structlog` 移行（機能変更なし）
6. router層に acid バインドと elapsed_ms 計測を追加
7. nodes層に elapsed_ms 計測と固有ログを追加
8. infra層にログと elapsed_ms 計測を追加
9. db層にログと elapsed_ms 計測を追加
10. `.env.example` を更新
11. 既存テストの実行と確認

## セキュリティ考慮事項

- debug レベルのログにリクエスト/レスポンスボディを含めるが、パスワード・トークン等の機密情報は含めない
- 本番では `LOG_LEVEL=INFO` に設定し、debug ログを抑制する
- `GOOGLE_API_KEY` 等の環境変数値はログに出力しない

## パフォーマンス考慮事項

- structlog の Processor パイプラインのオーバーヘッドは 1リクエストあたり数マイクロ秒で無視できる
- `time.perf_counter()` による elapsed_ms 計測のオーバーヘッドも無視できる
- 本番では `LOG_LEVEL=INFO` で debug ログを抑制し、出力量を制御する

## 将来の拡張性

- structlog の Processor パイプラインに新しい Processor を追加することで、外部ログ基盤への送信やトレーシングとの統合が容易
- `logging_config.py` に Processor を追加するだけで対応可能
