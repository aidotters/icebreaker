# 機能設計書 (Functional Design Document)

## システム構成図

```mermaid
graph TB
    Client[クライアント]
    Router[Router レイヤー<br/>FastAPI]
    Domain[Domain レイヤー<br/>Use Case / Entity / VO]
    Service[Service レイヤー<br/>LangGraph]
    Infra[Infrastructure レイヤー<br/>Gateway アダプター]
    DB[(DynamoDB<br/>MessageRepository)]
    LLM[LLMプロバイダ<br/>Ollama/Gemma3 or Gemini]
    ExtUA[ユーザー属性API]
    ExtLM[長期記憶API]

    Client -->|HTTP| Router
    Router -->|Use Case| Domain
    Domain --> Service
    Domain --> DB
    Service --> Infra
    Infra --> LLM
    Infra --> ExtUA
    Infra --> ExtLM
```

## 技術スタック

| 分類 | 技術 | 選定理由 |
|------|------|----------|
| 言語 | Python 3.13 | 型ヒント・asyncio対応、豊富なAI/MLエコシステム |
| Webフレームワーク | FastAPI | 自動バリデーション、OpenAPI生成、非同期対応 |
| ワークフロー | LangGraph | 条件分岐・並列実行を宣言的に定義 |
| LLM | Ollama/Gemma3 or Gemini 2.5 Flash | メッセージ生成（`LLM_PROVIDER` 環境変数で切替） |
| データベース | DynamoDB | サーバーレス、PAY_PER_REQUEST |
| 設定管理 | pydantic-settings | 型安全な環境変数読み込み |
| ログ | structlog | contextvarsベースの構造化ログ（JSON/コンソール出力切替） |

## データモデル定義

### エンティティ: FirstMessage (`domain/entities/first_message.py`)

```python
@dataclass
class FirstMessage:
    message_id: str            # UUID (RANGE キー)
    acid: str                  # アカウントID (HASH キー)
    message: str               # メッセージ本文 (100文字以内)
    source: str                # 生成元 ("llm" | "preset")
    category: str              # カテゴリ名
    realtime: bool             # リアルタイム性フラグ
    expire_at: str             # 有効期限 (ISO 8601)
    created_at: str            # 作成日時 (ISO 8601)
    status: MessageStatus = MessageStatus.UNSELECTED  # 状態 (UNSELECTED=0, DISPLAYED=1, SELECTED=2)
```

**注**: `ttl`（DynamoDB TTL用Unixタイムスタンプ）は技術属性であり Entity には含めない。`MessageRepository` アダプター実装が `expire_at` から変換する。

**制約**:
- `acid`: 英数字1〜64文字 (`^[a-zA-Z0-9]{1,64}$`)
- `message`: 100文字以内、NGワードを含まないこと
- `status`: 0 → 1 → 2 の順序でのみ遷移

### エンティティ: FirstMessageState (グラフ状態)

```python
class SourceState(BaseModel):
    acid: str = ""               # アカウントID
    information: Any = Field(default_factory=list)  # ソース情報

class FirstMessageState(BaseModel):
    acid: str = ""               # アカウントID
    user_attributes: SourceState = Field(default_factory=lambda: SourceState(acid=""))  # ユーザー属性データ
    longterm_memory: SourceState = Field(default_factory=lambda: SourceState(acid=""))  # 過去の会話記録
    prompt: str = ""             # LLM用プロンプト
    messages: list[dict]         # 生成メッセージ（現ラウンドの一時データ）
    accumulated_messages: list[dict]  # ラウンド間の累積メッセージ
    retry_count: int = 0         # リトライ回数
    error: str = ""              # エラーメッセージ
    is_success: bool = False     # 成功フラグ
```

### ER図

```mermaid
erDiagram
    FIRST_MESSAGE {
        string acid PK "アカウントID"
        string message_id SK "メッセージUUID"
        string message "メッセージ本文"
        string source "生成元 (llm/preset)"
        int status "状態 (0/1/2)"
        string category "カテゴリ"
        bool realtime "リアルタイム性"
        string created_at "作成日時"
        int ttl "DynamoDB TTL (Unixタイムスタンプ)"
        string expire_at "有効期限 (ISO 8601)"
    }
```

## コンポーネント設計

### Router: first_message.py (GET /messages)

**責務**:
- 在庫からメッセージを最大3件返却
- 在庫不足時は即時生成
- バックグラウンドで在庫補充をトリガー

**インターフェース**:
```python
@router.get("/messages")
def get_messages(
    background_tasks: BackgroundTasks,
    acid: str = Depends(validate_acid)
) -> dict[str, object]:
    """在庫からメッセージを返却。不足時は生成・補充。"""
```

### Router: first_message_generate.py (POST /messages)

**責務**:
- 同期的にメッセージを5件生成
- realtime/non-realtime 各カテゴリの上限まで保存

**インターフェース**:
```python
@router.post("/messages")
def generate_messages(
    acid: str = Depends(validate_acid)
) -> dict[str, object]:
    """メッセージを生成し、在庫に保存。"""
```

### Router: first_message_state.py (PUT /messages)

**責務**:
- メッセージのステータスを 1(表示済) → 2(選択済) に更新

**インターフェース**:
```python
class UpdateStatusRequest(BaseModel):
    message_id: str

@router.put("/messages")
def update_status(request: UpdateStatusRequest, acid: str = Depends(validate_acid)) -> dict[str, str]:
    """メッセージステータスを更新。"""
```

### Domain: Use Cases (`domain/use_cases/`)

**GenerateFirstMessages** (POST用):
- 在庫確認 → グラフ実行 → FirstMessageState→FirstMessage Entity 変換 → 容量内のみ保存
- 在庫容量計算を `Inventory` Value Object に委譲

**GetFirstMessages** (GET用):
- 3分岐判定: ストック不足時の同期生成、在庫十分だが補充必要時のバックグラウンド生成フラグ、在庫十分時の即時返却
- `_select_messages()`: リアルタイム優先ソート（`realtime=True` → `False`、同一カテゴリ内は `created_at` 昇順）
- ステータス更新（返却メッセージを `DISPLAYED` に一括変更）

### Service: graph.py (LangGraphワークフロー)

**責務**:
- 11ノードの処理フローを定義・実行（next_roundノードによるリトライループを含む）
- 並列データ取得、条件分岐、フォールバック制御
- 注: `decide_next_node.py` は `add_conditional_edges` の引数として使用される条件分岐関数を提供し、グラフノードとしては登録されない

**依存関係**:
- `services/nodes/*` の各ノード関数
- `services/llm_client.py`（JSONLレスポンスパース。`SYSTEM_PROMPT` は `domain/constants.py` に移動済み）
- `services/guardrail.py`（コンテンツフィルタリング）

### Infrastructure: factory.py

**責務**:
- Settings のモックフラグに基づき Gateway アダプター実装を切り替え
- Use Case のファクトリ関数を提供

**インターフェース**:
```python
def get_llm_client() -> LlmGateway: ...
def get_user_attributes_client() -> SourceGateway: ...
def get_longterm_memory_client() -> SourceGateway: ...
def get_message_repository() -> MessageRepository: ...
def get_generate_use_case() -> GenerateFirstMessages: ...
def get_get_use_case() -> GetFirstMessages: ...
```

## ユースケース図

### ユースケース1: メッセージ取得 (GET /messages)

```mermaid
sequenceDiagram
    participant Client
    participant Router
    participant UseCase as GetFirstMessages
    participant DB as MessageRepository
    participant GenUC as GenerateFirstMessages
    participant Service as LangGraph

    Client->>Router: GET /messages (X-Account-Id: xxx)
    Router->>UseCase: execute(acid)
    UseCase->>DB: count_inventory(acid)

    alt 在庫 >= RETURN_COUNT
        UseCase->>DB: get_messages(acid)
        UseCase->>UseCase: _select_messages()
        UseCase->>DB: batch_update_status(DISPLAYED)
        UseCase-->>Router: GetMessagesResult(needs_background_generation=?)
        Router-->>Client: {messages: [...]}
        opt needs_background_generation == True
            Router->>GenUC: [バックグラウンド] execute(acid)
        end
    else 在庫 < RETURN_COUNT
        UseCase->>GenUC: execute(acid)
        GenUC->>Service: graph.invoke(acid)
        Service-->>GenUC: messages
        GenUC->>DB: save_messages(entities)
        UseCase->>UseCase: _select_messages()
        UseCase->>DB: batch_update_status(DISPLAYED)
        UseCase-->>Router: GetMessagesResult
        Router-->>Client: {messages: [...]}
    end
```

**フロー説明**:
1. クライアントが `X-Account-Id` ヘッダーにacidを指定してGETリクエスト送信
2. Router が Factory 経由で `GetFirstMessages` Use Case を取得・実行
3. Use Case が `MessageRepository` で在庫を確認
4. 在庫が十分なら `_select_messages()` でリアルタイム優先ソートし返却（ステータスを `DISPLAYED` に一括更新）
5. 在庫不足なら `GenerateFirstMessages` Use Case で同期生成して返却
6. `needs_background_generation == True` の場合、Router がバックグラウンドで在庫補充

### ユースケース2: メッセージ生成 (POST /messages)

```mermaid
sequenceDiagram
    participant Client
    participant Router
    participant UseCase as GenerateFirstMessages
    participant DB as MessageRepository
    participant Service as LangGraph
    participant Infra as Infra Layer
    participant LLM as LLMプロバイダ

    Client->>Router: POST /messages (X-Account-Id: xxx)
    Router->>UseCase: execute(acid)
    UseCase->>DB: count_inventory(acid)

    alt 在庫満杯
        UseCase-->>Router: {skipped: true}
        Router-->>Client: {skipped: true}
    else 在庫余裕あり
        UseCase->>Service: graph.invoke(acid)
        Service->>Infra: fetch_user_attributes(acid)
        Service->>Infra: fetch_longterm_memory(acid)
        Infra-->>Service: attributes, memories
        Service->>Service: parse_for_prompt
        Service->>LLM: generate_messages(prompt)
        LLM-->>Service: JSONL (5件)
        Service->>Service: evaluate + guardrails
        Service-->>UseCase: messages
        UseCase->>UseCase: _to_entity() 変換
        UseCase->>DB: save_messages(entities)
        UseCase-->>Router: {messages, saved_count}
        Router-->>Client: {messages: [...], saved_count: N}
    end
```

### ユースケース3: ステータス更新 (PUT /messages)

> **注**: 本エンドポイントは単純なステータス更新のため、Use Case / Repository を経由せず Router が `src/db/dynamo` の関数を直接呼び出す簡略化実装を採用している。

```mermaid
sequenceDiagram
    participant Client
    participant Router
    participant DB as DynamoDB

    Client->>Router: PUT /messages {message_id} (X-Account-Id: xxx)
    Router->>DB: get_messages_by_acid(acid, status=[1])
    DB-->>Router: items

    alt メッセージ存在
        Router->>DB: update_message_status(acid, message_id, 2)
        Router-->>Client: {message: "status updated"}
    else メッセージ不在
        Router-->>Client: 404 Not Found
    end
```

## API設計

### GET /api/v1/first-message/messages

```
GET /api/v1/first-message/messages
```

**リクエスト**:
- Header: `X-Account-Id` (String, 必須, 英数字1-64文字)

**レスポンス** (200 OK):
```json
{
  "messages": [
    {
      "acid": "user123",
      "message_id": "550e8400-e29b-41d4-a716-446655440000",
      "message": "こんにちは！趣味は何ですか？",
      "source": "llm",
      "status": 1,
      "category": "趣味",
      "realtime": false,
      "created_at": "2026-03-20T12:34:56.789012+00:00"
    }
  ]
}
```

**エラーレスポンス**:
- 422 Unprocessable Entity: acidのバリデーション失敗

### POST /api/v1/first-message/messages

```
POST /api/v1/first-message/messages
```

**リクエスト**:
- Header: `X-Account-Id` (String, 必須, 英数字1-64文字)

**レスポンス** (200 OK):

正常時:
```json
{
  "messages": [
    {
      "message": "こんにちは！趣味は何ですか？",
      "realtime": false,
      "category": "趣味"
    }
  ],
  "skipped": false,
  "saved_count": 3
}
```

在庫満杯時（スキップ）:
```json
{
  "messages": [],
  "skipped": true,
  "reason": "inventory full"
}
```

生成失敗時:
```json
{
  "messages": [],
  "skipped": false,
  "reason": "generation failed"
}
```

**エラーレスポンス**:
- 422 Unprocessable Entity: acidのバリデーション失敗

### PUT /api/v1/first-message/messages

```
PUT /api/v1/first-message/messages
```

**リクエスト**:
- Header: `X-Account-Id` (String, 必須, 英数字1-64文字)
- Body:
```json
{
  "message_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

**レスポンス** (200 OK):
```json
{
  "message": "status updated",
  "acid": "user123",
  "message_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

**エラーレスポンス**:
- 404 Not Found: status=1のメッセージが見つからない
- 422 Unprocessable Entity: acidのバリデーション失敗
- 500 Internal Server Error: データベースエラー

## アルゴリズム設計

### LLMメッセージ生成フロー

**目的**: ユーザー属性と過去の会話記録を基にパーソナライズされたファーストメッセージを生成する。

**計算ロジック**:

#### ステップ1: データ取得（並列実行）
- `fetch_user_attributes`: ユーザー属性（年齢、性別、居住地、趣味）を取得
- `fetch_longterm_memory`: 過去の会話記録（トピック・内容のペア）を取得
- 取得失敗時はデフォルト値を使用

#### ステップ2: プロンプト構築
- ユーザー属性と会話記録を自然言語プロンプトに変換
- LLMへの指示（100文字以内、質問形式、JSONL出力）を付与

#### ステップ3: LLM呼び出し
- `LLM_PROVIDER` 設定に応じたプロバイダ（Ollama/Gemma3 または Gemini 2.5 Flash）にプロンプトを送信
- `factory.get_llm_client()` でプロバイダ実装を取得し、`generate_messages(prompt)` を呼び出し
- JSONL形式で5件のメッセージを生成

#### ステップ4: 結果評価・フィルタリング
- パース成功かつ有効メッセージがあれば `is_success=True`
- ガードレール適用: NGワード除去、文字数制限チェック
- 全メッセージ不合格の場合はプリセットにフォールバック

#### ステップ4.5: リトライ判定
- ガードレール通過後、累積メッセージ数（`accumulated_messages` + `messages`）が `RETURN_COUNT`（3件）未満かつリトライ回数が `MAX_RETRY_COUNT`（2回）未満の場合、`next_round` ノードで現ラウンドのメッセージを累積し、ステップ3に戻って再生成
- 条件を満たした場合またはリトライ上限到達時は `close_node` へ進む
- リトライ上限到達時は取得できた分だけ返却（エラーにしない）

#### ステップ5: メタデータ付与・Entity 変換
- `accumulated_messages` + `messages` を統合（`close_node` が `message`, `realtime`, `category`, `source` のみを含む dict を返す）
- Use Case の `_to_entity()` が `message_id` (UUID)、`status=UNSELECTED`、`expire_at`、`created_at` を付与し `FirstMessage` Entity に変換

### 在庫管理アルゴリズム

**目的**: realtime/non-realtime メッセージの在庫バランスを維持する。

**ロジック**:
- 各カテゴリの在庫上限: `INVENTORY_LIMIT = 6`
- 生成メッセージをrealtime/non-realtimeに分類
- 各カテゴリの残り容量分のみ保存
- 在庫不足（< RETURN_COUNT or < INVENTORY_LIMIT）でバックグラウンド補充

### TTL・有効期限管理

**目的**: 古いメッセージを自動的に無効化し、鮮度の高いメッセージのみを返却する。

**保存時の有効期限付与** (`save_messages`):
- `realtime=True`: 作成時刻 + 2時間 (`REALTIME_TTL_SECONDS = 7200`)
- `realtime=False`: 作成時刻 + 7日 (`NON_REALTIME_TTL_SECONDS = 604800`)
- `ttl`: Unixタイムスタンプ（DynamoDB TTL属性用）
- `expire_at`: ISO 8601形式（アプリ側フィルタ用）

**取得時のフィルタリング** (`get_messages_by_acid`):
- `expire_at` が現在時刻より過去のレコードを除外
- `expire_at` が存在しない既存レコード（マイグレーション前）は有効として扱う
- `expire_at` のパースエラー時は安全側に倒し、有効として扱う
- DynamoDB TTLの自動削除（最大48時間遅延）とアプリ側フィルタの二重防御

## エラーハンドリング

### エラーの分類

| エラー種別 | 処理 | ユーザーへの表示 |
|-----------|------|-----------------|
| acid バリデーション失敗 | HTTPException(422) | バリデーションエラーメッセージ |
| LLM呼び出し失敗 | フォールバック（プリセット使用） | 正常レスポンス（プリセットメッセージ） |
| 外部データ取得失敗 | デフォルト値を使用して続行 | 正常レスポンス |
| 全メッセージがガードレール不合格 | プリセットにフォールバック | 正常レスポンス（プリセットメッセージ） |
| メッセージ未検出 (PUT) | HTTPException(404) | "Message not found" |
| DynamoDB障害 | HTTPException(500) | "Internal Server Error" |

## パフォーマンス最適化

- **並列データ取得**: LangGraphのファンアウトにより `fetch_user_attributes` と `fetch_longterm_memory` を同時実行
- **バックグラウンド生成**: FastAPI BackgroundTasks で在庫補充をリクエスト応答後に実行
- **在庫プリフェッチ**: GET時に在庫を事前チェックし、十分なら即座にDB読み取りのみで応答

## セキュリティ考慮事項

- **入力バリデーション**: acid は正規表現で厳密にチェック
- **コンテンツフィルタリング**: NGワードリストによるメッセージ除去
- **APIキー保護**: 環境変数管理、.env はGit管理外
- **文字数制限**: メッセージ長 MAX_MESSAGE_LENGTH=100 でバッファオーバーフロー防止

## テスト戦略

### ドメインテスト
- Entity テスト: `FirstMessage` の生成・デフォルト値（`test_domain_entities.py`）
- Value Object テスト: `MessageStatus` の Enum 値、`Inventory` の容量計算・境界値（`test_domain_value_objects.py`）
- Use Case テスト: `GenerateFirstMessages` の Entity 変換・保存件数制御、`GetFirstMessages` の3分岐判定・ソート・選択（`test_domain_use_cases.py`）

### ユニットテスト
- 各ノード関数の入出力テスト
- ガードレールロジック（NGワード検出、文字数チェック）
- LLMレスポンスのJSONLパース
- 条件分岐ルーティング
- プロンプトインジェクション対策サニタイズ

### 統合テスト
- LangGraphワークフロー全体の正常系実行
- LLM失敗時のプリセットフォールバック
- エラーパス（fail_node経由）

### API テスト
- 各エンドポイントのリクエスト/レスポンス検証
- バリデーションエラー検証
- DynamoDB操作（moto利用）
