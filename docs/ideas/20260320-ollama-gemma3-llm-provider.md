# Ollama/Gemma3 LLMプロバイダ追加

> 作成日: 2026-03-20
> ステータス: draft

## 概要

コスト削減のため、LLMプロバイダとしてOllama/Gemma3をGemini APIの代替として利用可能にし、環境変数で切替できるようにする。

## 背景

### 現状の課題

- LLM呼び出しがGemini API（`google-genai`）にハードコードされており、代替プロバイダを利用できない
- 開発・検証時にもGemini APIを呼ぶためコストが発生する
- `services/llm_client.py` に外部サービス呼び出しが直接実装されており、クリーンアーキテクチャの層分離に反している

### 解決したいこと

- Ollama/Gemma3をデフォルトのLLMプロバイダとして利用し、API コストを削減する
- 環境変数で Gemini API と Ollama/Gemma3 を切替可能にする
- LLMクライアントを `infra/` のインターフェース分離パターンに移行し、アーキテクチャの一貫性を確保する

## 解決策

### アプローチ

既存の `infra/` のインターフェース分離パターン（`interface / impl`）に従い、LLMクライアントを抽象化する。`factory.py` で環境変数 `LLM_PROVIDER` に基づいて実装を切り替える。

### 設計方針

1. **インターフェース分離**: `LlmClientInterface` (ABC) を定義し、Gemini/Ollama それぞれの実装を提供
2. **既存パターンの踏襲**: `infra/factory.py` の切替機構を活用
3. **プロンプト共通化**: システムプロンプトは `services/` に残し、両プロバイダで共通利用（将来的に分離の余地あり）
4. **デフォルトOllama**: ローカル開発ではコスト不要のOllamaをデフォルトに

### 代替案と比較

| 案 | メリット | デメリット | 採否 |
|----|---------|-----------|------|
| `infra/llm/` にインターフェース分離 | 既存パターンと一貫性あり、テスタブル | ファイル数が増える | 採用 |
| `services/llm_client.py` 内で条件分岐 | シンプル、変更箇所少 | アーキテクチャの一貫性が崩れる | 不採用 |

## 実装する機能

### 機能1: LLMクライアントのインターフェース分離

`infra/llm/` に以下の3ファイルを作成:

- `llm_client_interface.py`: `generate_messages(prompt: str) -> str` を定義するABC
- `llm_client_gemini.py`: 現在の `google-genai` を使った実装を移行
- `llm_client_ollama.py`: `ollama` パッケージを使った実装

### 機能2: 環境変数による切替設定

`config.py` に以下を追加:

- `llm_provider`: `"ollama"` (デフォルト) / `"gemini"` で切替
- `ollama_base_url`: Ollamaの接続先URL（デフォルト: `http://localhost:11434`）

`factory.py` に `get_llm_client()` を追加し、`llm_provider` に基づいて実装を返却。

### 機能3: services/llm_client.py のリファクタリング

- `generate_messages()` を削除し、`infra` 経由でLLMクライアントを呼び出す形に変更
- `SYSTEM_PROMPT` と `parse_jsonl_response()` は `services/` に残す

### 機能4: テスト

- LLMクライアントのインターフェースに対するテスト
- factory の切替ロジックのテスト
- Ollama/Gemini それぞれの実装のユニットテスト（外部呼び出しはモック）

## 受け入れ条件

### LLM切替
- [ ] `LLM_PROVIDER=ollama` でOllama/Gemma3経由のメッセージ生成が動作する
- [ ] `LLM_PROVIDER=gemini` でGemini API経由のメッセージ生成が動作する
- [ ] デフォルト（環境変数未設定）でOllamaが使われる

### インターフェース
- [ ] `LlmClientInterface` がABCとして定義されている
- [ ] Gemini実装とOllama実装が同じインターフェースを満たす
- [ ] `factory.py` の `get_llm_client()` で切替が動作する

### 設定
- [ ] `OLLAMA_BASE_URL` で接続先を変更できる（デフォルト: `http://localhost:11434`）

### テスト
- [ ] 単体テストが存在する
- [ ] factory の切替ロジックがテストされている
- [ ] 各実装の呼び出しがモックでテストされている

## スコープ外

### 今回対象外
- Docker Compose への Ollama コンテナ追加（ホストマシンで起動済み前提）
- プロンプトのモデル別調整
- Ollama/Gemma3以外のプロバイダ追加

### 将来対応予定
- モデル別のプロンプト最適化
- LLMプロバイダのさらなる追加（Claude, OpenAI等）

## 技術的考慮事項

### ディレクトリ構成

```
src/api/v1/infra/
├── factory.py                          # get_llm_client() を追加
└── llm/
    ├── llm_client_interface.py         # ABC定義
    ├── llm_client_gemini.py            # Gemini API実装
    └── llm_client_ollama.py            # Ollama実装
src/api/v1/services/
└── llm_client.py                       # SYSTEM_PROMPT + parse_jsonl_response() のみ残る
tests/
└── test_llm_client.py                  # LLMクライアントのテスト
```

### 既存コードとの関係

- `src/api/v1/services/llm_client.py`: `generate_messages()` を削除、infra経由に変更
- `src/api/v1/config.py`: `llm_provider`, `ollama_base_url` を追加
- `src/api/v1/infra/factory.py`: `get_llm_client()` を追加
- `services/nodes/make_first_messages_all.py`: LLM呼び出し箇所の変更が必要な可能性あり

### 依存コンポーネント

| コンポーネント | 用途 |
|--------------|------|
| ollama (Python パッケージ) | Ollama API クライアント |
| google-genai | Gemini API クライアント（既存） |

### リスクと対策

| リスク | 影響度 | 対策 |
|-------|--------|------|
| Gemma3とGemini 2.5 FlashでJSONL出力精度が異なる | 中 | parse_jsonl_response の既存エラーハンドリングで吸収、必要なら将来プロンプト調整 |
| Ollamaがホストで未起動の場合の接続エラー | 低 | 適切なエラーメッセージとログ出力 |

## 更新履歴

- 2026-03-20: 初版作成（ブレインストーミングセッション）
