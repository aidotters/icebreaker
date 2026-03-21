# 設計書

## アーキテクチャ概要

Service レイヤー内の状態定義（`state.py`）を TypedDict から Pydantic BaseModel に変更し、ネストされた `SourceState` モデルでソース情報を型安全に管理する。変更は Service レイヤー内に閉じ、レイヤー間の依存方向（router → services → infra）は維持される。

```
FirstMessageState (BaseModel)
├── acid: str
├── user_attributes: SourceState  ← ネスト構造
│   ├── acid: str
│   └── information: Any (default: [])
├── longterm_memory: SourceState  ← ネスト構造
│   ├── acid: str
│   └── information: Any (default: [])
├── prompt: str
├── messages: list[dict]
├── accumulated_messages: list[dict]
├── retry_count: int
├── error: str
└── is_success: bool
```

## コンポーネント設計

### 1. SourceState モデル（新規）

**責務**:
- ソース（user_attributes / longterm_memory）の情報を型安全に保持
- `acid` と `information` の2フィールドのみ

**実装の要点**:
- `information` は `Any` 型で `Field(default_factory=list)` を使用
- 最小限のモデル。バリデーションロジックは持たせない

### 2. FirstMessageState（変更）

**責務**:
- LangGraph グラフの状態を型安全に保持

**実装の要点**:
- `TypedDict` → `BaseModel` に変更
- `user_attributes` / `longterm_memory` の型を `dict` → `SourceState` に変更
- `SourceState` のデフォルト値として `SourceState(acid="")` を `default_factory` で提供
- LangGraph は `StateGraph(FirstMessageState)` で BaseModel を受け付ける

### 3. 全ノード関数（変更）

**責務**:
- 各ノードの処理ロジック自体は変更なし。アクセスパターンのみ変更

**実装の要点**:
- `state["key"]` → `state.key` に変更
- `state.get("key", default)` → `state.key`（BaseModel のデフォルト値に依存）
- ソース情報: `state.get("user_attributes", {})` → `state.user_attributes.information`
- 戻り値は引き続き `dict` を返す（LangGraph の仕様）
- `user_attributes` / `longterm_memory` を返す際は `SourceState` インスタンスを dict に含める

### 4. グラフ実行ラッパー（変更）

**責務**:
- `first_messages.py` の `make_first_message_json` の初期 state 構築を調整

**実装の要点**:
- `{"acid": acid}` → `{"acid": acid}` のまま（LangGraph が BaseModel バリデーション時にデフォルト値を補完）
- `result.get("messages", [])` はそのまま（`.invoke()` の戻り値は dict）

## データフロー

### State 初期化 → グラフ実行 → 結果取得
```
1. Router が acid を取得
2. first_messages.py が {"acid": acid} で invoke
3. LangGraph が FirstMessageState にバリデーション → デフォルト値補完
4. 各ノードが state を BaseModel インスタンスとして受信、属性アクセスで操作
5. 各ノードが dict を返し、LangGraph が state をマージ更新
6. invoke() が dict を返却、first_messages.py が result["messages"] を取得
```

### ソース情報の取得フロー
```
1. fetch_user_attributes ノード: infra 経由でデータ取得
2. SourceState(acid=acid, information=取得データ) を生成
3. {"user_attributes": SourceState(...)} を返す
4. LangGraph が state.user_attributes を更新
5. parse_for_prompt ノード: state.user_attributes.information でアクセス
```

## エラーハンドリング戦略

### エラーハンドリングパターン

既存のグレースフルデグラデーション戦略を維持:
- 外部データ取得失敗時: `SourceState(acid=acid, information=[])` をデフォルトとして返却
- LLM 失敗時: プリセットフォールバック（変更なし）
- Pydantic バリデーションエラー: グラフ入力時のみ発生しうる。通常フローでは発生しない

## テスト戦略

### ユニットテスト
- `SourceState` のインスタンス生成とデフォルト値
- `FirstMessageState` のインスタンス生成とフィールド型
- 各ノード関数が BaseModel インスタンスを受け取り正常動作すること

### 統合テスト
- グラフ全体フロー（正常系）が BaseModel ベースで動作すること
- LLM 失敗時のフォールバックフローが動作すること
- リトライフローが動作すること

## 依存ライブラリ

新規ライブラリの追加は不要。`pydantic` は `pydantic-settings` の依存として既にインストール済み。

## ディレクトリ構造

変更されるファイル:
```
src/api/v1/
├── services/
│   ├── state.py                    # SourceState 追加、FirstMessageState を BaseModel 化
│   ├── graph.py                    # 変更なし（StateGraph は BaseModel を受容）
│   └── nodes/
│       ├── fetch_user_attributes.py    # dict → 属性アクセス、SourceState 返却
│       ├── fetch_longterm_memory.py    # dict → 属性アクセス、SourceState 返却
│       ├── evaluate_fetch_results.py   # dict → 属性アクセス
│       ├── parse_for_prompt.py         # dict → 属性アクセス、SourceState 経由
│       ├── make_first_messages_all.py  # dict → 属性アクセス
│       ├── evaluate_llm_results.py     # dict → 属性アクセス
│       ├── apply_guardrails.py         # dict → 属性アクセス
│       ├── decide_next_node.py         # dict → 属性アクセス
│       ├── next_round.py              # dict → 属性アクセス
│       ├── load_preset_first_messages.py  # 変更最小（state 読み取りなし）
│       ├── close_node.py              # dict → 属性アクセス
│       └── fail_node.py               # dict → 属性アクセス
├── first_messages.py               # invoke 引数の調整（必要に応じて）
tests/
├── test_graph.py                   # State 初期化の修正
├── test_api.py                     # State 初期化の修正（必要に応じて）
├── test_next_round_retry.py        # State 初期化の修正
└── (その他テストファイル)           # State 参照箇所の修正
```

## 実装の順序

1. `state.py` に `SourceState` を追加し `FirstMessageState` を BaseModel 化
2. `fetch_user_attributes` / `fetch_longterm_memory` ノードを修正（SourceState 返却）
3. `evaluate_fetch_results` / `parse_for_prompt` ノードを修正（SourceState 経由アクセス）
4. 残り全ノードのアクセスパターンを属性アクセスに変更
5. `first_messages.py` の invoke 引数を調整
6. テストコードを修正
7. ruff / mypy チェック

## パフォーマンス考慮事項

- Pydantic バリデーションのオーバーヘッドは微小（グラフ入力時の1回のみ）
- LLM 呼び出しのレイテンシ（数秒）に対し無視できるレベル

## 将来の拡張性

- 新しいソース追加時は `SourceState` 型のフィールドを `FirstMessageState` に追加するだけで対応可能
- `SourceState` にメソッドを追加して情報のパース・整形ロジックを持たせることも将来的に可能
