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

## フェーズ1: インターフェース定義とインフラ層の構築

- [x] `src/api/v1/infra/llm/__init__.py` を作成（空ファイル）
- [x] `src/api/v1/infra/llm/llm_client_interface.py` を作成
  - [x] `LlmClientInterface(ABC)` クラスを定義
  - [x] `generate_messages(prompt: str) -> str` を `@abstractmethod` で定義
- [x] `src/api/v1/infra/llm/llm_client_gemini.py` を作成
  - [x] `LlmClientGemini(LlmClientInterface)` クラスを実装
  - [x] 現在の `services/llm_client.py` の `generate_messages()` ロジックを移行
  - [x] `SYSTEM_PROMPT` は `services/llm_client.py` からインポート
- [x] `src/api/v1/infra/llm/llm_client_ollama.py` を作成
  - [x] `LlmClientOllama(LlmClientInterface)` クラスを実装
  - [x] `ollama.Client` を使用し、`settings.ollama_base_url` で接続先を設定
  - [x] `SYSTEM_PROMPT` を system メッセージとして送信

## フェーズ2: 設定とファクトリの更新

- [x] `src/api/v1/config.py` に設定項目を追加
  - [x] `llm_provider: str = "ollama"` を追加
  - [x] `ollama_base_url: str = "http://localhost:11434"` を追加
- [x] `src/api/v1/infra/factory.py` に `get_llm_client()` を追加
  - [x] `settings.llm_provider` に基づいて `LlmClientGemini` または `LlmClientOllama` を返却
  - [x] 既存の遅延インポートパターンを踏襲
- [x] `pyproject.toml` に `ollama>=0.4.0` を依存に追加
- [x] `uv sync` で依存をインストール

## フェーズ3: 既存コードのリファクタリング

- [x] `src/api/v1/services/llm_client.py` をリファクタリング
  - [x] `generate_messages()` 関数を削除
  - [x] `from google import genai` と `from src.api.v1.config import settings` のインポートを削除
  - [x] `SYSTEM_PROMPT` と `parse_jsonl_response()` のみ残す
- [x] `src/api/v1/services/nodes/make_first_messages_all.py` を変更
  - [x] `from src.api.v1.services.llm_client import generate_messages` を削除
  - [x] `from src.api.v1.infra.factory import get_llm_client` を追加
  - [x] `generate_messages(prompt)` を `get_llm_client().generate_messages(prompt)` に変更

## フェーズ4: テスト作成

- [x] `tests/test_llm_client.py` を作成
  - [x] `test_get_llm_client_returns_ollama_by_default`: デフォルトでOllama実装を返すことを検証
  - [x] `test_get_llm_client_returns_gemini_when_configured`: `LLM_PROVIDER=gemini` でGemini実装を返すことを検証
  - [x] `test_gemini_generate_messages`: Gemini実装のモックテスト
  - [x] `test_ollama_generate_messages`: Ollama実装のモックテスト
  - [x] `test_make_first_messages_all_uses_factory`: ノードがfactory経由でLLMを呼ぶことを検証

## フェーズ5: 品質チェックと修正

- [x] すべてのテストが通ることを確認
  - [x] `uv run pytest`
- [x] リントエラーがないことを確認
  - [x] `uv run ruff check .`
- [x] 型エラーがないことを確認
  - [x] `uv run mypy src/`

## フェーズ6: ドキュメント更新

- [x] `.env.example` に `LLM_PROVIDER` と `OLLAMA_BASE_URL` を追記

---

## 実装後の振り返り

### 実装完了日
2026-03-20

### 計画と実績の差分

**計画と異なった点**:
- 既存テスト（test_api.py, test_graph.py, test_next_round_retry.py）のモックパスを `generate_messages` から `get_llm_client` に変更する必要があった。計画段階では既存テストへの影響が明示されていなかった
- `mypy` の `ignore_missing_imports` に `ollama.*` を追加する必要があった

**新たに必要になったタスク**:
- 既存テスト8件のモックパス修正（`generate_messages` → `get_llm_client` + `MagicMock`パターン）。リファクタリングにより関数の呼び出しパスが変わったため

**技術的理由でスキップしたタスク**（該当する場合のみ）:
- なし

### 学んだこと

**技術的な学び**:
- `unittest.mock.patch` のターゲットパスは「使われる側」のモジュールパスを指定する必要がある。`generate_messages` を直接インポートしていたのが `get_llm_client()` 経由に変わったため、モック対象も変更が必要だった
- `ollama` パッケージは `Client.chat()` で `response.message.content` にテキストが格納される

**プロセス上の改善点**:
- 計画段階で「既存テストへの影響分析」を含めると、リファクタリング時の手戻りを事前に把握できる

### 次回への改善提案
- リファクタリングタスクでは「既存テストのモックパス更新」をタスクとして明示的に計画に含める
- 外部ライブラリ追加時は `mypy` の `ignore_missing_imports` 設定も計画に含める
