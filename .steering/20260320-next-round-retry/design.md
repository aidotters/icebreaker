# 設計書

## アーキテクチャ概要

既存のLangGraph StateGraphに `next_round` ノードと条件分岐エッジを追加する。LLM呼び出し・評価・Guardrailは既存ノードをループで再利用し、`next_round` はメッセージ累積とリトライカウンタ管理のみを担当する。Service レイヤー内の変更のみで完結し、Router・Infrastructure・Data レイヤーへの影響はない。

```mermaid
graph TD
    Start(("__start__")) --> FUA[fetch_user_attributes]
    Start --> FLM[fetch_longterm_memory]
    FUA --> EFR[evaluate_fetch_results]
    FLM --> EFR
    EFR --> PFP[parse_for_prompt]
    PFP --> MFA[make_first_messages_all]
    MFA --> ELR[evaluate_llm_results]
    ELR -->|is_success=true| AG[apply_guardrails]
    ELR -->|error| FN[fail_node]
    ELR -->|fallback| LP[load_preset]
    AG -->|accumulated >= 3 or retry >= 2| CN[close_node]
    AG -->|accumulated < 3 and retry < 3| NR[next_round]
    NR --> MFA
    LP --> CN
    CN --> End(("__end__"))
    FN --> End
```

## コンポーネント設計

### 1. FirstMessageState（状態定義の拡張）

**ファイル**: `src/api/v1/services/state.py`

**責務**:
- リトライ回数を管理する `retry_count: int` フィールドを追加
- ラウンド間の有効メッセージを蓄積する `accumulated_messages: list[dict]` フィールドを追加

**実装の要点**:
- `TypedDict(total=False)` のため、初期値は未設定（`state.get("retry_count", 0)`、`state.get("accumulated_messages", [])` でアクセス）
- `messages` は各ラウンドの一時的なメッセージを保持（既存ノードが上書き）
- `accumulated_messages` はラウンドをまたいで累積される確定メッセージを保持

### 2. next_round ノード

**ファイル**: `src/api/v1/services/nodes/next_round.py`

**責務**:
- 現在の `messages`（Guardrail通過済み）を `accumulated_messages` に累積
- リトライカウンタをインクリメント

**実装の要点**:
- `accumulated = state.get("accumulated_messages", []) + state.get("messages", [])` で累積
- 返却値: `{"accumulated_messages": accumulated, "retry_count": current + 1}`
- LLM呼び出しやGuardrail適用は行わない（既存ノードに委譲）
- `messages` はクリアしない（次の `make_first_messages_all` が上書きする）

### 3. 条件分岐関数（apply_guardrails 後）

**ファイル**: `src/api/v1/services/nodes/decide_next_node.py`

**責務**:
- `apply_guardrails` 後に `close_node` か `next_round` かを判定

**実装の要点**:
- 新規関数 `decide_after_guardrails(state) -> str` を追加
- 累積数の算出: `len(accumulated_messages) + len(messages)`（現ラウンドの `messages` はまだ累積されていない）
- 条件: 累積数 `>= RETURN_COUNT` or `retry_count >= MAX_RETRY_COUNT` → `"close_node"`
- それ以外 → `"next_round"`

### 4. close_node の変更

**ファイル**: `src/api/v1/services/nodes/close_node.py`

**責務**:
- 既存の責務に加え、`accumulated_messages` と `messages` を統合して最終的な `messages` を構築

**実装の要点**:
- `final_messages = state.get("accumulated_messages", []) + state.get("messages", [])` で統合
- 統合後のメッセージにメタデータ（`message_id`, `source`, `status`）を付与
- リトライが発生しなかった場合（`accumulated_messages` が空）は既存動作と同一

### 5. グラフ定義の変更

**ファイル**: `src/api/v1/services/graph.py`

**責務**:
- `next_round` ノードの追加
- `apply_guardrails` → `close_node` の直接エッジを条件付きエッジに変更
- `next_round` → `make_first_messages_all` のエッジを追加（ループ構造）

**実装の要点**:
- `graph.add_node("next_round", next_round)` を追加
- `graph.add_edge("apply_guardrails", "close_node")` を削除し、`graph.add_conditional_edges("apply_guardrails", decide_after_guardrails, {"close_node": "close_node", "next_round": "next_round"})` に変更
- `graph.add_edge("next_round", "make_first_messages_all")` を追加（ループ）

### 6. 定数の追加

**ファイル**: `src/api/v1/services/constants.py`

**責務**:
- `MAX_RETRY_COUNT = 2` を追加

## データフロー

### リトライフロー
```
1. make_first_messages_all: LLMで5件生成 → messages に設定
2. evaluate_llm_results: 有効メッセージを評価 → is_success=True
3. apply_guardrails: NGワード・文字数でフィルタ → messages = 2件
4. decide_after_guardrails: accumulated(0) + messages(2) = 2 < RETURN_COUNT(3)
   かつ retry_count(0) < MAX_RETRY_COUNT(2) → next_round へ
5. next_round: accumulated_messages = [] + [2件] = [2件], retry_count = 1
6. make_first_messages_all: LLMで再度5件生成 → messages を上書き
7. evaluate_llm_results: 有効メッセージを評価 → is_success=True
8. apply_guardrails: フィルタ → messages = 3件
9. decide_after_guardrails: accumulated(2) + messages(3) = 5 >= RETURN_COUNT(3)
   → close_node へ
10. close_node: accumulated_messages(2件) + messages(3件) = 5件を統合、メタデータ付与
```

## エラーハンドリング戦略

### リトライ中のLLMエラー

- `make_first_messages_all` が例外をキャッチし `messages: []` を返す（既存動作）
- `evaluate_llm_results` が `is_success: False` を返す
- `decide_after_llm_eval` が `"load_preset"` に遷移（既存動作）
- リトライ中にLLMがエラーになった場合、`accumulated_messages` に蓄積済みのメッセージは `load_preset` → `close_node` の流れで保持される
- `close_node` で `accumulated_messages` + プリセットメッセージが統合される

### 最大リトライ到達時

- エラーではなく正常終了扱い
- `decide_after_guardrails` が `"close_node"` に遷移
- `close_node` で `accumulated_messages` + 最終ラウンドの `messages` を統合して返却
- ログに `logger.info()` でリトライ上限到達を記録

## テスト戦略

### ユニットテスト

- `next_round` ノード関数の入出力テスト
  - メッセージが `accumulated_messages` に累積される
  - `retry_count` がインクリメントされる
- `decide_after_guardrails` 関数のテスト
  - `accumulated + messages >= RETURN_COUNT` → `"close_node"`
  - `accumulated + messages < RETURN_COUNT` かつリトライ上限未到達 → `"next_round"`
  - `accumulated + messages < RETURN_COUNT` かつリトライ上限到達 → `"close_node"`
- `close_node` の変更テスト
  - `accumulated_messages` + `messages` が統合される
  - `accumulated_messages` が空の場合は既存動作と同一

### 統合テスト

- グラフ全体でリトライフローが正しく動作するテスト（モックLLM使用）
  - 1回目で3件以上: リトライなし
  - 1回目2件→2回目で3件以上: リトライ1回で停止
  - 2回リトライ後も3件未満: 上限で停止し取得分を返却

## 依存ライブラリ

新規ライブラリの追加は不要。

## ディレクトリ構造

```
src/api/v1/services/
├── state.py              # 変更: retry_count, accumulated_messages フィールド追加
├── graph.py              # 変更: next_round ノード・条件分岐・ループエッジ追加
├── constants.py          # 変更: MAX_RETRY_COUNT 追加
└── nodes/
    ├── next_round.py        # 変更: メッセージ累積・カウンタ管理の実装
    ├── decide_next_node.py  # 変更: decide_after_guardrails 関数追加
    └── close_node.py        # 変更: accumulated_messages との統合ロジック追加
```

## 実装の順序

1. `constants.py` に `MAX_RETRY_COUNT = 2` を追加
2. `state.py` に `retry_count: int` と `accumulated_messages: list[dict]` フィールドを追加
3. `decide_next_node.py` に `decide_after_guardrails` 関数を追加
4. `next_round.py` を実装（メッセージ累積 + カウンタインクリメント）
5. `close_node.py` を変更（`accumulated_messages` との統合）
6. `graph.py` を変更（ノード追加、条件分岐エッジ、ループエッジ）
7. テストの作成・実行
8. リント・型チェックの実行

## セキュリティ考慮事項

- リトライは `MAX_RETRY_COUNT` で上限制御されており、無限ループのリスクなし
- リトライ時も同一プロンプトを使用するため、プロンプトインジェクションの追加リスクなし

## パフォーマンス考慮事項

- 最悪ケースでLLM呼び出しが3回（初回+リトライ2回）になるため、レイテンシは最大3倍
- 大半のケースでは初回で3件以上取得でき、リトライは発生しない想定
- LLM APIコストもリトライ上限で制御

## 将来の拡張性

- `MAX_RETRY_COUNT` を定数化しているため、将来的に設定可能にするのが容易
- `next_round` のプロンプト最適化（前回失敗理由をプロンプトに反映）は、`next_round` ノードで `prompt` を更新するロジックを追加するだけで対応可能
