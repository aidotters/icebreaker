# タスクリスト

## タスク完全完了の原則

**このファイルの全タスクが完了するまで作業を継続すること**

### 必須ルール
- **全てのタスクを`[x]`にすること**
- 「時間の都合により別タスクとして実施予定」は禁止
- 「実装が複雑すぎるため後回し」は禁止
- 未完了タスク（`[ ]`）を残したまま作業を終了しない

### 実装可能なタスクのみを計画
- 計画段階で「実装可能なタスク」のみをリストアップ
- 「将来やるかもしれないタスク」は含めない
- 「検討中のタスク」は含めない

### タスクスキップが許可される唯一のケース
以下の技術的理由に該当する場合のみスキップ可能:
- 実装方針の変更により、機能自体が不要になった
- アーキテクチャ変更により、別の実装方法に置き換わった
- 依存関係の変更により、タスクが実行不可能になった

スキップ時は必ず理由を明記:
```markdown
- [x] ~~タスク名~~（実装方針変更により不要: 具体的な技術的理由）
```

### タスクが大きすぎる場合
- タスクを小さなサブタスクに分割
- 分割したサブタスクをこのファイルに追加
- サブタスクを1つずつ完了させる

---

## フェーズ1: State 定義の変更

- [x] `src/api/v1/services/state.py` の `SourceState` を `BaseModel` → `@dataclass` に変更
  - [x] `from dataclasses import dataclass, field` を追加
  - [x] `from typing import Any` を維持
  - [x] `@dataclass` デコレータを付与
  - [x] `information: Any = field(default_factory=list)` に変更
  - [x] `acid: str = ""` を維持

- [x] `src/api/v1/services/state.py` の `FirstMessageState` を `BaseModel` → `TypedDict` に変更
  - [x] `from typing_extensions import TypedDict` を追加
  - [x] `class FirstMessageState(TypedDict, total=False):` に変更
  - [x] フィールドからデフォルト値を除去（TypedDict はデフォルト値を持たない）
  - [x] `pydantic` の import を除去

## フェーズ2: ノード関数のアクセスパターン変更

- [x] `fetch_user_attributes.py`: `state.acid` → `state["acid"]`
- [x] `fetch_longterm_memory.py`: `state.acid` → `state["acid"]`
- [x] `evaluate_fetch_results.py`: `state.user_attributes` → `state["user_attributes"]`, `state.longterm_memory` → `state["longterm_memory"]`
- [x] `parse_for_prompt.py`: `state.user_attributes.information` → `state["user_attributes"].information`, `state.longterm_memory.information` → `state["longterm_memory"].information`
- [x] `make_first_messages_all.py`: `state.prompt` → `state.get("prompt", "")`
- [x] `evaluate_llm_results.py`: `state.messages` → `state.get("messages", [])`, `state.error` → `state.get("error", "")`
- [x] `apply_guardrails.py`: `state.messages` → `state.get("messages", [])`
- [x] `decide_next_node.py`: `.get()` でデフォルト値付きアクセスに変更
- [x] `next_round.py`: `.get()` でデフォルト値付きアクセスに変更
- [x] `close_node.py`: `.get()` でデフォルト値付きアクセスに変更
- [x] `fail_node.py`: `state.error` → `state.get("error")`
- [x] `load_preset_first_messages.py`: state からのフィールド読み取りなし確認済み（変更不要）

## フェーズ3: テスト更新

- [x] `tests/test_graph.py`: `FirstMessageState(...)` → dict リテラルに変更（全箇所）
- [x] `tests/test_next_round_retry.py`: `FirstMessageState(...)` → dict リテラルに変更（全箇所）
- [x] `tests/test_llm_client.py`: `FirstMessageState(...)` → dict リテラルに変更（全箇所）

## フェーズ4: 品質チェックと修正

- [x] すべてのテストが通ることを確認
  - [x] `uv run pytest` — 119 passed
- [x] リントエラーがないことを確認
  - [x] `uv run ruff check .` — All checks passed
- [x] 型エラーがないことを確認
  - [x] `uv run mypy .` — no issues found in 72 source files
- [x] アクセスパターン変更漏れがないことを確認
  - [x] `state.` の属性アクセスがノード内に残っていないことを確認済み（`.get()` のみ）

## フェーズ5: ドキュメント更新

- [x] 実装後の振り返り（このファイルの下部に記録）

---

## 実装後の振り返り

### 実装完了日
2026-03-22

### 計画と実績の差分

**計画と異なった点**:
- 計画では `state["field"]` への一律変更を想定していたが、TypedDict に `total=False` を指定したことで未設定キーへの KeyError リスクが発生。グラフの実行順序を分析し、`state["field"]`（先行ノードが必ず設定するフィールド）と `state.get("field", default)`（初回未設定の可能性があるフィールド）を使い分ける方針に変更した
- `fail_node.py` は `state.get("error") or "Unknown error"` で `None` と `""` の両方をフォールバックするパターンを採用

**新たに必要になったタスク**:
- なし。計画通りに完了

### 学んだこと

**技術的な学び**:
- TypedDict + `total=False` はフィールドのデフォルト値を持たないため、LangGraph の部分更新パターンでは `.get()` でのフォールバックが必須
- `state["field"]` vs `state.get("field", default)` の使い分け基準: グラフのトポロジカル順序で「先行ノードが必ず設定する」フィールドは直接アクセス、「条件分岐やリトライで未設定の可能性がある」フィールドは `.get()` を使う
- dataclass は BaseModel と同じインスタンス化構文のため、SourceState の呼び出し元は変更不要だった

**プロセス上の改善点**:
- 設計書の「ノード関数のアクセスパターン変更」が具体的で、変更漏れなく実装できた
- タスクリストのフェーズ分けが適切で、依存関係順に実装を進められた

### 次回への改善提案
- TypedDict 移行時は `total=False` の影響を設計段階で明記し、`.get()` が必要なフィールドを事前に洗い出すとスムーズ
- 計画のアクセスパターン変更リストに「直接アクセス or .get()」の判断を含めるとよい
