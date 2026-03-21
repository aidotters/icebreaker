# リポジトリ構造定義書 (Repository Structure Document)

## プロジェクト構造

```
FirstMessages/
├── src/                          # ソースコード
│   ├── api/v1/                   # API v1 メインコード
│   │   ├── router/               # Router レイヤー（HTTPエンドポイント）
│   │   ├── services/             # Service レイヤー（ビジネスロジック）
│   │   │   └── nodes/            # LangGraph 処理ノード
│   │   └── infra/                # Infrastructure レイヤー（外部サービス抽象）
│   │       ├── llm/             # LLMクライアント（Gemini/Ollama切替）
│   │       ├── longterm_memory/  # 長期記憶クライアント
│   │       └── user_attributes/  # ユーザー属性クライアント
│   └── db/                       # データベース層（DynamoDB操作）
├── tests/                        # テストコード
├── scripts/                      # 開発支援スクリプト
├── docs/                         # ドキュメント
│   ├── core/                     # コアドキュメント（自動生成）
│   ├── ideas/                    # アイデアファイル
│   └── ref/                      # 参考資料
├── main.py                       # エントリポイント
├── pyproject.toml                # プロジェクト設定・依存関係
├── uv.lock                       # 依存関係ロックファイル
├── Dockerfile                    # コンテナイメージ定義
├── docker-compose.yml            # ローカル開発環境定義
├── .env.example                  # 環境変数テンプレート
├── .python-version               # Python バージョン指定
├── CLAUDE.md                     # Claude Code 設定
└── README.md                     # プロジェクト説明
```

## ディレクトリ詳細

### src/api/v1/ (API v1 メインコード)

#### router/

**役割**: HTTPリクエストの受付・レスポンス返却

**配置ファイル**:
- `first_message.py`: GET /messages エンドポイント（メッセージ取得）
- `first_message_generate.py`: POST /messages エンドポイント（メッセージ生成）
- `first_message_state.py`: PUT /messages エンドポイント（ステータス更新）

**命名規則**:
- エンドポイントのリソース名に対応した snake_case
- HTTPメソッドが複数ある場合はサフィックスで区別（`_generate`, `_state`）

**依存関係**:
- 依存可能: `services/`, `db/`
- 依存禁止: `infra/` への直接アクセス

#### services/

**役割**: ビジネスロジックの実装（LangGraphワークフロー）

**配置ファイル**:
- `state.py`: グラフの状態定義（`SourceState` / `FirstMessageState` BaseModel）
- `graph.py`: LangGraph StateGraph の構築・コンパイル
- `llm_client.py`: SYSTEM_PROMPT定義とJSONLレスポンスパース
- `guardrail.py`: コンテンツフィルタリングロジック
- `common.py`: 共通ユーティリティ（UUID生成等）
- `constants.py`: 定数定義（GENERATION_COUNT, RETURN_COUNT, NG_WORDS等）

**命名規則**:
- 機能を表す snake_case
- 状態定義は `state.py`、グラフ定義は `graph.py`

**依存関係**:
- 依存可能: `infra/`（ファクトリ経由）
- 依存禁止: `router/` への依存

#### services/nodes/

**役割**: LangGraph の各ノード実装

**配置ファイル**:
- `fetch_user_attributes.py`: ユーザー属性取得ノード
- `fetch_longterm_memory.py`: 長期記憶取得ノード
- `evaluate_fetch_results.py`: データ取得結果の評価ノード
- `parse_for_prompt.py`: プロンプト構築ノード
- `make_first_messages_all.py`: LLM呼び出しによるメッセージ生成ノード
- `evaluate_llm_results.py`: LLM結果の評価ノード
- `decide_next_node.py`: 条件分岐ルーティング関数（`decide_after_llm_eval`, `decide_after_guardrails`）を提供するモジュール（グラフノードではない）
- `apply_guardrails.py`: ガードレール適用ノード
- `load_preset_first_messages.py`: プリセットメッセージ読み込みノード
- `next_round.py`: リトライ時の累積メッセージ更新・再生成ループノード
- `close_node.py`: 終了処理ノード（メタデータ付与）
- `fail_node.py`: エラー終了ノード

**命名規則**:
- ノードの処理内容を表す snake_case
- 動詞で始める（`fetch_`, `evaluate_`, `apply_`, `load_`, `make_`）

**依存関係**:
- 依存可能: `services/` 内のユーティリティ、`infra/`（ファクトリ経由）
- 依存禁止: `router/`, 他のノードへの直接依存

#### infra/

**役割**: 外部サービスとの通信抽象化

**配置ファイル**:
- `factory.py`: クライアント実装のファクトリ（モック/本番切替、LLMプロバイダ切替）

各サブディレクトリは以下のファイル構成:
- `longterm_memory/`, `user_attributes/`: `*_client_interface.py`（ABC定義）/ `*_client_impl.py`（本番実装）/ `*_client_mock.py`（モック実装）
- `llm/`: `llm_client_interface.py`（ABC定義）/ `llm_client_gemini.py`（Gemini実装）/ `llm_client_ollama.py`（Ollama実装）

**命名規則**:
- サービス名のディレクトリ: snake_case
- ファイル: `{サービス名}_client_{種別}.py`（種別: `interface`, `impl`, `mock`）

**依存関係**:
- 依存可能: 外部API、SDK
- 依存禁止: `router/`, `services/`

#### 共通ファイル

- `main.py`: FastAPI アプリケーション初期化・ルーター登録・ログ初期化
- `config.py`: `Settings` クラス（pydantic-settings による環境変数読み込み、`LOG_LEVEL`/`LOG_FORMAT` を含む）
- `logging_config.py`: structlog 初期化設定（`setup_logging()`）
- `dependencies.py`: FastAPI 依存性注入（`validate_acid`）
- `first_messages.py`: グラフ実行ラッパー（`make_first_message_json`）

### src/db/ (データベース層)

**役割**: DynamoDB との CRUD 操作

**配置ファイル**:
- `dynamo.py`: テーブル作成、メッセージ保存・取得・更新・在庫カウント

**依存関係**:
- 依存可能: boto3 (AWS SDK)
- 依存禁止: `api/` 層への依存

### tests/ (テストディレクトリ)

**役割**: pytest ベースのテスト

**構造**:
```
tests/
├── conftest.py              # 共通フィクスチャ（AWS認証情報、DynamoDBモック）
├── test_graph.py            # ノード・グラフ統合テスト
├── test_api.py              # APIエンドポイントテスト
├── test_dynamo.py           # DynamoDB操作テスト
├── test_init_dynamodb.py    # DynamoDB初期化テスト
├── test_llm_client.py       # LLMクライアント・ファクトリテスト
├── test_next_round_retry.py # リトライフロー統合テスト
└── test_logging_config.py   # ログ設定テスト（setup_logging、Config設定値）
```

**命名規則**:
- パターン: `test_{テスト対象}.py`
- テスト関数: `test_{対象}_{条件}_{期待結果}` または日本語docstring

### scripts/ (スクリプトディレクトリ)

**配置ファイル**:
- `init_dynamodb.py`: DynamoDB Local テーブル初期化（リトライ付き接続待機）

### docs/ (ドキュメントディレクトリ)

**配置ドキュメント**:
- `core/architecture.md`: アーキテクチャ設計書
- `core/functional-design.md`: 機能設計書
- `core/repository-structure.md`: リポジトリ構造定義書（本ドキュメント）
- `core/development-guidelines.md`: 開発ガイドライン
- `core/glossary.md`: 用語集
- `ideas/`: アイデアファイル（日付-タスク名 形式）
- `ref/`: 参考資料

## ファイル配置規則

### ソースファイル

| ファイル種別 | 配置先 | 命名規則 | 例 |
|------------|--------|---------|-----|
| エンドポイント | `src/api/v1/router/` | `{リソース名}.py` | `first_message.py` |
| グラフノード | `src/api/v1/services/nodes/` | `{動詞}_{対象}.py` | `fetch_user_attributes.py` |
| インターフェース | `src/api/v1/infra/{サービス}/` | `{サービス}_client_interface.py` | `longterm_memory_client_interface.py` |
| 実装 | `src/api/v1/infra/{サービス}/` | `{サービス}_client_impl.py` | `longterm_memory_client_impl.py` |
| モック | `src/api/v1/infra/{サービス}/` | `{サービス}_client_mock.py` | `longterm_memory_client_mock.py` |
| DB操作 | `src/db/` | `{DB名}.py` | `dynamo.py` |

### テストファイル

| テスト種別 | 配置先 | 命名規則 | 例 |
|-----------|--------|---------|-----|
| ノード・グラフテスト | `tests/` | `test_graph.py` | `test_graph.py` |
| APIテスト | `tests/` | `test_api.py` | `test_api.py` |
| DBテスト | `tests/` | `test_dynamo.py` | `test_dynamo.py` |

### 設定ファイル

| ファイル種別 | 配置先 | 命名規則 |
|------------|--------|---------|
| 環境設定 | `src/api/v1/` | `config.py` |
| 環境変数テンプレート | プロジェクトルート | `.env.example` |
| ツール設定 | プロジェクトルート | `pyproject.toml` |

## 命名規則

### ディレクトリ名

- **レイヤーディレクトリ**: snake_case
  - 例: `router/`, `services/`, `infra/`
- **サービスディレクトリ**: snake_case
  - 例: `longterm_memory/`, `user_attributes/`

### ファイル名

- **モジュールファイル**: snake_case
  - 例: `llm_client.py`, `guardrail.py`
- **ノードファイル**: 動詞_対象 の snake_case
  - 例: `fetch_user_attributes.py`, `apply_guardrails.py`
- **定数ファイル**: `constants.py`

## 依存関係のルール

### レイヤー間の依存

```
Router レイヤー
    ↓ (OK)
Service レイヤー
    ↓ (OK)
Infrastructure レイヤー
    ↓ (OK)
外部サービス / DB
```

**禁止される依存**:
- Infrastructure → Service (禁止)
- Infrastructure → Router (禁止)
- Service → Router (禁止)
- DB → API層 (禁止)

### インターフェース分離

- ノードは infra の具象クラスを直接使用しない
- ファクトリ関数 (`factory.py`) 経由でクライアントを取得
- インターフェース型に対してプログラミング

## スケーリング戦略

### 機能の追加

1. **新しいノード追加**: `services/nodes/` に新ファイルを作成し、`graph.py` にノード・エッジを追加
2. **新しい外部サービス追加**: `infra/` にサブディレクトリを作成し、interface/impl/mock の3ファイルを配置
3. **新しいエンドポイント追加**: `router/` に新ファイルを作成し、`main.py` にルーター登録
4. **APIバージョン追加**: `src/api/v2/` を新設

### ファイルサイズの管理

**ファイル分割の目安**:
- 1ファイル: 300行以下を推奨
- ノードは1ファイル1ノードの原則

## 除外設定

### .gitignore

プロジェクトで除外すべきファイル:
- `.venv/`
- `__pycache__/`
- `*.pyc`
- `.env`
- `.steering/`
- `*.log`
- `.DS_Store`
- `.pytest_cache/`
- `.mypy_cache/`
- `.ruff_cache/`
- `.coverage`
