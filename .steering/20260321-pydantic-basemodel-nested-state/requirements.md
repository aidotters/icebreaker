# 要求内容

## 概要

現在 TypedDict で定義されている `FirstMessageState` を Pydantic BaseModel の2重構造（`SourceState` + `FirstMessageState`）に変更し、型安全性とバリデーションを強化する。

## 背景

- `FirstMessageState` が `TypedDict` のフラットな辞書構造で、元のコードベースにあった Pydantic BaseModel の2重構造（SourceState を内包する設計）が失われている
- ソース毎の情報（`user_attributes`, `longterm_memory`）が `dict` として直接保持されており、型安全性が低い
- Pydantic BaseModel によるバリデーション・型チェックの恩恵を受けられていない

## 実装対象の機能

### 1. SourceState モデルの追加

- `src/api/v1/services/state.py` に `SourceState(BaseModel)` を定義
- `acid` と `information` フィールドを持つ（`information` のデフォルトは空リスト）

### 2. FirstMessageState の BaseModel 化

- `TypedDict` から `BaseModel` に変更
- `user_attributes` / `longterm_memory` フィールドを `SourceState` 型に変更
- その他のフィールド（`messages`, `accumulated_messages`, `prompt` 等）はトップレベルに維持

### 3. 全ノードのアクセスパターン変更

- 辞書アクセス `state["key"]` / `state.get("key")` を属性アクセス `state.key` に変更
- ソース情報へのアクセスを `state.user_attributes.information` 等の SourceState 経由に変更

### 4. LangGraph との互換性対応

- `StateGraph(FirstMessageState)` が BaseModel で動作することを確認
- ノード関数の戻り値は引き続き `dict` を返す（LangGraph の仕様）
- `compiled_graph.invoke()` の引数・戻り値のハンドリングを調整

## 受け入れ条件

### SourceState モデル

- [x] `SourceState` が `BaseModel` を継承し、`acid: str` と `information: Any`（デフォルト: 空リスト）を持つ
- [x] `SourceState(acid="test", information=[1,2,3])` でインスタンス生成が成功する
- [x] `SourceState(acid="test")` で `information` が空リストになる

### FirstMessageState

- [x] `FirstMessageState` が `BaseModel` を継承している
- [x] `user_attributes` と `longterm_memory` が `SourceState` 型である
- [x] `messages`, `accumulated_messages` がトップレベルに `list[dict]` 型で存在する
- [x] `prompt`, `retry_count`, `error`, `is_success` がトップレベルに存在する

### ノード互換性

- [x] 全13ノード（fetch_user_attributes, fetch_longterm_memory, evaluate_fetch_results, parse_for_prompt, make_first_messages_all, evaluate_llm_results, apply_guardrails, decide_next_node, next_round, load_preset_first_messages, close_node, fail_node）が属性アクセスで state を操作する
- [x] 全ノードの戻り値が `dict` のままである（LangGraph 互換性維持）
- [x] fetch ノードが `SourceState` インスタンスを含む dict を返す

### LangGraph 互換性

- [x] `StateGraph(FirstMessageState)` が正常にコンパイルされる
- [x] `compiled_graph.invoke({"acid": "test_acid"})` が正常に実行される
- [x] グラフ全体フロー（正常系・フォールバック系）が動作する

### テスト

- [x] 既存テストが全て通る（修正後）
- [x] `uv run ruff check .` がエラーなし
- [x] `uv run mypy src/` がエラーなし

## 成功指標

- 全既存テストがパスする
- state アクセスが全て属性アクセスに統一される
- SourceState によりソース情報の構造が型で保証される

## スコープ外

以下はこのフェーズでは実装しない:

- profile / dice ソースの追加
- generate_n / pick_n によるソース毎の生成数制御
- model_validator による防御的バリデーション
- candidates / accepted の SourceState への移動
- parse_info モジュールの実装

## 参照ドキュメント

- `docs/ideas/20260321-pydantic-basemodel-nested-state.md` - アイデアファイル
- `docs/core/architecture.md` - アーキテクチャ設計書
- `docs/core/development-guidelines.md` - 開発ガイドライン
