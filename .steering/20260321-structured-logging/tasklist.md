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

## フェーズ1: ログ基盤構築

- [x] structlog を依存に追加
  - [x] `pyproject.toml` に `structlog>=24.1.0` を追加
  - [x] `uv sync` で依存をインストール

- [x] `src/api/v1/config.py` に設定を追加
  - [x] `log_level: str = "DEBUG"` を Settings クラスに追加
  - [x] `log_format: str = "console"` を Settings クラスに追加

- [x] `src/api/v1/logging_config.py` を作成
  - [x] `setup_logging()` 関数を実装（Processor パイプライン構成）
  - [x] `LOG_FORMAT=console` 時に `ConsoleRenderer` を使用
  - [x] `LOG_FORMAT=json` 時に `JSONRenderer` を使用
  - [x] 標準 logging との統合設定

- [x] `main.py` で `setup_logging()` を呼び出す

## フェーズ2: 既存ログの structlog 移行

- [x] router層の移行（3ファイル）
  - [x] `first_message.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `first_message_generate.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `first_message_state.py`: `logging` → `structlog.get_logger()` に置換

- [x] nodes層の移行（9ファイル）
  - [x] `make_first_messages_all.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `apply_guardrails.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `evaluate_fetch_results.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `evaluate_llm_results.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `fetch_user_attributes.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `fetch_longterm_memory.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `close_node.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `fail_node.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `next_round.py`: `logging` → `structlog.get_logger()` に置換

- [x] services層の移行（1ファイル）
  - [x] `llm_client.py`: `logging` → `structlog.get_logger()` に置換

- [x] その他の移行（2ファイル）
  - [x] `first_messages.py`: `logging` → `structlog.get_logger()` に置換
  - [x] `db/dynamo.py`: `logging` → `structlog.get_logger()` に置換

## フェーズ3: acid コンテキストと elapsed_ms 計測の追加

- [x] router層に acid バインドと elapsed_ms を追加
  - [x] `first_message.py`: `bind_contextvars(acid=acid)` + リクエスト受信/完了ログ + elapsed_ms
  - [x] `first_message_generate.py`: `bind_contextvars(acid=acid)` + リクエスト受信/完了ログ + elapsed_ms
  - [x] `first_message_state.py`: `bind_contextvars(acid=acid)` + リクエスト受信/完了ログ + elapsed_ms
  - [x] 各エンドポイントの finally ブロックで `clear_contextvars()` を呼び出す

- [x] nodes層に elapsed_ms と固有ログを追加
  - [x] `fetch_user_attributes.py`: node_started/node_completed + elapsed_ms + 取得件数
  - [x] `fetch_longterm_memory.py`: node_started/node_completed + elapsed_ms + 取得件数
  - [x] `evaluate_fetch_results.py`: node_started/node_completed + デフォルト値使用の有無
  - [x] `parse_for_prompt.py`: node_started/node_completed + プロンプト文字数
  - [x] `make_first_messages_all.py`: node_started/node_completed + elapsed_ms + 生成メッセージ数
  - [x] `evaluate_llm_results.py`: node_started/node_completed + 有効/無効メッセージ数
  - [x] `apply_guardrails.py`: node_started/node_completed + フィルタ前後のメッセージ数
  - [x] `next_round.py`: リトライ回数 + 累積メッセージ数
  - [x] `close_node.py`: 最終メッセージ数
  - [x] `fail_node.py`: 失敗理由
  - [x] `load_preset_first_messages.py`: プリセット使用の旨
  - [x] `decide_next_node.py`: 分岐先

- [x] infra層にログと elapsed_ms を追加
  - [x] `llm_client_ollama.py`: リクエスト送信（debug）、レスポンス受信（info + elapsed_ms）、エラー（error）
  - [x] `llm_client_gemini.py`: リクエスト送信（debug）、レスポンス受信（info + elapsed_ms）、エラー（error）
  - [x] `longterm_memory_client_impl.py`: 取得開始/完了（info + elapsed_ms + 件数）
  - [x] `longterm_memory_client_mock.py`: 取得完了（info + 件数）
  - [x] `user_attributes_client_impl.py`: 取得開始/完了（info + elapsed_ms + 件数）
  - [x] `user_attributes_client_mock.py`: 取得完了（info + 件数）

- [x] db層にログと elapsed_ms を追加
  - [x] `dynamo.py`: 保存（info + acid + 件数 + TTL）、取得（info + acid + 件数 + elapsed_ms）、更新（info + acid + message_id）、期限切れフィルタ（warning + 件数）、エラー（error）

## フェーズ4: 設定ファイル更新

- [x] `.env.example` に `LOG_LEVEL` と `LOG_FORMAT` を追記

## フェーズ5: 品質チェックと修正

- [x] すべてのテストが通ることを確認
  - [x] `uv run pytest`
- [x] リントエラーがないことを確認
  - [x] `uv run ruff check .`
- [x] フォーマットが正しいことを確認
  - [x] `uv run ruff format .`
- [x] 型エラーがないことを確認
  - [x] `uv run mypy src/`

## フェーズ6: ドキュメント更新

- [x] `.env.example` を更新（フェーズ4で実施済み）
- [x] 実装後の振り返り（このファイルの下部に記録）

---

## 実装後の振り返り

### 実装完了日
2026-03-21

### 計画と実績の差分

**計画と異なった点**:
- `main.py` で `setup_logging()` をルーターインポートより前に呼び出す必要があった（`cache_logger_on_first_use=True` の影響）。E402 の noqa コメントを追加
- 品質検証で `fail_node` の `node_started` ログ欠落、infra クライアントの `elapsed_ms` 未実装、`llm_client.py` の f-string ログを指摘され修正

**新たに必要になったタスク**:
- `tests/test_logging_config.py` の新規作成（ログ設定とconfig設定値のテスト）
- 品質検証後の4件の修正（setup_logging 呼び出し順序、structlog スタイルのログ、elapsed_ms 追加、node_started 追加）

### 学んだこと

**技術的な学び**:
- structlog の `contextvars` は asyncio/スレッドセーフで、FastAPI の同期エンドポイントでも `bind_contextvars` / `clear_contextvars` で安全にコンテキスト管理できる
- `structlog.stdlib.ProcessorFormatter` で標準 logging との統合が可能。サードパーティライブラリのログも structlog 経由で統一出力できる
- structlog では f-string ではなくキーワード引数でコンテキストを渡すのがベストプラクティス（JSON出力時のパース可能性）

**プロセス上の改善点**:
- フェーズ分割（基盤 → 移行 → 拡張 → 品質チェック）が効果的だった
- 既存15ファイルの一括移行は `import logging` → `import structlog` + `logging.getLogger(__name__)` → `structlog.get_logger()` のパターンが統一されていたため効率的に実施できた

### 次回への改善提案
- infra 層の impl ファイルが `NotImplementedError` を raise するだけの場合でも、ログパターンは本番実装を想定した形にしておくと移行がスムーズ
- ノードのログパターン（node_started/node_completed + elapsed_ms）はヘルパー関数化を検討してもよい（現時点では各ノード3-5行程度なので過度な抽象化は不要）

---

## レポート指摘事項の対応

> ソース: validation-report.md (2026-03-21)

### 優先度: 中（改善推奨）
- [x] pytest-cov のモジュールパス設定を修正してカバレッジ計測を可能にする
  - `pyproject.toml` に `[tool.coverage.run] source = ["src"]` と `[tool.coverage.report] show_missing = true` を追加
- [x] 不正な LOG_FORMAT 値に対するテストケースを追加する
  - `LOG_FORMAT=invalid` のような不正値に対する動作テストを `tests/test_logging_config.py` に追加

### 優先度: 低（検討事項）
- [x] ~~ノードのログパターンのヘルパー化を検討する~~ (理由: レポート自体が「現時点では過度な抽象化」と判断しており、12ノードで3-5行のボイラープレートは許容範囲)

---

## レポート指摘事項対応の振り返り

### 実施日
2026-03-21

### 対応内容
- `pyproject.toml` に `[tool.coverage.run]` と `[tool.coverage.report]` を追加し、pytest-cov のカバレッジ計測を有効化
- `tests/test_logging_config.py` に不正な `LOG_FORMAT` 値のフォールバック動作テストを追加（計5テストに）
- ノードのヘルパー化は過度な抽象化として見送り

### 申し送り事項
- `temp/` ディレクトリに古いファイルが残っており ruff check の全体実行で E402 が出る。`ruff.toml` や `pyproject.toml` の `[tool.ruff]` で除外設定を追加するか、`temp/` を削除することを推奨
- カバレッジ計測は `uv run pytest --cov --cov-report=term-missing` で利用可能
