# 設計書

## アーキテクチャ概要

元プロジェクトの「リファクタリング前」の構造を再現する。router にビジネスロジックが密結合した状態をそのまま実装する。

```
HTTP Request
  → router/first_message.py (GET/PUT + ビジネスロジック)
  → router/first_message_generate.py (POST + ビジネスロジック)
    → first_messages.py (グラフ実行 + JSON 生成)
      → services/graph.py (LangGraph StateGraph)
        → services/nodes/* (各処理ノード)
          → infra/* (外部サービスクライアント)
    → db/dynamo.py (DynamoDB CRUD)
```

## コンポーネント設計

### 1. main.py - FastAPI エントリポイント

**責務**:
- FastAPI アプリケーションの初期化
- ルーターの登録

**実装の要点**:
- `APIRouter` を `include_router` で登録
- プレフィックス `/api/v1/first-message`

### 2. config.py - 設定管理

**責務**:
- 環境変数からの設定読み込み
- mock 切替フラグの管理

**実装の要点**:
- `pydantic-settings` の `BaseSettings` を使用
- `USE_MOCK_LONGTERM_MEMORY`, `USE_MOCK_USER_ATTRIBUTES` フラグ
- `GOOGLE_API_KEY` の管理

### 3. dependencies.py - バリデーション

**責務**:
- acid パラメータのバリデーション

**実装の要点**:
- FastAPI の `Depends` で利用
- 英数字チェック、桁数チェック

### 4. router/first_message.py - GET/PUT ルーター

**責務**:
- GET: 在庫状況に応じたメッセージ返却ロジック
- PUT: ステータス更新

**実装の要点**:
- ビジネスロジック（在庫判定、BackgroundTasks による裏生成）が router に直接実装される（リファクタリング前の状態を再現）
- GET の在庫判定: 合計3件未満 → 生成＋返却、リアルタイム/非リアルタイムそれぞれ6件以内 → 返却＋裏生成、両方とも6件超 → 返却のみ
- 生成後の保存時、リアルタイム/非リアルタイムそれぞれ在庫上限6件を超える分は保存しない

### 5. router/first_message_generate.py - POST ルーター

**責務**:
- POST: メッセージ生成リクエストの受付

**実装の要点**:
- リアルタイム/非リアルタイムの在庫チェック（各6件超で生成スキップ）
- `first_messages.make_first_message_json()` を呼び出し
- 保存時にリアルタイム/非リアルタイムそれぞれ在庫上限6件を超える分は保存しない

### 6. router/first_message_state.py - PUT ルーター

**責務**:
- PUT: メッセージステータス更新リクエストの受付

**実装の要点**:
- `UpdateStatusRequest`（Pydantic BaseModel）で `acid` と `message_id` を受け取る
- `acid` の英数字バリデーション（`field_validator`）
- DynamoDB で status=1 のメッセージを検索し、存在すれば status を 2 に更新

### 6b. services/state.py - LangGraph 状態定義

**責務**:
- LangGraph で使用する State（TypedDict）の定義

**実装の要点**:
- `acid`, `user_attributes`, `longterm_memory`, `prompt`, `messages`, `error`, `is_success` 等のフィールド

### 7. first_messages.py - グラフ実行

**責務**:
- LangGraph グラフの実行と結果の JSON 変換

**実装の要点**:
- `make_first_message_json()` 関数
- graph.py から構築したグラフを実行

### 8. services/graph.py - LangGraph StateGraph 構築

**責務**:
- StateGraph の構築（ノード追加、エッジ定義）

**実装の要点**:
- 並列実行: fetch_user_attributes, fetch_longterm_memory
- 条件分岐: evaluate_llm_results → success/failure
- 終了ノード: close_node, fail_node

### 9. services/nodes/* - 各処理ノード

**責務と実装**:

| ノード | 責務 |
|--------|------|
| fetch_longterm_memory.py | infra 経由で長期記憶を取得 |
| fetch_user_attributes.py | infra 経由でユーザー属性を取得 |
| evaluate_fetch_results.py | 取得結果の検証 |
| parse_for_prompt.py | LLM プロンプトの構築 |
| make_first_messages_all.py | Gemini 2.5 Flash でメッセージ生成 |
| evaluate_llm_results.py | LLM 出力の検証（JSONL パース） |
| load_preset_first_messages.py | フォールバック用プリセットメッセージ |
| apply_guardrails.py | 簡易ルールベースのガードレール |
| close_node.py | DynamoDB への保存 |
| fail_node.py | エラーハンドリング |
| decide_next_node.py | 条件分岐ロジック |
| next_round.py | 次ラウンドの処理 |

### 10. services/llm_client.py - LLM クライアント

**責務**:
- Gemini 2.5 Flash API の呼び出し

**実装の要点**:
- `google-genai` SDK を使用
- JSONL 形式で5件のメッセージを生成するプロンプト

### 11. services/guardrail.py - ガードレール

**責務**:
- 生成メッセージの簡易チェック

**実装の要点**:
- ルールベース（100文字以内の文字数制限、NGワードリストによるチェック）

### 12. infra/factory.py - クライアントファクトリ

**責務**:
- config の設定に基づいて mock または実装クライアントを返却

**実装の要点**:
- `get_longterm_memory_client()`, `get_user_attributes_client()` 関数
- 環境変数で切替

### 13. infra/longterm_memory/ - 長期記憶クライアント

**責務**:
- 長期記憶サービスとの通信

**実装の要点**:
- `*_interface.py`: ABC で `get_memory(acid: str)` を定義
- `*_impl.py`: 実 API 呼び出し（スタブ）
- `*_mock.py`: モックデータ返却

### 14. infra/user_attributes/ - ユーザー属性クライアント

**責務**:
- ユーザー属性サービスとの通信

**実装の要点**:
- `*_interface.py`: ABC で `get_attributes(acid: str)` を定義
- `*_impl.py`: 実 API 呼び出し（スタブ）
- `*_mock.py`: モックデータ返却

### 15. db/dynamo.py - DynamoDB CRUD

**責務**:
- first_messages テーブルの CRUD 操作

**実装の要点**:
- boto3 を使用
- moto でテスト時にモック
- PK: acid, SK: message_id

## データフロー

### POST メッセージ生成
```
1. POST /api/v1/first-message/messages {"acid": "xxx"}
2. dependencies.py で acid バリデーション
3. router/first_message_generate.py で在庫チェック（DynamoDB 照会）
4. 在庫が各カテゴリ6件以下 → first_messages.make_first_message_json() 実行
5. services/graph.py の StateGraph を実行
6. [並列] fetch_user_attributes + fetch_longterm_memory
7. evaluate_fetch_results → parse_for_prompt
8. make_first_messages_all（Gemini 2.5 Flash で JSONL 生成）
9. evaluate_llm_results → 成功: apply_guardrails / 失敗: load_preset
10. close_node → DynamoDB に保存（リアルタイム/非リアルタイムそれぞれ在庫上限6件を超えない範囲）
11. JSON レスポンス返却
```

### GET メッセージ取得
```
1. GET /api/v1/first-message/messages?acid=xxx
2. dependencies.py で acid バリデーション
3. router/first_message.py で DynamoDB から在庫照会
4. 在庫 < 3件 → 生成実行 → 結果から3件返却
5. 在庫 3〜6件 → 在庫から3件返却 + BackgroundTasks で裏生成
6. 在庫 > 6件 → 在庫から3件返却のみ
```

### PUT ステータス更新
```
1. PUT /api/v1/first-message/messages {"acid": "xxx", "message_id": "yyy"}
2. dependencies.py で acid バリデーション
3. router/first_message.py で DynamoDB の status を 1→2 に更新
```

## エラーハンドリング戦略

### エラーハンドリングパターン

- LLM 呼び出し失敗: evaluate_llm_results → load_preset_first_messages にフォールバック
- infra 通信失敗: evaluate_fetch_results でデフォルト値を使用
- DynamoDB 操作失敗: fail_node でエラーログ出力、HTTPException 返却
- acid バリデーション失敗: dependencies.py で 422 Unprocessable Entity 返却

## テスト戦略

### ユニットテスト
- 各ノードの入出力テスト
- guardrail のルールテスト
- DynamoDB CRUD テスト（moto 使用）

### 統合テスト
- LangGraph ワークフロー全体の実行テスト
- API エンドポイントのテスト（TestClient 使用）

## 依存ライブラリ

```toml
# pyproject.toml
[project]
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn>=0.34.0",
    "langgraph>=0.3.0",
    "google-genai>=1.0.0",
    "boto3>=1.35.0",
    "pydantic-settings>=2.7.0",
    "moto[dynamodb]>=5.0.0",
    "python-dotenv>=1.0.0",
]
```

## ディレクトリ構造

```
src/
├── api/v1/
│   ├── main.py
│   ├── first_messages.py
│   ├── config.py
│   ├── dependencies.py
│   ├── router/
│   │   ├── first_message.py
│   │   ├── first_message_generate.py
│   │   └── first_message_state.py
│   ├── infra/
│   │   ├── factory.py
│   │   ├── longterm_memory/
│   │   │   ├── longterm_memory_client_interface.py
│   │   │   ├── longterm_memory_client_impl.py
│   │   │   └── longterm_memory_client_mock.py
│   │   └── user_attributes/
│   │       ├── user_attributes_client_interface.py
│   │       ├── user_attributes_client_impl.py
│   │       └── user_attributes_client_mock.py
│   └── services/
│       ├── state.py
│       ├── graph.py
│       ├── llm_client.py
│       ├── guardrail.py
│       ├── common.py
│       ├── constants.py
│       └── nodes/
│           ├── fetch_longterm_memory.py
│           ├── fetch_user_attributes.py
│           ├── evaluate_fetch_results.py
│           ├── parse_for_prompt.py
│           ├── make_first_messages_all.py
│           ├── evaluate_llm_results.py
│           ├── load_preset_first_messages.py
│           ├── apply_guardrails.py
│           ├── close_node.py
│           ├── fail_node.py
│           ├── decide_next_node.py
│           └── next_round.py
└── db/
    └── dynamo.py
main.py  # uvicorn エントリポイント
scripts/
└── init_dynamodb.py  # DynamoDB テーブル自動作成スクリプト
tests/
├── conftest.py
├── test_api.py
├── test_dynamo.py
├── test_graph.py
└── test_init_dynamodb.py
```

## 実装の順序

1. pyproject.toml に依存ライブラリを追加し `uv sync`
2. config.py, dependencies.py の実装
3. DynamoDB テーブル定義と CRUD 操作（db/dynamo.py）
4. infra 層（interface → mock → impl → factory）
5. services/nodes/* の各ノード実装
6. services/graph.py で StateGraph 構築
7. services/llm_client.py, guardrail.py の実装
8. first_messages.py でグラフ実行ラッパー
9. router 層（POST → GET → PUT）の実装
10. main.py でアプリケーション組み立て
11. テスト作成と動作確認

## セキュリティ考慮事項

- API キー（GOOGLE_API_KEY）は環境変数で管理し、コードにハードコードしない
- acid パラメータは英数字のみ許可し、インジェクションを防止する

## パフォーマンス考慮事項

- fetch_user_attributes と fetch_longterm_memory を LangGraph の並列実行で処理する
- GET エンドポイントで BackgroundTasks による非同期生成を活用し、レスポンスタイムを短縮する

## 将来の拡張性

- クリーンアーキテクチャへのリファクタリング（次フェーズ）で、router からビジネスロジックを分離する
- データソース（dice, user_profile）の追加は infra 層の拡張で対応可能
