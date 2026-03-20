# タスクリスト

## 🚨 タスク完全完了の原則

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

## フェーズ1: 定数・状態定義の拡張

- [x] `constants.py` に `MAX_RETRY_COUNT = 3` を追加
- [x] `state.py` の `FirstMessageState` に `retry_count: int` フィールドを追加
- [x] `state.py` の `FirstMessageState` に `accumulated_messages: list[dict]` フィールドを追加

## フェーズ2: ノード・条件分岐の実装

- [x] `decide_next_node.py` に `decide_after_guardrails` 関数を追加
  - [x] `len(accumulated_messages) + len(messages) >= RETURN_COUNT` → `"close_node"` を返す
  - [x] `retry_count >= MAX_RETRY_COUNT` → `"close_node"` を返す
  - [x] 上記以外 → `"next_round"` を返す
- [x] `next_round.py` を実装
  - [x] `state["messages"]`（Guardrail通過済み）を `state["accumulated_messages"]` に累積
  - [x] `retry_count` をインクリメントして返却
  - [x] LLM呼び出しやGuardrail適用は行わない（既存ノードに委譲）
- [x] `close_node.py` を変更
  - [x] `accumulated_messages` + `messages` を統合して最終的な `messages` を構築
  - [x] `accumulated_messages` が空の場合は既存動作と同一であること

## フェーズ3: グラフ定義の変更

- [x] `graph.py` に `next_round` ノードを追加
- [x] `graph.py` の `apply_guardrails` → `close_node` 直接エッジを `add_conditional_edges` に変更
  - [x] `decide_after_guardrails` を条件関数として使用
  - [x] `"close_node"` と `"next_round"` の2つの遷移先を定義
- [x] `graph.py` に `next_round` → `make_first_messages_all` のエッジを追加（ループ）

## フェーズ4: テストの作成

- [x] `decide_after_guardrails` のユニットテスト
  - [x] `accumulated(2) + messages(1) = 3` → `"close_node"`
  - [x] `accumulated(0) + messages(0) = 0`、リトライ0回 → `"next_round"`
  - [x] `accumulated(1) + messages(1) = 2`、リトライ2回（上限到達） → `"close_node"`
- [x] `next_round` ノードのユニットテスト
  - [x] メッセージが `accumulated_messages` に累積される
  - [x] `retry_count` がインクリメントされる
- [x] `close_node` の変更テスト
  - [x] `accumulated_messages` + `messages` が統合される
  - [x] `accumulated_messages` が空の場合は既存動作と同一
- [x] グラフ統合テスト
  - [x] 1回目で3件以上: リトライなし
  - [x] 1回目2件→リトライで3件以上: リトライ後に停止
  - [x] 最大リトライ回数到達: 上限で停止し取得分を返却

## フェーズ5: 品質チェックと修正

- [x] すべてのテストが通ることを確認
  - [x] `uv run pytest`
- [x] リントエラーがないことを確認
  - [x] `uv run ruff check .`
- [x] 型エラーがないことを確認
  - [x] `uv run mypy src/`

## フェーズ6: ドキュメント更新

- [x] 実装後の振り返り（このファイルの下部に記録）

---

## 実装後の振り返り

### 実装完了日
2026-03-20

### 計画と実績の差分

**計画と異なった点**:
- 統合テスト `test_max_retry_stops_with_partial_messages` で、ガードレールを全パスさせると毎ラウンド1件ずつ累積されて `RETURN_COUNT` に先に到達してしまうため、`check_message` を `False` にしてガードレールで全除外するパターンに変更した
- `MAX_RETRY_COUNT` が設計書(2)とタスクリスト(3)で不一致があったが、タスクリストの3を採用した

**新たに必要になったタスク**:
- なし

### 学んだこと

**技術的な学び**:
- LangGraphのStateGraphでループ構造（`next_round` → `make_first_messages_all`）を実装する際、`add_conditional_edges` と `add_edge` の組み合わせで自然にループを表現できる
- TypedDict の `total=False` と `state.get(key, default)` の組み合わせにより、新しいフィールド追加時に既存コードへの影響を最小限に抑えられる

**プロセス上の改善点**:
- 設計書に明確なデータフロー図があったため、ノード間のデータ受け渡しの実装がスムーズだった

### 次回への改善提案
- 設計書とタスクリストの定数値（`MAX_RETRY_COUNT`）を統一すること
- 統合テストではガードレールの挙動も含めたシナリオ設計が重要（ガードレール通過数がリトライ判定に影響するため）

---

## レポート指摘事項対応の振り返り

### 対応完了日
2026-03-20

### 対応内容
- `MAX_RETRY_COUNT` を 3→2 に修正（要件書との整合）
- `decide_after_llm_eval` でリトライ中のLLM失敗時に `apply_guardrails` へ遷移させるロジック追加
- LLMエラー時の累積メッセージ保持を検証する統合テスト追加

### 設計判断
- LLM失敗時の分岐条件として `accumulated_messages` の有無（truthiness）を使用。初回LLM失敗（累積なし）は従来通り `load_preset` にフォールバック、リトライ中（累積あり）はリトライループ継続という挙動の分離が自然に実現できた
- `apply_guardrails` に空の `messages` を渡す形でリトライループに戻す設計。空リストのガードレール通過は副作用なく、`decide_after_guardrails` でリトライカウンタ判定に到達する

### 申し送り事項
- `MAX_RETRY_COUNT` の設計書（design.md）記載値は元々2で正しかった。初回実装時にタスクリストの3を採用したのが不整合の原因
- 要件書の受け入れ条件9（LLMエラー時のリトライカウンタインクリメント）について: 現実装では `next_round` ノードでインクリメントされるため、LLMエラー→空messages→ガードレール通過→`next_round`→インクリメントの流れで正しく機能する

---

## レポート指摘事項の対応

> ソース: acceptance-test-report.md (2026-03-20)

### 優先度: 高（FAIL修正）
- [x] `MAX_RETRY_COUNT` を `3` → `2` に変更し、要件書（最大2回）と整合させる
  - 対象: `src/api/v1/services/constants.py:10`
  - 設計書の `MAX_RETRY_COUNT = 2` が正。タスクリストの `3` は誤り
- [x] リトライ中のLLM例外時にリトライループを継続するようフロー制御を修正
  - 対象: `src/api/v1/services/nodes/decide_next_node.py`
  - `decide_after_llm_eval` で `is_success=False` かつ `error` なしの場合、リトライ中（`accumulated_messages` あり）なら `apply_guardrails` へ遷移させる
  - これにより `messages=[]` で `decide_after_guardrails` に到達し、`next_round` → リトライ継続
- [x] LLMエラー時の累積メッセージ保持を検証する統合テストを追加
  - 対象: `tests/test_next_round_retry.py`
  - リトライ中にLLM例外 → `accumulated_messages` が保持されてリトライ継続 → 最終的に結果返却
- [x] ~~`MAX_RETRY_COUNT` 変更に伴う既存テストの修正~~ (理由: テストが `MAX_RETRY_COUNT` 定数を直接参照しており値変更に自動追従。修正不要)
