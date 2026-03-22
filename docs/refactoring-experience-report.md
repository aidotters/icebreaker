# クリーンアーキテクチャ リファクタリング経験レポート

> 作成日: 2026-03-22
> 対象: FirstMessages プロジェクト（Python / FastAPI / LangGraph / DynamoDB）
> 目的: 本番コードベースへの適用時の参考資料

---

## 1. エグゼクティブサマリー

FirstMessages プロジェクトに対し、4フェーズの段階的リファクタリングを実施した。Strangler Fig パターンと Inside-Out 構築を組み合わせ、**既存テストを毎フェーズ 100% パスさせながら** API インターフェースの変更なくクリーンアーキテクチャへの移行を完了した。

**主な成果:**
- 依存方向の正規化（循環/逆依存 → 全レイヤーがドメインに依存）
- ビジネスロジックの集約（Router・DB・Services に散在 → Domain Use Case に一元化）
- テストカバレッジ 89% 達成（リファクタリング前の約 60% から向上）
- 新規情報ソース追加の定型パターン確立

---

## 2. リファクタリング前の課題

### 2.1 依存関係の問題

```
【問題のあった依存構造】

Router ──→ Services ──→ Infra（正方向）
                ↑
Infra ──────────┘        ← 逆依存！（llm_client_ollama → services/llm_client の SYSTEM_PROMPT）

Router ──→ DB（直接参照）← Router が DB を直接呼び出し
```

具体的な違反箇所:
- `infra/llm/llm_client_ollama.py` が `services/llm_client.py` の `SYSTEM_PROMPT` をインポート
- `router/first_message.py` が `db/dynamo.py` の関数を直接呼び出し
- グラフノードが `infra/factory.py` の関数を直接呼び出し

### 2.2 ビジネスロジックの散在

| ロジック | 散在箇所 | 本来あるべき場所 |
|----------|---------|----------------|
| 在庫容量計算 `max(0, LIMIT - count)` | Router 3箇所に重複 | Domain (Inventory VO) |
| TTL 計算 `now + timedelta(seconds=...)` | DB 層 (dynamo.py) | Domain (Use Case) |
| メッセージ選択・ソートロジック | Router | Domain (Use Case) |
| ステータスコード 0, 1, 2 | マジックナンバーで各所に散在 | Domain (MessageStatus VO) |

### 2.3 テスタビリティの問題

- ドメインロジックが Router/DB に混在し、単体テストが困難
- グラフが module-level でコンパイルされ、依存注入ができない
- 全データが `dict[str, Any]` で型安全性なし

---

## 3. リファクタリング戦略

### 3.1 アプローチの選定

3つのアプローチを比較検討し、ハイブリッドを採用した。

| アプローチ | メリット | デメリット | 判定 |
|-----------|---------|-----------|------|
| Issue-based（課題個別修正） | 各修正が小さい | 全体設計なしで整合性崩壊 | 不採用 |
| 書籍アプローチ（ドメインから構築） | 理論的に正しい順序 | 初回フェーズが大きくリスク高 | 不採用 |
| **ハイブリッド** | 低リスク＋設計の一貫性 | 計画が複雑 | **採用** |

### 3.2 Strangler Fig パターンの適用

- 各フェーズ完了時に `phases/phase-N-xxx/` にスナップショット保存
- git tag で差分確認可能（`git diff phase-1-domain..phase-2-interfaces`）
- 問題発生時は旧実装へ即座にロールバック可能
- **既存テスト全パスをフェーズ完了条件に含める**ことで安全ネットを確保

### 3.3 Inside-Out 構築順序

```
Phase 1: Domain（Entity, VO, Constants）     ← 最も安全、外部IF変更なし
    ↓
Phase 2: Gateway/Repository IF 定義          ← データフロー不変、ロジック配置のみ変更
    ↓
Phase 3: Use Case + Router→Domain 接続       ← API IF不変だがRouter内部構造変更
    ↓
Phase 4: Services 最適化 + パターン定型化    ← Phase 1-3の基盤上で安全に実施
```

---

## 4. 各フェーズの詳細

### Phase 0: 原本保存

**目的:** リファクタリング前のコードベーススナップショットを保存

**作業内容:**
- `phases/phase-0-original/` に `src/` と `tests/` をコピー
- git commit + tag 付与

**教訓:** 原本保存は必須。`git diff` でフェーズ間の差分を視覚的に確認でき、レビューが容易になる。

---

### Phase 1: ドメイン層定義 + 逆依存解消

**目的:** ドメインの概念を明示的に定義し、最も深刻な逆依存を解消する

**実施内容:**

1. **ディレクトリ構造の作成**
   ```
   src/api/v1/domain/
   ├── entities/first_message.py     # FirstMessage dataclass
   ├── value_objects/
   │   ├── message_status.py         # MessageStatus(IntEnum)
   │   └── inventory.py              # Inventory(frozen dataclass)
   └── constants.py                  # SYSTEM_PROMPT, INVENTORY_LIMIT 等
   ```

2. **Entity の設計判断**
   - `FirstMessage`（永続化されるメッセージ）と `FirstMessageState`（LangGraph の実行状態）を **明確に分離**
   - `ttl` は Entity に含めない（DynamoDB 固有の技術属性 → Repository 実装が `expire_at` から変換）

3. **逆依存の解消**
   - `SYSTEM_PROMPT` を `services/llm_client.py` → `domain/constants.py` に移動
   - Infra 層のインポート先を Domain に変更

**検証結果:** 既存テスト全パス、ruff/mypy エラー 0件

**教訓:**
- 定数の配置がアーキテクチャの依存方向を決める。「この定数はどの層の知識か」を問うことが重要
- Entity 設計では「ワークフロー状態」と「永続化対象」を分けて考える

---

### Phase 2: Repository/Gateway インターフェース定義

**目的:** 外部依存を ABC で抽象化し、ドメイン層がインフラ詳細を知らない状態にする

**実施内容:**

1. **Gateway インターフェース定義**
   ```python
   # domain/gateways/source_gateway.py
   class SourceGateway(ABC):
       @abstractmethod
       def fetch(self, acid: str) -> dict: ...
       @abstractmethod
       def parse_for_prompt(self, data: dict) -> str: ...

   # domain/gateways/llm_gateway.py
   class LlmGateway(ABC):
       @abstractmethod
       def generate_messages(self, prompt: str) -> str: ...

   # domain/gateways/message_repository.py
   class MessageRepository(ABC):
       @abstractmethod
       def save_messages(self, acid: str, messages: list[FirstMessage]) -> None: ...
       @abstractmethod
       def get_messages(self, acid: str, ...) -> list[FirstMessage]: ...
       @abstractmethod
       def count_inventory(self, acid: str) -> Inventory: ...
   ```

2. **既存インターフェースの統一**
   - `UserAttributesClientInterface` / `LongtermMemoryClientInterface` → `SourceGateway` に統一
   - `LlmClientInterface` → `LlmGateway` に統一
   - 旧インターフェースを廃止

3. **ビジネスルールの DB 層からの分離**
   - TTL 計算: `dynamo.py` の直接計算 → `expire_at` フィールドから変換する `_calc_ttl()` に分離
   - 在庫カウント: `count_inventory()` が `Inventory` VO を返すように変更

**設計判断 — GuardrailGateway は不採用:**
- ガードレールはグラフのリトライループ（`apply_guardrails` → `next_round` → `make_first_messages_all`）と不可分
- Use Case から呼ばれる設計にならないため、インターフェース定義に利用箇所がない
- **学び: 「そのインターフェースの利用者は誰か」を先に明確にすると、不要な IF 定義を防げる**

**検証結果:** 既存テスト全パス、ruff/mypy エラー 0件

**教訓:**
- Gateway IF 設計のポイントは「ドメインが知りたいこと」の言語で定義すること
  - 例: `generate_messages(prompt) -> str` は「プロンプトからメッセージを生成する」というドメイン言語
  - 例: `expire_at`（人間可読）vs `ttl`（DynamoDB epoch int）の変換は Repository の責務
- 既存インターフェースが存在する場合、新しい ABC に統一して旧 IF を廃止するのが最もクリーン

---

### Phase 3: Router→Domain 接続（Use Case 導入）

**目的:** ビジネスロジックを Use Case に集約し、Router を薄い HTTP ハンドラにする

**実施内容:**

1. **Use Case の実装**
   ```python
   # GenerateFirstMessages（POST 用）
   # 在庫確認 → グラフ実行 → State→Entity変換 → 容量内のみ保存

   # GetFirstMessages（GET 用）
   # 3分岐ロジック:
   #   stock < RETURN_COUNT → 同期生成 → 返却
   #   stock >= RETURN_COUNT & needs_replenishment → 返却 + バックグラウンド生成フラグ
   #   stock >= RETURN_COUNT & !needs_replenishment → 返却のみ
   ```

2. **Router のリファクタリング**
   - Before: Router 内で在庫チェック・容量計算・DB呼び出し・メッセージソート
   - After: Factory 経由で Use Case を取得 → `execute()` → HTTP レスポンス構築のみ

3. **Factory パターン**
   ```python
   # infra/factory.py
   def get_generate_use_case() -> GenerateFirstMessages:
       return GenerateFirstMessages(
           message_repository=get_message_repository(),
           graph=compiled_graph,
       )
   ```

4. **`dynamo.py` の Entity 入力化**
   - `save_messages` の引数を `list[dict]` → `list[FirstMessage]` に変更
   - Entity → DynamoDB Item 変換を Repository アダプターが担当

**検証結果:** 115件全パス、ruff/mypy エラー 0件

**教訓:**
- Use Case は「ビジネスフローのオーケストレーター」。個々のロジックは Entity/VO に委譲する
- `FirstMessageState → FirstMessage` の変換は Use Case の責務（ワークフロー結果→ドメインオブジェクト）
- 単純な CRUD（ステータス更新 PUT）は Use Case を通さず直接 Repository 呼び出しで十分

---

### Phase 4: 全体最適化

**目的:** Service 層の整理、ソース追加パターンの定型化、テスト補強

**実施内容:**

1. **State モデルの改善（初回: TypedDict → Pydantic BaseModel）**
   - `FirstMessageState` を TypedDict → Pydantic BaseModel に変更
   - `SourceState(BaseModel)` を導入（`acid: str` + `information: Any`）
   - ノードのアクセスを `state["key"]` → `state.key` に統一
   - **※ この判断は後に Phase 4.5 で修正された（後述）**

2. **ソース追加パターンの確立**
   ```
   新しい情報ソース追加手順:
   1. SourceGateway を実装（infra/{service}/）
   2. fetch_{service} ノードを作成（services/nodes/）
   3. START → fetch_{service} → evaluate のエッジ2本を追加
   → LangGraph ファンアウトにより自動的に並列実行
   ```

3. **不要コードの削除**
   - 旧ラッパー `first_messages.py` を削除
   - 未使用の interface-only ラッパーを整理

**検証結果:** 115件全パス、カバレッジ 89%、ruff/mypy エラー 0件

**教訓:**
- Pydantic BaseModel への移行は全ノード関数の修正が必要。影響範囲の事前洗い出しが重要
- `information: Any` は柔軟だが型安全性を犠牲にする。ソースごとに型を定義する選択肢もある

---

### Phase 4.5: LangGraph State の TypedDict 再移行

**目的:** Phase 4 で導入した Pydantic BaseModel を LangGraph 公式推奨の TypedDict + dataclass 構成に移行する

**背景 — なぜ BaseModel を撤回したか:**

Phase 4 で BaseModel を採用した動機は「`.get()` のデフォルト値処理を排除し属性アクセスで型安全にする」だったが、以下の課題が判明した:

| 課題 | 詳細 |
|------|------|
| LangGraph 公式推奨との乖離 | 公式は TypedDict > dataclass > BaseModel の優先順位を明示 |
| BaseModel 固有の制限 | `graph.invoke()` 戻り値が dict、中間ノード間でバリデーション不走、デバッグ困難 |
| 型安全性の恩恵が限定的 | 中間ノード間でバリデーションが走らないため、BaseModel の主要メリットが発揮されない |
| 不要なパフォーマンスコスト | 再帰バリデーションのオーバーヘッド（LLM呼び出しに比べ微小だが不要） |

**実施内容:**

1. **TypedDict + dataclass ハイブリッド構成の採用**
   ```python
   @dataclass
   class SourceState:
       acid: str = ""
       information: Any = field(default_factory=list)

   class FirstMessageState(TypedDict, total=False):
       acid: str
       user_attributes: SourceState
       longterm_memory: SourceState
       prompt: str
       messages: list[dict]
       accumulated_messages: list[dict]
       retry_count: int
       error: str
       is_success: bool
   ```

2. **ネスト構造の維持（フラット化を明確に不採用）**
   - 「1 ソース = 1 トップレベルキー」で並列書き込みの安全性を構造的に保証
   - フラット化すると SourceState フィールド数 × ソース数のキー爆発が起きる
   - 本番環境 4 ソース＋将来増加に対してスケーラブル

3. **ノードアクセスパターンの `.get()` 使い分け**
   - 計画では `state["field"]` への一律変更を想定していたが、TypedDict `total=False` により未設定キーの KeyError リスクが判明
   - グラフのトポロジカル順序を分析し、以下の基準で使い分け:
     - `state["field"]`: 先行ノードが必ず設定するフィールド（例: `acid`）
     - `state.get("field", default)`: 条件分岐やリトライで未設定の可能性があるフィールド（例: `messages`, `error`）

4. **テスト更新**
   - `FirstMessageState(acid="xxx")` → `{"acid": "xxx"}` の dict リテラルに変更
   - `SourceState` は dataclass のため呼び出し側の変更不要

**検証結果:** 119件全パス、ruff/mypy エラー 0件

**教訓:**
- **フレームワーク推奨を軽視しない**。BaseModel の「属性アクセスが便利」という表面的なメリットで公式推奨を逸脱した結果、制限事項が後から顕在化した
- **TypedDict `total=False` の影響を設計段階で分析する**。デフォルト値がないことの影響はノード単体でなく、グラフ全体の実行順序から判断する必要がある
- **dataclass は BaseModel と同じインスタンス化構文**のため、ネスト構造の移行コストは低い。「変更コストが大きい」という懸念は杞憂だった
- **設計判断の撤回は早いほど良い**。Phase 4 → 4.5 で即修正できたのは、フェーズ間ゲートで問題を早期に検出できたため

---

## 5. 最終的なアーキテクチャ

### 5.1 依存構造

```
┌─────────────────────────────────────────────┐
│  Router (HTTP Layer)                         │
│  - FastAPI endpoints                         │
│  - Factory 経由で Use Case 取得              │
│  - HTTP レスポンス構築のみ                    │
├─────────────────────────────────────────────┤
│  Domain (Core Business Logic)                │
│  - Entity: FirstMessage                      │
│  - Value Objects: MessageStatus, Inventory   │
│  - Use Cases: Generate, Get                  │
│  - Gateway ABC: Source, LLM, Repository      │
│  ★ 他の層に一切依存しない                     │
├─────────────────────────────────────────────┤
│  Services        │  Infra         │  DB      │
│  - LangGraph     │  - LLM Client  │  - Dynamo│
│  - Nodes         │  - Source Impl  │  - Repo  │
│  ★ Domain に依存  │  ★ Domain に依存│  ★ 同上  │
└─────────────────────────────────────────────┘
```

### 5.2 データフロー（GET /messages）

```
Router
  → Factory.get_get_use_case()
    → GetFirstMessages.execute(acid)
      → MessageRepository.count_inventory(acid) → Inventory VO
      → [stock不足なら] GenerateFirstMessages.execute(acid)
        → graph.invoke() → Services レイヤー
          → SourceGateway.fetch() → 情報取得
          → LlmGateway.generate_messages() → LLM 呼び出し
          → Guardrail → リトライ判定
        ← FirstMessageState (グラフ結果)
        → _to_entity() → FirstMessage Entity リスト
        → MessageRepository.save_messages()
      → _select_messages() → リアルタイム優先ソート
      → MessageRepository.batch_update_status() → DISPLAYED に更新
    ← GetMessagesResult(messages, needs_background_generation)
  → HTTP Response (+ BackgroundTasks if needed)
```

---

## 6. 設計判断のまとめ

### 6.1 採用した判断

| 判断 | 理由 |
|------|------|
| `expire_at`（Entity）と `ttl`（DB）の分離 | `ttl` は DynamoDB 固有の epoch int。ドメインは人間可読な `expire_at` を使う |
| `Inventory` を frozen dataclass に | 在庫容量計算はビジネスルール。不変にすることで安全性を確保 |
| `SourceGateway` を共通 IF + ソース別 DTO | データ形状がソースごとに異なるが、`fetch()` + `parse_for_prompt()` のパターンは共通 |
| Use Case が `FirstMessageState → FirstMessage` 変換を担当 | ワークフロー結果 → ドメインオブジェクトの変換はオーケストレーターの責務 |
| 各情報ソースを独立グラフノードに | LangGraph ファンアウトで自動並列化。テスト・デバッグ・拡張が容易 |
| Factory パターンで依存注入 | Use Case の生成を一箇所に集約。実装切替が容易 |
| TypedDict + dataclass ハイブリッド（State 定義） | LangGraph 公式推奨に準拠。ネスト構造でファンアウト時の書き込み安全性を構造的に保証 |
| SourceState ネスト構造の維持（フラット化の不採用） | 「1 ソース = 1 トップレベルキー」でソース追加時のスケーラビリティ確保。フラット化はキー爆発を招く |

### 6.2 不採用にした判断

| 判断 | 不採用理由 |
|------|-----------|
| GuardrailGateway | グラフのリトライループと不可分。Use Case から呼ばれる設計にならない |
| GuardrailResult Value Object | `list[FirstMessage] → list[FirstMessage]` のフィルタリングに専用ラッパー不要 |
| 単純 CRUD への Use Case 適用 | ステータス更新 PUT は直接 Repository 呼び出しで十分 |
| LangGraph State に Pydantic BaseModel | 中間ノード間でバリデーション不走、invoke 戻り値が dict。公式推奨外のため Phase 4.5 で TypedDict に再移行 |
| State のフラット化（TypedDict 移行時に検討） | ソース数 × フィールド数のキー爆発、命名規約依存の安全性。ネスト構造が構造的に優れる |

---

## 7. 困難だったポイントと対処法

### 7.1 「これはドメイン知識か、インフラ詳細か」の判定

**問題:** TTL 計算、在庫カウント、ガードレールなど、どの層に属するかの判断に迷った。

**対処法:**
- 「このルールが変わったとき、誰が変更を承認するか？」を問う
  - ビジネス担当が承認 → ドメイン（例: 在庫上限 6 件）
  - エンジニアが承認 → インフラ（例: DynamoDB の TTL 形式）
- 「このロジックが別のストレージに変わっても同じか？」を問う
  - 同じ → ドメイン（例: `expire_at` の概念）
  - 変わる → インフラ（例: `ttl` epoch int 変換）

### 7.2 ワークフロー状態と永続化エンティティの混同

**問題:** `FirstMessageState`（LangGraph 実行状態）と `FirstMessage`（永続化対象）のフィールドが重複し、1つの Entity にまとめたくなる誘惑があった。

**対処法:**
- ライフサイクルが異なるものは別の型にする
  - `FirstMessageState`: グラフ実行開始 → 完了で消滅（プロセス状態）
  - `FirstMessage`: 生成 → 保存 → 配信 → 期限切れ（ドメインライフサイクル）
- 変換は Use Case の責務として明示的に実装

### 7.3 既存テストの維持

**問題:** 内部構造を大きく変えながら既存テストを通し続ける必要があった。

**対処法:**
- フェーズ間でのスナップショット保存（ロールバック可能）
- 各フェーズで「外部から見える振る舞いは変えない」原則を厳守
- テストが内部実装に依存している箇所は、テスト自体も段階的に更新

### 7.4 State 型の 2 度の変更（TypedDict → BaseModel → TypedDict）

**問題:** Phase 4 で TypedDict → BaseModel に変更した際、全ノード関数の修正が必要だった。さらに Phase 4.5 で BaseModel → TypedDict に再移行し、もう一度全ノードを修正する必要があった。

**対処法（Phase 4: TypedDict → BaseModel）:**
- 事前に `grep` で影響箇所を網羅的に洗い出し
- テストファイルも含めて確認（`test_llm_client.py` が直接 state dict を使っていた）
- 一括置換ではなく、ノード単位で段階的に修正・テスト

**対処法（Phase 4.5: BaseModel → TypedDict）:**
- 設計書にノードごとの変更内容を具体的に列挙し、変更漏れを防止
- `total=False` の影響でグラフのトポロジカル順序を分析し、`state["field"]` vs `state.get("field", default)` を使い分け
- dataclass は BaseModel と同じインスタンス化構文のため SourceState の呼び出し側は変更不要

**反省:**
- フレームワーク公式推奨を事前に調査していれば、Phase 4 での BaseModel 採用を避け、2 度の変更を防げた
- 「便利さ」と「フレームワーク推奨」が衝突した場合、推奨に従うべき。特に LangGraph のようにノード間の State 受け渡しがフレームワーク管理下にある場合、非推奨の型はエッジケースで予期せぬ挙動を招く

### 7.5 TypedDict `total=False` と未設定キーの扱い

**問題:** Phase 4.5 で TypedDict に `total=False` を指定したところ、全フィールドがオプショナルになり、グラフ実行の初期段階では一部フィールドが未設定のため KeyError が発生した。

**対処法:**
- グラフのトポロジカル順序を分析し、各フィールドが「いつ設定されるか」を特定
- 先行ノードが必ず設定するフィールド → `state["field"]`（直接アクセス）
- 条件分岐やリトライで未設定の可能性があるフィールド → `state.get("field", default)`
- `fail_node.py` では `state.get("error") or "Unknown error"` で `None` と `""` の両方をカバー

**教訓:** TypedDict `total=False` の影響はフィールド単位ではなくグラフ全体の実行順序から判断する必要がある。設計段階で `.get()` が必要なフィールドを事前に洗い出すとスムーズ

---

## 8. プロセス上の学び

### 8.1 フェーズ間ゲートの有効性

各フェーズ完了後に「ユーザー検証 → 承認 → 次フェーズ」のゲートを設けた。

**効果:**
- 各フェーズの品質を保証（テスト全パス、ruff/mypy クリーン）
- フェーズ間の申し送り事項が次フェーズの設計判断に直結
- 「GuardrailGateway 不要」のような設計変更を早期に反映

### 8.2 申し送りの重要性

tasklist.md の各フェーズ末尾に「次フェーズへの申し送り」を記録した。

**実例:**
- Phase 2 → 3: 「`count_inventory()` が Inventory VO を返すようになったため、Use Case で直接使用可能」
- Phase 3 → 4: 「旧ラッパー `first_messages.py` は Router から参照されていない。削除可能」

### 8.3 タスク完全完了の原則

「フェーズ内の全タスクが完了するまで作業を継続すること」を徹底した。

**禁止ルール:**
- 「時間の都合により別タスクとして実施予定」は禁止
- 「実装が複雑すぎるため後回し」は禁止
- 未完了タスク `[ ]` を残したままフェーズを終了しない

**唯一のスキップ許可:** 技術的理由でタスク自体が不要になった場合（理由明記必須）

### 8.4 ドキュメント更新タイミング

Phase 6 でドキュメントを一括更新したが、**各フェーズ完了時に同時更新すべきだった**。最終フェーズでの大量更新は負荷が高く、漏れのリスクもある。

### 8.5 設計判断の早期撤回

Phase 4 で採用した BaseModel を Phase 4.5 で TypedDict に再移行した。**問題の検出から修正完了まで同日で完了**できたのは、以下の仕組みが機能したため:

- フェーズ間ゲートでの検証時に LangGraph 公式推奨との乖離を検出
- アイデアファイル（`docs/ideas/`）で代替案を比較検討し、判断根拠を文書化
- steering フォルダで計画→設計→タスクリストを作成し、変更漏れなく実行

**教訓:** 設計判断の撤回を恐れない。「前フェーズで決めたから」という理由で不適切な判断を維持するより、早期に修正するほうがコストが低い。ただし撤回の理由と代替案の比較は文書化し、同じ判断ミスを繰り返さないようにする。

---

## 9. 本番適用時の推奨事項

### 9.1 事前準備

1. **原本のスナップショット保存**を最初に行う（Phase 0）
2. **既存テストの充実度を確認**。テストが薄い場合は先にテストを追加してからリファクタリングに着手
3. **依存関係の可視化**。import 関係を図にして問題箇所を特定

### 9.2 フェーズ順序の遵守

```
Phase 1: Domain 層定義（Entity, VO, Constants）
  → 最も安全。外部インターフェース変更なし
  → ここでドメインの言語を確立する

Phase 2: Gateway/Repository IF 定義 + アダプター接続
  → データフロー不変。インターフェースの配置のみ変更
  → 「インターフェースの利用者は誰か」を事前に明確にする

Phase 3: Use Case 導入 + Router 薄型化
  → 最もインパクトが大きいが、Phase 1-2 の基盤があるため安全
  → Router のビジネスロジックを Use Case に移動

Phase 4: 全体最適化
  → テスト補強、パターン定型化、不要コード削除
```

### 9.3 リスク管理

| 対策 | 方法 |
|------|------|
| ロールバック可能性 | 各フェーズでスナップショット + git tag |
| 回帰テスト | フェーズ完了条件に既存テスト全パスを含める |
| フェーズ間ゲート | 検証結果を報告し、承認後に次フェーズ |
| 影響範囲の把握 | `grep` で import 関係を事前洗い出し |

### 9.4 本プロジェクト固有の知見

- **LangGraph のグラフ状態（TypedDict/dataclass）はドメイン Entity とは別物**。混同しないよう型を分ける
- **DynamoDB の `ttl` はインフラ詳細**。ドメインは `expire_at` で扱い、Repository アダプターが変換する
- **ガードレール等、ワークフローと不可分な処理は無理に Gateway 化しない**
- **LangGraph State はフレームワーク公式推奨に従う**（TypedDict > dataclass > BaseModel）。表面的な便利さで推奨を逸脱すると、制限事項が後から顕在化する
- **ネスト構造（TypedDict + dataclass）はファンアウト時の並列書き込み安全性を構造的に保証する**。フラット化はソース増加に伴うキー爆発を招く
- **State 型の変更は全ノード＋テストに波及する**。フレームワーク推奨を事前調査し、型選定は最初に正しく行う

---

## 10. Before / After 比較

| 観点 | Before (Phase 0) | After (Phase 4) |
|------|-------------------|------------------|
| 依存方向 | 循環・逆依存あり | 全レイヤー → Domain |
| ビジネスロジック | Router・DB・Services に散在 | Domain Use Case に集約 |
| 型安全性 | `dict[str, Any]` 中心 | Entity/VO + TypedDict/dataclass |
| テスタビリティ | 結合度高く単体テスト困難 | 各レイヤー独立テスト可能 |
| 拡張性 | 新ソース追加時に複数箇所変更 | Gateway 実装 + ノード + エッジ 2本 |
| Router のコード量 | 200+ 行（ロジック混在） | 100 行以下（HTTP 処理のみ） |
| テストカバレッジ | 約 60% | 89% |
| マジックナンバー | 0, 1, 2 が散在 | MessageStatus Enum |

---

## 11. 参考資料

| ドキュメント | 場所 |
|-------------|------|
| リファクタリング計画書 | `docs/ideas/20260321-clean-architecture-refactoring-plan.md` |
| タスクリスト + 振り返り | `.steering/20260321-clean-architecture-refactoring/tasklist.md` |
| TypedDict 移行アイデアファイル | `docs/ideas/20260322-langgraph-state-typeddict-migration.md` |
| TypedDict 移行 steering | `.steering/20260322-langgraph-state-typeddict-migration/` |
| アーキテクチャ設計書 | `docs/core/architecture.md` |
| 各フェーズのスナップショット | `phases/phase-{0..4}-*/` |
| git タグ | `phase-0-original`, `phase-1-domain`, `phase-2-interfaces`, `phase-3-integration`, `phase-4-optimization` |
