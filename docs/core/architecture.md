# 技術仕様書 (Architecture Design Document)

## テクノロジースタック

### 言語・ランタイム

| 技術 | バージョン |
|------|-----------|
| Python | 3.13 |
| uv | 0.10+ |

### フレームワーク・ライブラリ

| 技術 | バージョン | 用途 | 選定理由 |
|------|-----------|------|----------|
| FastAPI | >=0.115.0 | Web APIフレームワーク | 型ヒントベースの自動バリデーション・OpenAPIドキュメント生成、非同期対応 |
| uvicorn | >=0.34.0 | ASGIサーバー | FastAPIの標準ASGIサーバー、ホットリロード対応 |
| LangGraph | >=0.3.0 | グラフベース処理オーケストレーション | 条件分岐・並列実行を含むワークフローを宣言的に定義可能 |
| google-genai | >=1.0.0 | LLMクライアント（Gemini API） | Gemini 2.5 Flashによるメッセージ生成 |
| ollama | >=0.4.0 | LLMクライアント（Ollama/Gemma3） | ローカルLLMによるメッセージ生成（コスト削減用） |
| boto3 | >=1.35.0 | AWS SDK（DynamoDB） | DynamoDBとの通信に使用 |
| pydantic-settings | >=2.7.0 | 設定管理 | 環境変数からの型安全な設定読み込み |
| moto[dynamodb] | >=5.0.0 | AWSモック | テスト時のDynamoDBモック |
| python-dotenv | >=1.0.0 | 環境変数読み込み | .envファイルからの環境変数ロード |
| structlog | >=24.1.0 | 構造化ログ | contextvarsベースのコンテキスト伝播、JSON/コンソール出力切替 |

### 開発ツール

| 技術 | バージョン | 用途 | 選定理由 |
|------|-----------|------|----------|
| ruff | >=0.15.6 | リンター・フォーマッター | Rust製の高速ツール、flake8/black/isortを統合 |
| mypy | >=1.19.1 | 静的型チェック | ランタイムエラーの事前検出 |
| pytest | >=9.0.2 | テストフレームワーク | Pythonの標準的テストフレームワーク |
| pytest-cov | >=7.0.0 | カバレッジ計測 | テストカバレッジの可視化 |

## アーキテクチャパターン

### クリーンアーキテクチャ（レイヤードアーキテクチャ）

```
┌─────────────────────────────┐
│   Router レイヤー            │ ← HTTPリクエスト受付・レスポンス返却
│   (src/api/v1/router/)      │
├─────────────────────────────┤
│   Service レイヤー           │ ← ビジネスロジック（LangGraphワークフロー）
│   (src/api/v1/services/)    │
├─────────────────────────────┤
│   Infrastructure レイヤー    │ ← 外部サービス通信（インターフェース抽象化）
│   (src/api/v1/infra/)       │
├─────────────────────────────┤
│   Data レイヤー              │ ← データ永続化（DynamoDB）
│   (src/db/)                 │
└─────────────────────────────┘
```

#### Router レイヤー (`src/api/v1/router/`)
- **責務**: HTTPリクエストの受付、ヘッダー・パラメータバリデーション、レスポンス返却
- **許可される操作**: Service レイヤーの呼び出し、Data レイヤーへのアクセス（在庫管理）
- **禁止される操作**: LLM直接呼び出し、外部サービスへの直接通信

#### Service レイヤー (`src/api/v1/services/`)
- **責務**: LangGraphベースのワークフロー実行、LLM呼び出し、ガードレール適用
- **許可される操作**: Infrastructure レイヤーの呼び出し
- **禁止される操作**: HTTPレスポンスの直接構築

#### Infrastructure レイヤー (`src/api/v1/infra/`)
- **責務**: 外部サービスとの通信抽象化（インターフェース/実装/モックのパターン）
- **許可される操作**: 外部API呼び出し
- **禁止される操作**: ビジネスロジックの実装

#### Data レイヤー (`src/db/`)
- **責務**: DynamoDBとのCRUD操作
- **許可される操作**: DynamoDBへのアクセス
- **禁止される操作**: ビジネスロジックの実装

### インターフェース分離パターン

各外部依存は `*_interface.py` / `*_impl.py` / `*_mock.py` の3ファイル構成で抽象化:

```
infra/
├── factory.py                          # ランタイム切替ファクトリ
├── llm/                               # LLMクライアント
│   ├── llm_client_interface.py        # ABC定義
│   ├── llm_client_gemini.py           # Gemini API実装
│   └── llm_client_ollama.py           # Ollama実装
├── user_attributes/
│   ├── user_attributes_client_interface.py  # ABC定義
│   ├── user_attributes_client_impl.py       # 本番実装
│   └── user_attributes_client_mock.py       # テスト・開発用モック
└── longterm_memory/
    ├── longterm_memory_client_interface.py
    ├── longterm_memory_client_impl.py
    └── longterm_memory_client_mock.py
```

ファクトリが `Settings` の `use_mock_*` フラグ（longterm_memory, user_attributes）および `llm_provider` 設定（`"ollama"` / `"gemini"`）に基づき実装を切り替える。

### グラフベース処理（LangGraph StateGraph）

ワークフローをノードと条件付きエッジで宣言的に定義:

```mermaid
graph TD
    Start(("__start__")) --> FUA[fetch_user_attributes]
    Start --> FLM[fetch_longterm_memory]
    FUA --> EFR[evaluate_fetch_results]
    FLM --> EFR
    EFR --> PFP[parse_for_prompt]
    PFP --> MFA[make_first_messages_all]
    MFA --> ELR[evaluate_llm_results]
    ELR -->|is_success=true| AG[apply_guardrails]
    ELR -->|error| FN[fail_node]
    ELR -->|accumulated_messages あり| AG
    ELR -->|fallback| LP[load_preset]
    AG -->|accumulated >= RETURN_COUNT or retry >= MAX_RETRY_COUNT| CN[close_node]
    AG -->|accumulated < RETURN_COUNT and retry < MAX_RETRY_COUNT| NR[next_round]
    NR --> MFA
    LP --> CN
    CN --> End(("__end__"))
    FN --> End
```

## データ永続化戦略

### ストレージ方式

| データ種別 | ストレージ | フォーマット | 理由 |
|-----------|----------|-------------|------|
| ファーストメッセージ | DynamoDB | JSON (NoSQL) | PAY_PER_REQUEST でキャパシティプランニング不要、acid+message_id の複合キーでクエリ最適化 |
| アプリケーション設定 | 環境変数 (.env) | Key-Value | pydantic-settings による型安全な読み込み |

### DynamoDB テーブルスキーマ

**テーブル名**: `first_messages`

| キー | 属性名 | 型 | 説明 |
|------|--------|-----|------|
| HASH | acid | String | アカウントID |
| RANGE | message_id | String | メッセージUUID |

**アイテム属性**:

| 属性 | 型 | 説明 |
|------|-----|------|
| message | String | メッセージ本文（100文字以内） |
| source | String | 生成元（"llm" / "preset"） |
| status | Number | 状態（0=未表示, 1=表示済, 2=選択済） |
| category | String | カテゴリ名 |
| realtime | Boolean | リアルタイム性フラグ |
| created_at | String | 作成日時（ISO 8601） |
| ttl | Number | DynamoDB TTL用Unixタイムスタンプ（realtime: +2時間, non-realtime: +7日） |
| expire_at | String | 有効期限（ISO 8601）。GET時にアプリ側でフィルタに使用 |

## パフォーマンス要件

### レスポンスタイム

| 操作 | 目標時間 | 測定環境 |
|------|---------|---------|
| GET /messages（在庫あり） | 200ms以内 | DynamoDB読み取り + ステータス更新 |
| POST /messages（メッセージ生成） | LLM応答依存 | Gemini API呼び出し含む |
| PUT /messages（ステータス更新） | 100ms以内 | DynamoDB更新のみ |

### リソース使用量

| リソース | 上限 | 理由 |
|---------|------|------|
| DynamoDB 在庫上限 | realtime: 6件, non-realtime: 6件 | INVENTORY_LIMIT定数で制御 |
| LLM生成数 | 5件/リクエスト | GENERATION_COUNT定数で制御 |
| 返却メッセージ数 | 3件/リクエスト | RETURN_COUNT定数で制御 |
| リトライ上限 | 最大2回 | MAX_RETRY_COUNT定数で制御。最悪ケースでLLM呼び出し3回（初回+リトライ2回） |

## セキュリティアーキテクチャ

### データ保護

- **APIキー管理**: 環境変数で管理（`.env` はGit管理外）
- **機密情報**: `GOOGLE_API_KEY`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` は環境変数経由
- **LLMプロバイダ切替**: `LLM_PROVIDER` 環境変数で `"ollama"` / `"gemini"` を切替（デフォルト: `"ollama"`）
- **DynamoDBアクセス**: IAM認証（ローカル開発時はDynamoDB Localを使用）

### 入力検証

- **acid バリデーション**: `X-Account-Id` HTTPヘッダーから取得し、正規表現 `^[a-zA-Z0-9]{1,64}$` で英数字1〜64文字に制限
- **メッセージ内容フィルタリング**: NGワードリスト + 文字数制限（100文字）によるガードレール
- **エラーハンドリング**: FastAPI の `HTTPException` による安全なエラーレスポンス

### NG ワードフィルタリング

定数 `NG_WORDS` に定義されたワード（「死」「殺」「暴力」「差別」「犯罪」）を含むメッセージを除外。

## スケーラビリティ設計

### データ増加への対応

- **DynamoDB PAY_PER_REQUEST**: トラフィックに応じた自動スケーリング
- **在庫管理**: INVENTORY_LIMIT による上限制御でデータ肥大化を防止
- **バックグラウンド生成**: GET エンドポイントでの在庫不足時にバックグラウンドタスクで補充

### 機能拡張性

- **ノード追加**: LangGraphのノードとして新処理を追加可能
- **外部サービス追加**: インターフェース分離パターンにより新しいデータソースを容易に追加
- **API バージョニング**: `/api/v1/` のパスプレフィックスで将来のバージョン追加に対応

## テスト戦略

### ユニットテスト
- **フレームワーク**: pytest
- **対象**: 個別ノード関数、ガードレールロジック、LLMレスポンスパース
- **モック**: moto（DynamoDB）、monkeypatch（外部API）

### 統合テスト
- **方法**: LangGraph全体の実行フロー
- **対象**: 正常系フロー、LLM失敗時のフォールバック、エラーパス

### API テスト
- **方法**: FastAPI TestClient
- **対象**: エンドポイントの入出力契約、バリデーション、在庫管理

## 技術的制約

### 環境要件
- **Python**: 3.13
- **パッケージマネージャ**: uv
- **Docker**: Dockerfile + docker-compose.yml による開発環境
- **必要な外部依存**: LLMプロバイダ（Ollama/Gemma3 または Google Gemini API）、DynamoDB（ローカル開発時は DynamoDB Local）

### 開発環境サービス構成

| サービス | ポート | 用途 |
|---------|--------|------|
| API | localhost:8000 | FastAPI アプリケーション（ホットリロード有効） |
| DynamoDB Local | localhost:8001 | ローカルDynamoDB |
| DynamoDB Admin | localhost:8002 | DynamoDB管理GUI |

## 依存関係管理

| ライブラリ | 用途 | バージョン管理方針 |
|-----------|------|-------------------|
| fastapi | Web API | 範囲指定 (>=0.115.0) |
| uvicorn | ASGIサーバー | 範囲指定 (>=0.34.0) |
| langgraph | ワークフロー | 範囲指定 (>=0.3.0) |
| google-genai | LLMクライアント（Gemini） | 範囲指定 (>=1.0.0) |
| ollama | LLMクライアント（Ollama/Gemma3） | 範囲指定 (>=0.4.0) |
| boto3 | AWS SDK | 範囲指定 (>=1.35.0) |
| pydantic-settings | 設定管理 | 範囲指定 (>=2.7.0) |
| moto[dynamodb] | AWSテストモック | 範囲指定 (>=5.0.0) |
| ruff | リンター/フォーマッター | 範囲指定 (>=0.15.6) |
| mypy | 型チェック | 範囲指定 (>=1.19.1) |
| pytest | テスト | 範囲指定 (>=9.0.2) |
