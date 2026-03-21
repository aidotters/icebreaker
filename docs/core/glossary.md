# プロジェクト用語集 (Glossary)

## 概要

このドキュメントは、FirstMessages プロジェクト内で使用される用語の定義を管理します。

**更新日**: 2026-03-21

## ドメイン用語

### ファーストメッセージ (First Message)

**定義**: マッチングアプリにおいて、ユーザーが相手に送る最初のメッセージ。

**説明**: 本システムが自動生成する主要成果物。ユーザー属性と過去の会話記録に基づきパーソナライズされたメッセージを5件生成し、在庫として管理する。

**関連用語**: プリセットメッセージ、メッセージ在庫

**英語表記**: First Message

### プリセットメッセージ (Preset Message)

**定義**: LLM生成が失敗した際のフォールバックとして使用される、事前定義された定型メッセージ。

**説明**: `load_preset_first_messages.py` に5件のハードコードされたメッセージが定義されている。LLM呼び出し失敗時や全メッセージがガードレール不合格時に使用される。

**関連用語**: ファーストメッセージ、フォールバック

**英語表記**: Preset Message

### メッセージ在庫 (Message Inventory)

**定義**: DynamoDB に保存された、未使用（status=0）のファーストメッセージのストック。

**説明**: realtime と non-realtime の各カテゴリで最大 INVENTORY_LIMIT (6) 件まで保持。GET リクエスト時に在庫から取り出し、不足時にバックグラウンドで補充する。

**関連用語**: ファーストメッセージ、リアルタイム性

**英語表記**: Message Inventory

### リアルタイム性 (Realtime Flag)

**定義**: メッセージが時間経過により陳腐化するかどうかを示すフラグ。

**説明**: `realtime: true` のメッセージは「今日はいい天気ですね！」のような時事的な話題。`realtime: false` は「趣味は何ですか？」のような普遍的な話題。在庫はこの分類でバランス管理される。

**関連用語**: メッセージ在庫、カテゴリ

**英語表記**: Realtime Flag

### ガードレール (Guardrail)

**定義**: LLM が生成したメッセージに対して適用されるコンテンツフィルタリング機構。

**説明**: NGワードチェック（「死」「殺」「暴力」「差別」「犯罪」）と文字数制限（MAX_MESSAGE_LENGTH=100）で構成。不合格メッセージは除外される。

**関連用語**: NGワード、ファーストメッセージ

**英語表記**: Guardrail

### TTL (Time To Live)

**定義**: レコードの有効期限を制御する仕組み。

**説明**: DynamoDB TTL属性（`ttl`: Unixタイムスタンプ）による自動削除と、アプリ側フィルタ（`expire_at`: ISO 8601）による即時除外の二重防御で実装。DynamoDB TTLの自動削除は最大48時間の遅延があるため、アプリ側フィルタで即座に無効化する。

**有効期限ルール**:
- `realtime=True`: 作成時刻 + 2時間（`REALTIME_TTL_SECONDS = 7200`）
- `realtime=False`: 作成時刻 + 7日（`NON_REALTIME_TTL_SECONDS = 604800`）

**関連用語**: リアルタイム性、メッセージ在庫

**英語表記**: Time To Live

## 技術用語

### LangGraph

**定義**: ステートフルなマルチアクターアプリケーションを構築するためのライブラリ。

**本プロジェクトでの用途**: ファーストメッセージ生成のワークフロー（データ取得→プロンプト構築→LLM呼び出し→評価→フィルタリング）を StateGraph として定義・実行。

**バージョン**: >=0.3.0

### Gemini 2.5 Flash

**定義**: Google の大規模言語モデル（LLM）。

**本プロジェクトでの用途**: `LLM_PROVIDER=gemini` 設定時にファーストメッセージを JSONL 形式で5件生成。`infra/llm/llm_client_gemini.py` で google-genai SDK を通じて呼び出し。

**バージョン**: google-genai >=1.0.0

### Ollama / Gemma3

**定義**: Ollama はローカルで LLM を実行するためのツール。Gemma3 は Google のオープンモデル。

**本プロジェクトでの用途**: `LLM_PROVIDER=ollama`（デフォルト）設定時にファーストメッセージを JSONL 形式で5件生成。`infra/llm/llm_client_ollama.py` で ollama パッケージを通じて呼び出し。ローカル開発時のAPI呼び出しコスト削減が目的。

**バージョン**: ollama >=0.4.0

### DynamoDB

**定義**: AWS のフルマネージド NoSQL データベースサービス。

**本プロジェクトでの用途**: ファーストメッセージの永続化。acid (HASH) + message_id (RANGE) の複合キーで管理。PAY_PER_REQUEST モード。

**バージョン**: boto3 >=1.35.0

### FastAPI

**定義**: Python の高性能 Web フレームワーク。型ヒントに基づく自動バリデーションと OpenAPI ドキュメント生成を提供。

**本プロジェクトでの用途**: REST API エンドポイント（GET/POST/PUT /messages）の提供。

**バージョン**: >=0.115.0

### structlog

**定義**: Python 向けの構造化ログライブラリ。contextvars ベースのコンテキスト伝播とプロセッサパイプラインを提供。

**本プロジェクトでの用途**: 全レイヤー（router/nodes/infra/db）で構造化ログを出力。`LOG_FORMAT` 環境変数で `console`（カラー付き開発用）/ `json`（本番用）を切替。`bind_contextvars(acid=...)` により acid が全ログに自動付与される。

**バージョン**: >=24.1.0

### pydantic-settings

**定義**: Pydantic ベースの設定管理ライブラリ。環境変数を型安全に読み込む。

**本プロジェクトでの用途**: `Settings` クラスで `.env` ファイルと環境変数から設定を読み込み（API キー、モックフラグ、DB エンドポイント等）。

**バージョン**: >=2.7.0

## 略語・頭字語

### acid

**正式名称**: Account ID

**意味**: ユーザーアカウントの一意識別子

**本プロジェクトでの使用**: 全 API エンドポイントで `X-Account-Id` HTTPヘッダーとして必須。DynamoDB の HASH キー。英数字1〜64文字。

### JSONL

**正式名称**: JSON Lines

**意味**: 1行に1つの JSON オブジェクトを記述するフォーマット

**本プロジェクトでの使用**: LLM（Ollama/Gemma3 または Gemini）の出力形式。部分成功を可能にし、リトライを削減するために採用。各行が `{"message": "...", "realtime": bool, "category": "..."}` 形式。

### CRUD

**正式名称**: Create, Read, Update, Delete

**意味**: データの基本操作4種

**本プロジェクトでの使用**: `src/db/dynamo.py` で DynamoDB に対する CRUD 操作を提供。

## アーキテクチャ用語

### クリーンアーキテクチャ

**定義**: ソフトウェアの関心事を層に分離し、依存関係を一方向（外側→内側）に制限するアーキテクチャパターン。

**本プロジェクトでの適用**: Router → Services → Infra の依存方向。各層はインターフェースを通じて疎結合に接続。

**関連コンポーネント**: `router/`, `services/`, `infra/`

```
Router (外側)
    ↓
Services (ビジネスロジック)
    ↓
Infra (内側/外部サービス)
```

### インターフェース分離パターン

**定義**: 具象実装への依存をインターフェース（ABC）で抽象化し、ファクトリで実装を切り替えるパターン。

**本プロジェクトでの適用**: `*_interface.py` / `*_impl.py` / `*_mock.py` の3ファイル構成。`factory.py` が Settings のフラグに基づき切替。

### StateGraph

**定義**: LangGraph における状態管理グラフ。ノード（処理）とエッジ（遷移）で構成される。

**本プロジェクトでの適用**: `graph.py` で11ノードを定義。並列実行（ファンアウト）、条件分岐、フォールバック、リトライループを宣言的に表現。

## ステータス・状態

### メッセージステータス

| ステータス | 値 | 意味 | 遷移条件 | 次の状態 |
|----------|---|------|---------|---------|
| 未表示 | 0 | 在庫として保持中 | GET /messages で返却時 | 表示済 (1) |
| 表示済 | 1 | ユーザーに表示済み | PUT /messages で選択時 | 選択済 (2) |
| 選択済 | 2 | ユーザーが選択済み | - | 終了状態 |

**状態遷移図**:
```mermaid
stateDiagram-v2
    [*] --> 未表示: メッセージ生成
    未表示 --> 表示済: GET /messages
    表示済 --> 選択済: PUT /messages
    選択済 --> [*]
```

## データモデル用語

### FirstMessage アイテム

**定義**: DynamoDB に保存される1件のファーストメッセージレコード。

**主要フィールド**:
- `acid`: アカウントID (HASH キー)
- `message_id`: UUID (RANGE キー)
- `message`: メッセージ本文
- `source`: 生成元 ("llm" / "preset")
- `status`: 状態 (0/1/2)
- `category`: カテゴリ名
- `realtime`: リアルタイム性フラグ
- `created_at`: 作成日時
- `ttl`: DynamoDB TTL用Unixタイムスタンプ
- `expire_at`: 有効期限（ISO 8601）

### SourceState

**定義**: ソース情報（ユーザー属性・長期記憶）を型安全に保持する Pydantic BaseModel。

**主要フィールド**:
- `acid`: アカウントID（`str`、デフォルト: `""`）
- `information`: ソース情報（`Any`、デフォルト: `[]`）

**説明**: `FirstMessageState` の `user_attributes` / `longterm_memory` フィールドの型として使用。ソース情報へのアクセスを `state.user_attributes.information` のように型安全に表現する。

**関連用語**: FirstMessageState

### FirstMessageState

**定義**: LangGraph ワークフローの実行中に保持される状態オブジェクト (Pydantic BaseModel)。

**主要フィールド**:
- `acid`: アカウントID
- `user_attributes`: ユーザー属性（`SourceState` 型）
- `longterm_memory`: 過去の会話記録（`SourceState` 型）
- `prompt`: LLM用プロンプト
- `messages`: 生成メッセージリスト（現ラウンドの一時データ）
- `accumulated_messages`: ラウンド間の累積メッセージ
- `retry_count`: リトライ回数
- `is_success`: 成功フラグ
- `error`: エラーメッセージ

## 定数

| 定数名 | 値 | 説明 |
|--------|---|------|
| GENERATION_COUNT | 5 | 1回のLLM呼び出しで生成するメッセージ数 |
| RETURN_COUNT | 3 | GET /messages で返却するメッセージ数 |
| INVENTORY_LIMIT | 6 | カテゴリ別の在庫上限 |
| MAX_MESSAGE_LENGTH | 100 | メッセージの最大文字数 |
| NG_WORDS | ["死", "殺", "暴力", "差別", "犯罪"] | フィルタリング対象ワード |
| CATEGORIES | ["健康", "スポーツ", "音楽", "天気", "料理", "旅行", "映画", "趣味"] | メッセージカテゴリ一覧 |
| REALTIME_TTL_SECONDS | 7200 | realtime=Trueメッセージの有効期間（2時間） |
| MAX_RETRY_COUNT | 2 | ガードレール通過後のリトライ上限回数 |
| NON_REALTIME_TTL_SECONDS | 604800 | realtime=Falseメッセージの有効期間（7日） |
