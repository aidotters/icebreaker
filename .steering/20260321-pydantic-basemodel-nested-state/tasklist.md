# タスクリスト

## タスク完了の原則

**このファイルの全タスクが完了するまで作業を継続すること**

### 必須ルール
- **全てのタスクを`[x]`にすること**
- 「時間の都合により別タスクとして実施予定」は禁止
- 「実装が複雑すぎるため後回し」は禁止
- 未完了タスク（`[ ]`）を残したまま作業を終了しない

### タスクスキップが許可される唯一のケース
以下の技術的理由に該当する場合のみスキップ可能:
- 実装方針の変更により、機能自体が不要になった
- アーキテクチャ変更により、別の実装方法に置き換わった

スキップ時は必ず理由を明記:
```markdown
- [x] ~~タスク名~~（実装方針変更により不要: 具体的な技術的理由）
```

---

## フェーズ1: State モデル定義の変更

- [x] `state.py` に `SourceState(BaseModel)` を追加
  - [x] `acid: str` フィールド
  - [x] `information: Any = Field(default_factory=list)` フィールド
- [x] `FirstMessageState` を `TypedDict` から `BaseModel` に変更
  - [x] `acid: str` フィールド
  - [x] `user_attributes: SourceState = Field(default_factory=lambda: SourceState(acid=""))` フィールド
  - [x] `longterm_memory: SourceState = Field(default_factory=lambda: SourceState(acid=""))` フィールド
  - [x] `prompt: str = ""` フィールド
  - [x] `messages: list[dict] = Field(default_factory=list)` フィールド
  - [x] `accumulated_messages: list[dict] = Field(default_factory=list)` フィールド
  - [x] `retry_count: int = 0` フィールド
  - [x] `error: str = ""` フィールド
  - [x] `is_success: bool = False` フィールド

## フェーズ2: ノードのアクセスパターン変更

- [x] `fetch_user_attributes.py` を修正
  - [x] `state["acid"]` → `state.acid`
  - [x] 戻り値で `SourceState(acid=acid, information=attributes)` を返す
- [x] `fetch_longterm_memory.py` を修正
  - [x] `state["acid"]` → `state.acid`
  - [x] 戻り値で `SourceState(acid=acid, information=memory)` を返す
- [x] `evaluate_fetch_results.py` を修正
  - [x] `state.get()` → `state.user_attributes` / `state.longterm_memory` の属性アクセス
- [x] `parse_for_prompt.py` を修正
  - [x] `state.get()` → `state.user_attributes.information` / `state.longterm_memory.information` の属性アクセス
- [x] `make_first_messages_all.py` を修正
  - [x] `state.get("prompt", "")` → `state.prompt`
- [x] `evaluate_llm_results.py` を修正
  - [x] `state.get()` → 属性アクセス
- [x] `apply_guardrails.py` を修正
  - [x] `state.get("messages", [])` → `state.messages`
- [x] `decide_next_node.py` を修正
  - [x] `decide_after_llm_eval`: `state.get()` → 属性アクセス
  - [x] `decide_after_guardrails`: `state.get()` → 属性アクセス
- [x] `next_round.py` を修正
  - [x] `state.get()` → 属性アクセス
- [x] `load_preset_first_messages.py` を修正
  - [x] state 読み取りがある場合は属性アクセスに変更（state読み取りなし、変更不要）
- [x] `close_node.py` を修正
  - [x] `state.get()` → 属性アクセス
- [x] `fail_node.py` を修正
  - [x] `state.get()` → 属性アクセス

## フェーズ3: エントリポイント・グラフの調整

- [x] `first_messages.py` の `make_first_message_json` を確認・調整
  - [x] `invoke()` の引数が BaseModel バリデーションを通ることを確認（変更不要）
  - [x] `result.get("messages", [])` の戻り値処理を確認（invoke は dict を返す、変更不要）
- [x] `graph.py` の `StateGraph(FirstMessageState)` が BaseModel で動作することを確認（変更不要）

## フェーズ4: テストの修正

- [x] `test_graph.py` の State 初期化・アクセスを修正
- [x] `test_api.py` の State 関連箇所を修正（変更不要: APIテストはグラフ経由で実行されるため直接のState操作なし）
- [x] `test_next_round_retry.py` の State 初期化・アクセスを修正
- [x] その他テストファイルの State 参照箇所を修正（変更不要: test_dynamo等はState非依存）

## フェーズ5: 品質チェックと修正

- [x] すべてのテストが通ることを確認
  - [x] `uv run pytest` (86 passed)
- [x] リントエラーがないことを確認
  - [x] `uv run ruff check .` (All checks passed)
- [x] 型エラーがないことを確認
  - [x] `uv run mypy src/` (Success: no issues found in 48 source files)

---

## 実装後の振り返り

### 実装完了日
2026-03-21

### 計画と実績の差分

**計画と異なった点**:
- `test_llm_client.py` にも dict で直接ノード関数を呼び出しているテストがあり、修正が必要だった（フェーズ4のスコープ外として見落とし）
- `evaluate_fetch_results` でデフォルト値設定時も SourceState でラップする必要があった（設計書では明示されていなかった）
- `load_preset_first_messages.py` は state を一切読み取っていないため変更不要だった

**新たに必要になったタスク**:
- `test_llm_client.py` の State 修正
- `docs/core/` 4ファイル（repository-structure, development-guidelines, functional-design, glossary）の TypedDict → BaseModel 記述更新
- `CLAUDE.md` の state.py 説明更新
- アイデアファイルのステータス更新

**技術的理由でスキップしたタスク**:
- なし（全タスク完了）

### 学んだこと

**技術的な学び**:
- LangGraph の `StateGraph` は Pydantic BaseModel をそのまま受け付け、invoke の引数は dict でも BaseModel でもよい
- BaseModel 化すると全フィールドにデフォルト値があるため、ノードの `.get("key", default)` パターンが不要になりコードが簡潔になる
- SourceState でネスト化することで、`information` へのアクセスが `state.user_attributes.information` と型安全に表現できる

**プロセス上の改善点**:
- 全ノードを一括で属性アクセスに変更し、テストも同時に修正する方針が効率的だった
- テストの直接的な dict 渡しを全テストファイルで網羅的にチェックする必要がある

### 次回への改善提案
- テスト修正対象のスキャンを事前に行い、tasklist に明示的に含めるべき（grep で `state =` や `state["` を検索）
- SourceState に将来メソッドを追加する場合は、parse_for_prompt のアクセスパターンも見直す必要がある
