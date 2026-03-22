# 要求内容

## 概要

現在 Pydantic BaseModel で定義している `FirstMessageState` / `SourceState` を、LangGraph 公式推奨の TypedDict + dataclass 構成に移行する。ファンアウト/ファンインの安全性を暗黙の契約から明示的な型定義に引き上げる。

## 背景

Phase 4 で TypedDict → Pydantic BaseModel に変更したが、以下の課題が判明した:

1. **LangGraph 公式推奨との乖離**: 公式は TypedDict > dataclass > BaseModel の優先順位を推奨
2. **BaseModel 固有の制限**: `graph.invoke()` の戻り値が dict、中間ノード間でバリデーション不走、デバッグ困難
3. **不要なパフォーマンスコスト**: 再帰バリデーションのオーバーヘッド（LLM呼び出しに比べ微小だが不要）
4. **BaseModel 採用の当初動機が薄い**: 中間ノード間でバリデーション不走のため型安全性の恩恵が限定的

## 実装対象の機能

### 1. SourceState の dataclass 化

- `src/api/v1/services/state.py` の `SourceState` を `BaseModel` → `@dataclass` に変更
- フィールド定義は同一（`acid: str`, `information: Any`）
- 属性アクセス（`.acid`, `.information`）を維持

### 2. FirstMessageState の TypedDict 化

- `src/api/v1/services/state.py` の `FirstMessageState` を `BaseModel` → `TypedDict` に変更
- `total=False` でフィールドをオプショナルに（LangGraph のノード戻り値は部分更新）

### 3. ノード関数のアクセスパターン変更

- トップレベルフィールド: `state.field` → `state["field"]`
- ネストフィールド: `state.user_attributes.information` → `state["user_attributes"].information`
- 戻り値は変更不要（既に `dict` を返している）

### 4. テスト更新

- State 初期化: `FirstMessageState(acid="xxx")` → `{"acid": "xxx"}` 等の dict リテラルに変更
- SourceState: `SourceState(acid="xxx", information=data)` は dataclass のため変更不要

## 受け入れ条件

### State 定義

- [x] `SourceState` が `@dataclass` で定義されている
- [x] `FirstMessageState` が `TypedDict` で `total=False` で定義されている
- [x] `SourceState` のフィールドにデフォルト値がある（`acid: str = ""`, `information: Any = field(default_factory=list)`）
- [x] `state.py` から `pydantic` の import が除去されている

### ノード互換性

- [x] 全ノード（12ファイル）が `state["field"]` でトップレベルフィールドにアクセスする
- [x] ネストアクセス `state["user_attributes"].information` が動作する
- [x] 全ノードの戻り値（`dict`）は変更なし

### グラフ動作

- [x] ファンアウト（fetch_user_attributes / fetch_longterm_memory の並列実行）が正常に動作する
- [x] ファンイン（evaluate_fetch_results への合流）が正常に動作する
- [x] リトライループ（next_round → make_first_messages_all）が正常に動作する

### テスト・品質

- [x] 既存テストが全パスする（`uv run pytest`）
- [x] `uv run ruff check .` でリントエラー 0件
- [x] `uv run mypy .` で型エラー 0件

## 成功指標

- LangGraph 公式推奨の TypedDict + dataclass 構成に準拠
- 全テストがパスし、リント・型チェックがクリーン
- ノードのアクセスパターン変更漏れが 0件

## スコープ外

以下はこのフェーズでは実装しません:

- Reducer の追加（現時点ではファンアウトノードが互いに異なるフィールドのみ返すため不要）
- `information: Any` の型付け強化（ソースごとの型定義は別タスク）
- グラフ構造の変更（ノード追加・削除は行わない）
- LangGraph checkpointer の導入

## 参照ドキュメント

- `docs/ideas/20260322-langgraph-state-typeddict-migration.md` - アイデアファイル（本計画の元ドキュメント）
- `docs/core/architecture.md` - アーキテクチャ設計書
- `docs/core/development-guidelines.md` - 開発ガイドライン
