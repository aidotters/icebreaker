# 設計書

## アーキテクチャ概要

既存の `infra/` インターフェース分離パターン（interface / impl / mock）に従い、LLMクライアントを `infra/llm/` に抽象化する。`factory.py` に `get_llm_client()` を追加し、環境変数 `LLM_PROVIDER` に基づいて Gemini / Ollama 実装を切り替える。

```
┌──────────────────────────────┐
│  services/nodes/             │
│  make_first_messages_all.py  │
│         │                    │
│         ▼                    │
│  services/llm_client.py     │ ← SYSTEM_PROMPT + parse_jsonl_response() のみ
│         │                    │
├──────────────────────────────┤
│  infra/factory.py            │ ← get_llm_client() を追加
│         │                    │
│         ▼                    │
│  infra/llm/                  │
│  ├── llm_client_interface.py │ ← ABC: generate_messages(prompt) -> str
│  ├── llm_client_gemini.py    │ ← google-genai 実装
│  └── llm_client_ollama.py    │ ← ollama パッケージ実装
└──────────────────────────────┘
```

## コンポーネント設計

### 1. LlmClientInterface (`infra/llm/llm_client_interface.py`)

**責務**:
- LLMクライアントの共通インターフェースを定義

**実装の要点**:
- `ABC` を継承し `generate_messages(prompt: str) -> str` を `@abstractmethod` で定義
- 既存の `UserAttributesClientInterface` と同じパターンに従う
- 戻り値は生のテキスト（JSONL文字列）。パースは `services/llm_client.py` の責務

### 2. LlmClientGemini (`infra/llm/llm_client_gemini.py`)

**責務**:
- Google Gemini API を使用したメッセージ生成

**実装の要点**:
- 現在の `services/llm_client.py` の `generate_messages()` ロジックをそのまま移行
- `genai.Client(api_key=settings.google_api_key)` でクライアント生成
- モデル: `gemini-2.5-flash`、temperature: `0.8`
- `SYSTEM_PROMPT` は `services/llm_client.py` からインポート

### 3. LlmClientOllama (`infra/llm/llm_client_ollama.py`)

**責務**:
- Ollama API を使用した Gemma3 によるメッセージ生成

**実装の要点**:
- `ollama` パッケージの `Client` を使用
- `settings.ollama_base_url` で接続先を設定（デフォルト: `http://localhost:11434`）
- モデル: `gemma3`
- `SYSTEM_PROMPT` は `services/llm_client.py` からインポート
- Ollamaの `chat()` API を使用し、system/user メッセージを分離して送信

### 4. factory.py への追加

**責務**:
- `LLM_PROVIDER` 設定に基づいて適切なLLMクライアント実装を返却

**実装の要点**:
- 既存の `get_longterm_memory_client()` / `get_user_attributes_client()` と同じパターン
- `settings.llm_provider` が `"gemini"` なら `LlmClientGemini`、それ以外は `LlmClientOllama` を返却
- 遅延インポートで依存を分離（既存パターン踏襲）

### 5. config.py への追加

**責務**:
- LLMプロバイダ関連の設定項目を追加

**実装の要点**:
- `llm_provider: str = "ollama"` — デフォルトはOllama
- `ollama_base_url: str = "http://localhost:11434"` — Ollama接続先

### 6. services/llm_client.py のリファクタリング

**責務**:
- `SYSTEM_PROMPT` の定義と `parse_jsonl_response()` のみを保持

**実装の要点**:
- `generate_messages()` 関数を削除
- `google-genai` のインポートを削除
- `SYSTEM_PROMPT` と `parse_jsonl_response()` はビジネスロジックとして残す

### 7. make_first_messages_all.py の変更

**責務**:
- LLMクライアントの取得を `factory.py` 経由に変更

**実装の要点**:
- `from src.api.v1.services.llm_client import generate_messages` を削除
- `from src.api.v1.infra.factory import get_llm_client` を追加
- `generate_messages(prompt)` → `get_llm_client().generate_messages(prompt)` に変更

## データフロー

### メッセージ生成フロー（変更後）
```
1. make_first_messages_all ノードが prompt を受け取る
2. factory.get_llm_client() で LLM_PROVIDER に応じた実装を取得
3. llm_client.generate_messages(prompt) で生のテキストを取得
4. services/llm_client.parse_jsonl_response() でJSONLをパース
5. パース結果を state["messages"] に格納
```

## エラーハンドリング戦略

### Ollama接続エラー
- Ollamaがホストで未起動の場合、`ollama.ResponseError` または接続エラーが発生
- `make_first_messages_all` の既存の `except Exception` で捕捉され、空リスト返却→フォールバック
- ログに接続先URLを含むエラーメッセージを出力

### 不正な LLM_PROVIDER 値
- `"ollama"` / `"gemini"` 以外の値が設定された場合
- `get_llm_client()` でデフォルトの Ollama を返却（サイレントフォールバック）

## テスト戦略

### ユニットテスト
- `LlmClientGemini.generate_messages()`: `google.genai` をモックし、レスポンス文字列の返却を検証
- `LlmClientOllama.generate_messages()`: `ollama.Client` をモックし、レスポンス文字列の返却を検証
- `get_llm_client()`: 環境変数の切替でインスタンス型が変わることを検証

### 統合テスト
- `make_first_messages_all` ノードが `factory` 経由でLLMクライアントを取得し、正常にメッセージを生成することを検証（LLM呼び出しはモック）

## 依存ライブラリ

```toml
# pyproject.toml
[project]
dependencies = [
    "ollama>=0.4.0",
]
```

※ `google-genai` は既存依存として残る。

## ディレクトリ構造

```
src/api/v1/
├── config.py                              # llm_provider, ollama_base_url 追加
├── infra/
│   ├── factory.py                         # get_llm_client() 追加
│   └── llm/                               # 新規ディレクトリ
│       ├── __init__.py
│       ├── llm_client_interface.py        # ABC定義
│       ├── llm_client_gemini.py           # Gemini API実装
│       └── llm_client_ollama.py           # Ollama実装
├── services/
│   ├── llm_client.py                      # SYSTEM_PROMPT + parse_jsonl_response() のみ
│   └── nodes/
│       └── make_first_messages_all.py     # factory経由でLLM呼び出し
tests/
└── test_llm_client.py                     # LLMクライアントのテスト
```

## 実装の順序

1. `infra/llm/llm_client_interface.py` を作成（ABC定義）
2. `infra/llm/llm_client_gemini.py` を作成（既存ロジック移行）
3. `infra/llm/llm_client_ollama.py` を作成（Ollama実装）
4. `config.py` に `llm_provider`, `ollama_base_url` を追加
5. `factory.py` に `get_llm_client()` を追加
6. `services/llm_client.py` から `generate_messages()` を削除
7. `services/nodes/make_first_messages_all.py` を factory 経由に変更
8. `tests/test_llm_client.py` を作成
9. `.env.example` を更新
10. 品質チェック（pytest, ruff, mypy）

## セキュリティ考慮事項

- `GOOGLE_API_KEY` は既存の環境変数管理を継続（`.env` はGit管理外）
- Ollama はローカル通信のためAPIキー不要
- `OLLAMA_BASE_URL` にプライベートネットワーク外のURLを設定する場合はSSRF（Server-Side Request Forgery）に注意が必要だが、ローカル開発用途のため現時点では対策不要

## パフォーマンス考慮事項

- Ollama はローカル実行のためネットワークレイテンシは低いが、GPUの有無でレスポンス時間が大きく異なる
- Gemini API のレスポンスタイム特性は変更なし
- `get_llm_client()` はリクエストごとにインスタンスを生成する（既存パターン踏襲、軽量オブジェクトのため問題なし）

## 将来の拡張性

- `LlmClientInterface` を実装することで新しいプロバイダ（Claude, OpenAI等）を追加可能
- `llm_client_mock.py` を追加すればテスト時にLLMを完全にモック化可能
- プロバイダ別のプロンプト最適化は `services/` 層で対応可能（SYSTEM_PROMPT の分岐）
