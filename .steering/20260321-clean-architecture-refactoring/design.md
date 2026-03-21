# 設計書

## アーキテクチャ概要

Inside-Out 構築 + Strangler Fig パターンによる段階的リファクタリング。ドメイン層を中心に据え、既存コードの横に新しいクリーンアーキテクチャコードを構築し、インターフェースで接続する。

```
┌─────────────────────────────────────┐
│   Router レイヤー                     │ ← HTTP受付・レスポンス返却
│   (src/api/v1/router/)              │
├─────────────────────────────────────┤
│   Domain レイヤー（新設）              │ ← Entity, VO, Use Case, Gateway IF
│   (src/api/v1/domain/)              │
├─────────────────────────────────────┤
│   Service レイヤー                    │ ← LangGraphワークフロー、ノード実装
│   (src/api/v1/services/)            │
├─────────────────────────────────────┤
│   Infrastructure レイヤー             │ ← Gateway アダプター実装
│   (src/api/v1/infra/)               │
├─────────────────────────────────────┤
│   Data レイヤー                       │ ← Repository アダプター実装
│   (src/db/)                         │
└─────────────────────────────────────┘
```

依存方向: Router → Domain ← Services
                        ← Infra/DB
（Domain は誰にも依存しない。Services と Infra/DB はともに Domain の Gateway インターフェースに依存する。実行時の注入は Factory が担当）

### 依存性注入（DI）方針

**方式: ノード内 Factory 維持 + Use Case 用 Factory 追加**

既存のノード内で Factory 関数を直接呼ぶパターン（例: `get_llm_client()`）はそのまま維持する。Use Case 用の Factory 関数のみ `infra/factory.py` に追加する。

- **ノード内**: 既存の Factory 呼び出しを変更しない（`get_llm_client()`, `get_user_attributes_client()` 等）
- **Use Case**: `get_generate_use_case()`, `get_get_use_case()` を `infra/factory.py` に追加
- **Router**: Factory 関数経由で Use Case インスタンスを取得

```python
# infra/factory.py に追加（Phase 3）
def get_generate_use_case() -> GenerateFirstMessages:
    return GenerateFirstMessages(
        message_repository=get_message_repository(),
        graph=compiled_graph,
    )

def get_get_use_case() -> GetFirstMessages:
    return GetFirstMessages(
        message_repository=get_message_repository(),
        generate_use_case=get_generate_use_case(),
    )
```

**理由**: Phase 3 のスコープはノードの DI 方式変更ではなく Router→Use Case 接続であり、ノード内の Factory 呼び出しをそのまま残すことで変更を最小化する。FastAPI の `Depends()` は Header バリデーション用途に留め、サービス層の DI には使わない（既存パターンとの一貫性）。

## コンポーネント設計

### 1. Domain レイヤー (`src/api/v1/domain/`)

**責務**:
- ビジネスエンティティの定義と不変条件の保証
- 値オブジェクトによるビジネスルールのカプセル化
- ユースケースによるビジネスフローのオーケストレーション
- Gateway インターフェース（ポート）の定義

**実装の要点**:
- 外部ライブラリに依存しない（標準ライブラリの `dataclasses`, `enum` のみ使用）
- 他のレイヤーをインポートしない（依存の中心点）
- テスト容易性を最優先
- dict 変換等のシリアライゼーションはインフラ層（アダプター）の責務

### 2. Entity: FirstMessage

**責務**:
- 永続化されるメッセージのビジネスモデル
- メッセージのライフサイクル管理

**実装の要点**:
- `ttl` は含めない（DynamoDB TTL 機構用の技術属性であり、`MessageRepository` 実装が `expire_at` から変換）
- `MessageStatus` Value Object でステータスを型安全に管理

```python
# src/api/v1/domain/entities/first_message.py
from dataclasses import dataclass, field
from src.api.v1.domain.value_objects.message_status import MessageStatus

@dataclass
class FirstMessage:
    message_id: str
    acid: str
    message: str
    source: str  # "llm" | "preset"
    category: str
    realtime: bool
    expire_at: str  # ISO 8601
    created_at: str  # ISO 8601
    status: MessageStatus = field(default=MessageStatus.UNSELECTED)
```

### 3. Value Object: MessageStatus

**責務**:
- メッセージライフサイクル状態の明示的な表現
- マジックナンバー（0, 1, 2）の排除

```python
# src/api/v1/domain/value_objects/message_status.py
from enum import IntEnum

class MessageStatus(IntEnum):
    UNSELECTED = 0   # 未選択（生成直後）
    DISPLAYED = 1    # 表示中（クライアントに配信済み）
    SELECTED = 2     # 選択済み（ユーザーが選択）
```

### 4. Value Object: Inventory

**責務**:
- 在庫/容量管理のビジネスルールをカプセル化
- 重複していた容量計算ロジックの単一化

```python
# src/api/v1/domain/value_objects/inventory.py
from dataclasses import dataclass
from src.api.v1.domain.constants import INVENTORY_LIMIT

@dataclass(frozen=True)
class Inventory:
    realtime_count: int = 0
    non_realtime_count: int = 0

    @property
    def total(self) -> int:
        return self.realtime_count + self.non_realtime_count

    @property
    def realtime_capacity(self) -> int:
        return max(0, INVENTORY_LIMIT - self.realtime_count)

    @property
    def non_realtime_capacity(self) -> int:
        return max(0, INVENTORY_LIMIT - self.non_realtime_count)

    def has_sufficient_stock(self, required: int) -> bool:
        return self.total >= required

    @property
    def needs_replenishment(self) -> bool:
        """いずれかのカテゴリが上限未満ならバックグラウンド補充が必要"""
        return self.realtime_count < INVENTORY_LIMIT or self.non_realtime_count < INVENTORY_LIMIT
```

### 5. Gateway Interface: SourceGateway

**責務**:
- 情報ソースの共通インターフェース定義
- ソース追加時の定型パターン提供

**既存インターフェースとの関係（方針A: 統一して廃止）**:
- 既存の `UserAttributesClientInterface` / `LongtermMemoryClientInterface` は廃止する
- `UserAttributesClient` / `LongtermMemoryClient` が直接 `SourceGateway` を実装する
- `get_attributes(acid)` / `get_memory(acid)` → `fetch(acid)` にリネーム統一
- 各ソースの取得結果フォーマットの差異は `fetch()` 内で dict に正規化し、`parse_for_prompt()` でソース固有のプロンプト変換を行う

**`parse_for_prompt()` の移行戦略**:
- Phase 2 では各 Gateway 実装に `parse_for_prompt()` メソッドを**追加**するのみ
- グラフノード `parse_for_prompt` の既存ロジックはそのまま残す（ノード変更は Phase 4 の「ノード整理」で実施）
- Phase 2 時点では Gateway 実装にメソッドが存在するが、ノードからはまだ呼ばれない状態

```python
# src/api/v1/domain/gateways/source_gateway.py
from abc import ABC, abstractmethod

class SourceGateway(ABC):
    @abstractmethod
    def fetch(self, acid: str) -> dict:
        """ソースデータを取得し、dict に正規化して返す"""
        ...

    @abstractmethod
    def parse_for_prompt(self, data: dict) -> str:
        """取得データをLLMプロンプト用文字列に変換"""
        ...
```

```python
# 実装例: src/api/v1/infra/user_attributes/user_attributes_client_impl.py
class UserAttributesClient(SourceGateway):
    def fetch(self, acid: str) -> dict:
        # 既存の get_attributes() ロジック
        ...

    def parse_for_prompt(self, data: dict) -> str:
        # 既存ノードの parse 処理を移植
        ...
```

### 6. Gateway Interface: LlmGateway

**責務**:
- LLM 呼び出しの抽象化
- `SYSTEM_PROMPT` の保持（逆依存解消のため）

**既存インターフェースとの関係（方針A: 統一して廃止）**:
- 既存の `LlmClientInterface`（`infra/llm/llm_client_interface.py`）は廃止する
- `LlmClientOllama` / `LlmClientGemini` が直接 `LlmGateway` を実装する
- シグネチャが同一（`generate_messages(prompt: str) -> str`）のため、基底クラスの差し替えのみで移行完了
- `SYSTEM_PROMPT` はドメイン層の定数（`domain/constants.py`）として保持

```python
# src/api/v1/domain/gateways/llm_gateway.py
from abc import ABC, abstractmethod

class LlmGateway(ABC):
    @abstractmethod
    def generate_messages(self, prompt: str) -> str:
        """プロンプトを渡してLLMにメッセージ生成を依頼し、生テキストを返す"""
        ...
```

### ~~7. Gateway Interface: GuardrailGateway~~（スコープ外）

**除外理由**: ガードレールはグラフのリトライループ（`apply_guardrails` → `next_round` → `make_first_messages_all`）と不可分であり、Use Case から呼ばれる設計にはならない。インターフェースだけ定義しても Phase 3 で利用箇所がないため、スコープから除外する。将来ガードレールをグラフ外に出す必要が出た時に改めて検討する。

### 7. Gateway Interface: MessageRepository

**責務**:
- メッセージの永続化操作の抽象化
- `expire_at` → `ttl` 変換はアダプター実装の責務

```python
# src/api/v1/domain/gateways/message_repository.py
from abc import ABC, abstractmethod
from src.api.v1.domain.entities.first_message import FirstMessage
from src.api.v1.domain.value_objects.inventory import Inventory

class MessageRepository(ABC):
    @abstractmethod
    def save_messages(self, acid: str, messages: list[FirstMessage]) -> None: ...

    @abstractmethod
    def get_messages(self, acid: str, status_filter: list[int] | None = None) -> list[FirstMessage]: ...

    @abstractmethod
    def count_inventory(self, acid: str) -> Inventory: ...

    @abstractmethod
    def update_status(self, acid: str, message_id: str, status: int) -> None: ...
```

### FirstMessageState の配置方針

**結論: services 層に残す（domain に移動しない）**

`FirstMessageState` は LangGraph `StateGraph` の型引数として使われる Pydantic BaseModel であり、9フィールド中 `acid` 以外は全てワークフロー実行制御（`retry_count`, `accumulated_messages`, `is_success` 等）の関心事である。ドメイン層に移動すると、ドメインが LangGraph の実装詳細に引きずられるため、services 層に留める。

```
Domain 層:   FirstMessage Entity     ← 永続化されるビジネスモデル
             Inventory VO            ← ビジネスルール

Services 層: FirstMessageState       ← LangGraph の実行状態（Pydantic BaseModel）
             SourceState             ← データ取得の中間表現
```

Use Case は `FirstMessageState` 型を直接参照しない。グラフの実行結果を `dict` として受け取り、`FirstMessage` Entity に変換する。

### 8. Use Case: GenerateFirstMessages

**責務**:
- メッセージ生成フロー全体のオーケストレーション（POST 用）
- グラフ実行結果（`dict`）→ `FirstMessage` Entity への変換
- 在庫容量に応じた保存件数の制御

**実装の要点**:
- 既存 LangGraph グラフの実行をラップ
- グラフの入出力は `dict` として扱い、`FirstMessageState` に直接依存しない
- 在庫容量計算を `Inventory` Value Object に委譲

**`dict` → `FirstMessage` 変換の責務分担**:

グラフが返す `dict` には `message`, `realtime`, `category`, `source` が含まれる（`close_node` で付与）。Use Case の `_to_entity()` が残りのフィールドを生成して `FirstMessage` Entity を構築する。

| フィールド | 担当 | 理由 |
|---|---|---|
| `message`, `realtime`, `category`, `source` | グラフ（現状維持） | LLM出力・フロー分岐の結果 |
| `message_id` | Use Case | ビジネスIDの生成（`uuid4()`） |
| `status` | Use Case | `MessageStatus.UNSELECTED` をデフォルト設定 |
| `created_at` | Use Case | Entity 生成時点のタイムスタンプ |
| `expire_at` | Use Case | ビジネスルール（`realtime` に応じた TTL 期間、ドメイン定数） |
| `ttl` (epoch) | Repository アダプター（dynamo.py） | DynamoDB 固有の技術属性。`expire_at` から変換 |

```python
# Use Case 内の変換メソッド
def _to_entity(self, acid: str, raw: dict) -> FirstMessage:
    now = datetime.now(timezone.utc)
    is_realtime = raw.get("realtime", False)
    ttl_seconds = REALTIME_TTL_SECONDS if is_realtime else NON_REALTIME_TTL_SECONDS

    return FirstMessage(
        message_id=str(uuid4()),
        acid=acid,
        message=raw["message"],
        source=raw.get("source", "llm"),
        category=raw.get("category", ""),
        realtime=is_realtime,
        expire_at=(now + timedelta(seconds=ttl_seconds)).isoformat(),
        created_at=now.isoformat(),
        status=MessageStatus.UNSELECTED,
    )
```

**移行戦略**:
- Phase 2 では `close_node` の既存ロジックはそのまま残す
- Phase 3 で Use Case 導入時に以下を実施:
  1. `close_node` から `message_id` 生成（`generate_message_id()`）と `status` 付与（`= 0`）を削除
  2. `close_node` は `message`, `realtime`, `category`, `source` を含む `dict` を返す役割に縮小
  3. Use Case の `_to_entity()` で `message_id`（UUID）、`status`（`MessageStatus.UNSELECTED`）、`created_at`、`expire_at` を生成
  4. `dynamo.py` の `save_messages()` は `FirstMessage` Entity を受け取り、`expire_at` → `ttl` 変換のみ行う形に変更

**TTL 計算ロジックの段階的分離**:
- **Phase 2**: `dynamo.py` 内で TTL 計算を関数として分離（`_calc_ttl(expire_at: str) -> int`）。入力は引き続き dict だが、dict 内の `expire_at`（現行で既に存在）から `ttl` を算出する形に変更。`save_messages` 内の `now + timedelta(seconds=ttl_seconds)` による直接計算を廃止し、`expire_at` → `ttl` の一方向変換に統一
- **Phase 2**: `REALTIME_TTL_SECONDS` / `NON_REALTIME_TTL_SECONDS` を `services/constants.py` から `domain/constants.py` に移動する。Use Case の `_to_entity()` が `expire_at` 算出時にこれらの定数を使用するため、ドメイン定数として扱う（Phase 1 での `INVENTORY_LIMIT` 移動と同じ判断基準）
- **Phase 3**: `save_messages` の入力を `FirstMessage` Entity に変更し、Entity の `expire_at` フィールドから `_calc_ttl()` を呼ぶ

### 9. Use Case: GetFirstMessages

**責務**:
- GET エンドポイントのビジネスロジック全体のオーケストレーション
- 在庫状況に応じた3分岐の判定
- 「バックグラウンド生成が必要か」の判定（判定のみ。実行は Router に委譲）

**実装の要点**:
- Router が受け取る結果は `GetMessagesResult`（メッセージ一覧 + バックグラウンド生成要否フラグ）
- バックグラウンドタスクの起動は FastAPI の機構であるため Router の責務とする
- 内部で `GenerateFirstMessages` を呼び出して同期生成を行う（ストック不足時）

```python
# src/api/v1/domain/use_cases/get_first_messages.py
from dataclasses import dataclass

@dataclass
class GetMessagesResult:
    messages: list[FirstMessage]       # 返却するメッセージ（最大 RETURN_COUNT 件）
    needs_background_generation: bool  # バックグラウンド生成が必要か

class GetFirstMessages:
    """
    GET /messages のビジネスロジック

    分岐:
    1. ストック < RETURN_COUNT(3)
       → 同期生成して保存し、先頭 RETURN_COUNT 件を返却
       → needs_background_generation = False（生成直後のため）

    2. ストック >= RETURN_COUNT かつ Inventory.needs_replenishment == True
       → ストックから RETURN_COUNT 件を返却
       → needs_background_generation = True

    3. ストック >= RETURN_COUNT かつ Inventory.needs_replenishment == False
       → ストックから RETURN_COUNT 件を返却
       → needs_background_generation = False
    """
    def __init__(self, message_repository: MessageRepository,
                 generate_use_case: GenerateFirstMessages) -> None:
        self.message_repository = message_repository
        self.generate_use_case = generate_use_case

    def execute(self, acid: str) -> GetMessagesResult: ...

    def _select_messages(self, messages: list[FirstMessage], count: int) -> list[FirstMessage]:
        """リアルタイムメッセージを優先してソートし、先頭 count 件を返す"""
        sorted_msgs = sorted(messages, key=lambda m: (not m.realtime, m.created_at))
        return sorted_msgs[:count]
```

**Router 側の利用イメージ**:
```python
# src/api/v1/router/first_message.py（Phase 3 後）
result = get_first_messages.execute(acid)
if result.needs_background_generation:
    background_tasks.add_task(_background_generate, acid)
return result.messages
```

## データフロー

### GET /messages フロー（Phase 3 完了後）
```
1. Router: HTTPリクエスト受信、acid バリデーション
2. Router → GetFirstMessages.execute(acid)
3. Use Case → MessageRepository: count_inventory(acid) → Inventory
4. Use Case: Inventory で3分岐を判定
   4a. ストック < 3:
       → GenerateFirstMessages.execute(acid) で同期生成
       → _select_messages() でリアルタイム優先ソートし先頭3件を返却
       → needs_background_generation = False
   4b. ストック >= 3 かつ needs_replenishment == True:
       → _select_messages() でリアルタイム優先ソートし3件返却（ステータス更新）
       → needs_background_generation = True
   4c. ストック >= 3 かつ needs_replenishment == False:
       → _select_messages() でリアルタイム優先ソートし3件返却（ステータス更新）
       → needs_background_generation = False
5. Router: GetMessagesResult を受け取る
6. Router: needs_background_generation == True なら background_tasks.add_task() を呼ぶ
7. Router: レスポンス返却
```

### POST /messages フロー（Phase 3 完了後）
```
1. Router: HTTPリクエスト受信、acid バリデーション
2. Router → GenerateFirstMessages.execute(acid)
3. Use Case → MessageRepository: count_inventory(acid) → Inventory
4. Use Case: Inventory で在庫容量を計算
5. Use Case → LangGraph: グラフ実行（既存フローを維持）
6. Use Case: FirstMessageState → FirstMessage 変換
7. Use Case → MessageRepository: save_messages(acid, messages)（容量内のみ）
8. Router: レスポンス返却
```

### SYSTEM_PROMPT の依存解消フロー（Phase 1）
```
現状:
  infra/llm/llm_client_ollama.py → import → services/llm_client.py (SYSTEM_PROMPT)

Phase 1 後:
  domain/constants.py (SYSTEM_PROMPT 定義)
  infra/llm/llm_client_ollama.py → import → domain/constants.py
  services/llm_client.py → import → domain/constants.py
```

## エラーハンドリング戦略

### 既存パターンの維持

既存のエラーハンドリングパターンを変更しない:
- 外部データ取得失敗: デフォルト値で続行（グレースフルデグラデーション）
- LLM 失敗: プリセットメッセージにフォールバック
- バリデーションエラー: `HTTPException` で返却
- ガードレールフィルタ後のメッセージ不足: リトライループ（最大 `MAX_RETRY_COUNT` 回）

### ドメイン層でのエラー表現

Phase 3 以降、ドメイン固有のエラーが必要になった場合のみカスタム例外を定義する。Phase 1-2 では既存のエラーハンドリングをそのまま維持。

## テスト戦略

### Mock 方針

**`unittest.mock.MagicMock` + `spec` で統一する。** インメモリ実装は作成しない。

既存テストが `MagicMock` + `patch` で Factory 関数を差し替えるパターンを採用しており（例: `test_graph.py` の `patch("...get_llm_client")`）、Use Case テストでもこのパターンを踏襲する。`spec` パラメータでインターフェース準拠を保証する。

```python
# Phase 3 Use Case テストの例
mock_repo = MagicMock(spec=MessageRepository)
mock_repo.count_inventory.return_value = Inventory(realtime_count=2, non_realtime_count=1)
use_case = GetFirstMessages(message_repository=mock_repo, generate_use_case=mock_gen)
```

- **DynamoDB**: 引き続き `moto.mock_aws` を使用（`conftest.py` の既存パターン）
- **Gateway/Repository**: `MagicMock(spec=GatewayClass)` で mock
- **開発用 mock** (`*_mock.py`): Factory 経由の切替用として維持（テストとは別用途）

### ユニットテスト（各 Phase で段階的に追加）

**Phase 1**: Entity / Value Object のユニットテスト
- `MessageStatus`: Enum 値の一致、int との相互変換
- `Inventory`: 容量計算、`has_sufficient_stock` の境界値テスト、`needs_replenishment` の判定
- `FirstMessage`: Entity の生成、デフォルト値

**Phase 2**: テスト追加なし（ABC 定義のみのため）

**Phase 3**: Use Case のユニットテスト
- `GenerateFirstMessages`: `_to_entity()` 変換、在庫容量に応じた保存件数制御
- `GetFirstMessages`: 3分岐の判定、`_select_messages()` のソート・選択

**Phase 4**: カバレッジ目標達成、統合テスト補強

### 統合テスト（各 Phase で既存テストを実行）
- 各 Phase 完了時に `uv run pytest` で全既存テストがパスすることを検証
- リファクタリングによる振る舞い変更がないことを保証

### リグレッションテスト方針
- Phase ごとに git tag を付与し、`git diff` で差分確認可能
- 問題発生時は Strangler Fig パターンにより旧実装に即時復帰

## 依存ライブラリ

新規ライブラリの追加は不要。既存の依存関係のみで実装可能。

## スナップショット管理

各 Phase 完了時に `phases/` ディレクトリにプロジェクト全体のスナップショットを保存し、同時に git tag を付与する。スナップショットと git tag のダブルで Phase 間の差分検証を可能にする。

```
phases/
├── phase-0-original/     # 現行コードベースのスナップショット（リファクタリング開始前）
├── phase-1-domain/       # Phase 1 完了コード
├── phase-2-interfaces/   # Phase 2 完了コード
├── phase-3-integration/  # Phase 3 完了コード
└── phase-4-optimization/ # Phase 4 完了コード
```

**スナップショット対象**: `src/`, `tests/`, `docs/`, `pyproject.toml` 等のプロジェクトファイル一式（`.steering/`, `phases/`, `.git/` は除外）

**用途**:
- Phase 間の差分を `diff -r phases/phase-1-domain/src phases/phase-2-interfaces/src` 等で直接比較可能
- git tag と併用し、`git diff phase-1-domain phase-2-interfaces` でも検証可能
- 問題発生時にスナップショットから即座に復帰可能

## ディレクトリ構造

### 新規追加されるファイル構造

```
src/api/v1/domain/                    # Phase 1 で新設
├── __init__.py
├── entities/
│   ├── __init__.py
│   └── first_message.py              # FirstMessage Entity
├── value_objects/
│   ├── __init__.py
│   ├── message_status.py             # MessageStatus Enum
│   └── inventory.py                  # Inventory VO
├── gateways/                          # Phase 2 で追加
│   ├── __init__.py
│   ├── source_gateway.py             # SourceGateway ABC
│   ├── llm_gateway.py                # LlmGateway ABC
│   └── message_repository.py         # MessageRepository ABC
├── use_cases/                         # Phase 3 で追加
│   ├── __init__.py
│   ├── generate_first_messages.py    # GenerateFirstMessages（POST用）
│   └── get_first_messages.py         # GetFirstMessages（GET用）+ GetMessagesResult
└── constants.py                       # SYSTEM_PROMPT 等のドメイン定数
```

### 変更されるファイル

```
src/api/v1/
├── services/
│   ├── llm_client.py                 # SYSTEM_PROMPT を domain/constants.py に移動（Phase 1）
│   └── state.py                      # services 層に残す（変更なし）
├── infra/
│   ├── llm/
│   │   ├── llm_client_interface.py   # 廃止: LlmGateway に統一（Phase 2）
│   │   ├── llm_client_ollama.py      # import先を domain/constants.py に変更（Phase 1）、基底クラスを LlmGateway に変更（Phase 2）
│   │   └── llm_client_gemini.py      # import先を domain/constants.py に変更（Phase 1）、基底クラスを LlmGateway に変更（Phase 2）
│   ├── user_attributes/
│   │   ├── user_attributes_client_interface.py  # 廃止: SourceGateway に統一（Phase 2）
│   │   └── user_attributes_client_impl.py       # 基底クラスを SourceGateway に変更、メソッド名を fetch/parse_for_prompt に変更（Phase 2）
│   └── longterm_memory/
│       ├── longterm_memory_client_interface.py   # 廃止: SourceGateway に統一（Phase 2）
│       └── longterm_memory_client_impl.py        # 基底クラスを SourceGateway に変更、メソッド名を fetch/parse_for_prompt に変更（Phase 2）
├── router/
│   ├── first_message.py              # Use Case 経由に変更（Phase 3）
│   └── first_message_generate.py     # Use Case 経由に変更（Phase 3）
└── db/
    └── dynamo.py                      # TTL計算をアダプターに分離（Phase 2）
```

## 実装の順序

1. **Phase 1**: ドメイン層定義 + 逆依存解消（外部 IF 変更なし、最小リスク）
2. **Phase 2**: Repository/Gateway IF 定義（データフロー不変、低リスク）
3. **Phase 3**: Router→Domain 接続（Router 変更だが API IF 不変、中リスク）
4. **Phase 4**: 全体最適化（テスト基盤整備、中リスク）

各 Phase 完了時に git tag を付与。

## セキュリティ考慮事項

- リファクタリングのみのため、新たなセキュリティリスクは発生しない
- 既存の入力バリデーション（acid 正規表現チェック）、NG ワードフィルタリングはそのまま維持
- 環境変数管理（`.env`）のパターンは変更しない

## パフォーマンス考慮事項

- 新たなレイヤー追加による関数呼び出しオーバーヘッドは無視できるレベル
- LangGraph のファンアウト並列実行パターンはそのまま維持
- DynamoDB アクセスパターンは変更しない

## 将来の拡張性

- **SourceGateway パターン**: 新しい情報ソース追加時は「Gateway 実装 + ノード定義 + エッジ2本」の定型化
- **LlmGateway**: LLM プロバイダ追加時はアダプター実装を追加するだけ
- **MessageRepository**: ストレージ変更時はアダプター実装を差し替えるだけ
- **Use Case**: 新しいビジネスフロー追加時は Use Case を追加
