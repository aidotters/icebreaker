# 要求内容

## 概要

コスト削減のため、LLMプロバイダとしてOllama/Gemma3をGemini APIの代替として利用可能にし、環境変数 `LLM_PROVIDER` で切替できるようにする。併せて、LLMクライアントを `infra/` のインターフェース分離パターンに移行し、アーキテクチャの一貫性を確保する。

## 背景

- LLM呼び出しがGemini API（`google-genai`）にハードコードされており、代替プロバイダを利用できない
- 開発・検証時にもGemini APIを呼ぶためコストが発生する
- `services/llm_client.py` に外部サービス呼び出しが直接実装されており、クリーンアーキテクチャの層分離（services → infra）に反している

## 実装対象の機能

### 1. LLMクライアントのインターフェース分離

`infra/llm/` に以下の3ファイルを作成し、既存の `infra/` パターン（interface / impl / mock）に従ってLLMクライアントを抽象化する:

- `llm_client_interface.py`: `generate_messages(prompt: str) -> str` を定義するABC
- `llm_client_gemini.py`: 現在の `google-genai` を使った実装を移行
- `llm_client_ollama.py`: `ollama` パッケージを使った実装

### 2. 環境変数による切替設定

- `config.py` に `llm_provider`（`"ollama"` / `"gemini"`、デフォルト: `"ollama"`）と `ollama_base_url`（デフォルト: `http://localhost:11434`）を追加
- `factory.py` に `get_llm_client()` を追加し、`llm_provider` に基づいて実装を返却

### 3. services/llm_client.py のリファクタリング

- `generate_messages()` を削除し、`infra` 経由でLLMクライアントを呼び出す形に変更
- `SYSTEM_PROMPT` と `parse_jsonl_response()` は `services/llm_client.py` に残す（ビジネスロジック）

### 4. テスト

- LLMクライアントのインターフェースに対するテスト
- factory の切替ロジックのテスト
- Ollama/Gemini それぞれの実装のユニットテスト（外部呼び出しはモック）

## 受け入れ条件

### LLM切替
- [ ] `LLM_PROVIDER=ollama` でOllama/Gemma3経由のメッセージ生成が動作し、JSONL形式のレスポンスが返る
- [ ] `LLM_PROVIDER=gemini` でGemini API経由のメッセージ生成が動作し、JSONL形式のレスポンスが返る
- [ ] `LLM_PROVIDER` 未設定時にOllamaがデフォルトとして使用される

### インターフェース
- [ ] `LlmClientInterface` がABCとして定義され、`generate_messages(prompt: str) -> str` メソッドを持つ
- [ ] `LlmClientGemini` と `LlmClientOllama` が `LlmClientInterface` を実装している
- [ ] `factory.py` の `get_llm_client()` が `LLM_PROVIDER` の値に基づき正しい実装を返す

### 設定
- [ ] `OLLAMA_BASE_URL` 環境変数でOllamaの接続先を変更でき、デフォルトは `http://localhost:11434`
- [ ] `.env.example` に `LLM_PROVIDER` と `OLLAMA_BASE_URL` が追記されている

### テスト
- [ ] `tests/test_llm_client.py` に単体テストが存在し、`uv run pytest tests/test_llm_client.py` で全パスする
- [ ] factory の `get_llm_client()` が `LLM_PROVIDER=ollama` でOllama実装を、`LLM_PROVIDER=gemini` でGemini実装を返すことがテストされている
- [ ] 各実装の `generate_messages()` 呼び出しが外部APIをモックした状態でテストされている

### アーキテクチャ
- [ ] `services/llm_client.py` から `generate_messages()` 関数が削除されている
- [ ] `services/llm_client.py` には `SYSTEM_PROMPT` と `parse_jsonl_response()` のみ残っている
- [ ] `services/nodes/make_first_messages_all.py` が `infra/factory.py` 経由でLLMクライアントを取得している

## 成功指標

- Ollama/Gemma3をデフォルトとしてローカル開発時のAPI呼び出しコストがゼロになる
- 既存のGemini APIとの互換性が維持される（`LLM_PROVIDER=gemini` で従来通り動作）
- `uv run pytest` で全テストがパスする
- `uv run ruff check .` と `uv run mypy .` でエラーがない

## スコープ外

以下はこのフェーズでは実装しません:

- Docker Compose への Ollama コンテナ追加（ホストマシンで起動済み前提）
- プロンプトのモデル別調整（Gemma3とGeminiで同一のSYSTEM_PROMPTを使用）
- Ollama/Gemma3以外のプロバイダ追加（Claude, OpenAI等）
- LLMクライアントのモック実装（`llm_client_mock.py`）の作成（将来対応）

## 参照ドキュメント

- `docs/core/architecture.md` - アーキテクチャ設計書
- `docs/core/development-guidelines.md` - 開発ガイドライン
- `docs/core/repository-structure.md` - リポジトリ構造定義書
- `docs/ideas/20260320-ollama-gemma3-llm-provider.md` - アイデアファイル
