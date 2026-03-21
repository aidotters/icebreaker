# 要求内容

## 概要

全レイヤー（router / nodes / infra / db）に structlog ベースの構造化ログを導入し、acid をコンテキストとして全ログに自動付与する。エラー発生時の原因特定と処理フローの可視化を実現する。

## 背景

### 現状の課題

- ログ出力が error/warning レベルに偏っており、正常系の処理フロー（開始・終了・結果）が追えない
- infra層（LLMクライアント、DB操作の大半）にログがなく、外部サービスとの通信状況が不明
- ログ設定ファイルがなく、Python標準のデフォルト設定のまま
- acid（ユーザーID）がログに含まれず、リクエスト単位でのトレースができない
- LLM呼び出しやDB操作の所要時間が記録されず、ボトルネック特定が困難

### 解決したいこと

- エラー発生時に「どのリクエストの、どのノードで、何が起きたか」を即座に特定できる
- 正常系でも処理フローを追跡でき、パフォーマンス問題を検知できる
- 環境（開発/本番）に応じたログ出力形式の切り替えができる

## 実装対象の機能

### 1. ログ基盤設定

structlog の初期設定モジュール `src/api/v1/logging_config.py` を作成する。

- `LOG_LEVEL` 環境変数でログレベルを制御（デフォルト: `DEBUG`）
- `LOG_FORMAT` 環境変数で出力形式を制御（`console` or `json`、デフォルト: `console`）
- `console`: カラー付きコンソール出力（開発環境用）
- `json`: JSON形式出力（本番環境用）
- 出力先は stdout

### 2. router層ログ

リクエスト受信/レスポンス返却をログ出力し、acid をコンテキストにバインドする。

- リクエスト受信: info レベル、method/path/acid を含む
- レスポンス返却: info レベル、status_code/elapsed_ms を含む
- リクエスト/レスポンスボディ: debug レベル
- 例外発生: error レベル、exception/traceback を含む

### 3. nodes層ログ

全12ノードで開始/完了/結果をログ出力する。

- ノード開始: info レベル、node名を含む
- ノード完了: info レベル、node名/elapsed_ms/結果サマリを含む
- デフォルト値使用・部分失敗: warning レベル
- 処理失敗: error レベル
- 入出力の詳細: debug レベル

### 4. infra層ログ

外部サービス（LLM/longterm_memory/user_attributes）との通信をログ出力する。

- LLM: リクエスト送信（debug）、レスポンス受信（info、elapsed_ms/token_count）、エラー（error）
- longterm_memory: 取得開始/完了（info、elapsed_ms/件数）
- user_attributes: 取得開始/完了（info、elapsed_ms/件数）

### 5. db層ログ

DynamoDB操作をログ出力する。

- メッセージ保存: info レベル、acid/件数/TTL を含む
- メッセージ取得: info レベル、acid/件数/elapsed_ms を含む
- ステータス更新: info レベル、acid/message_id を含む
- 期限切れフィルタ: warning レベル、フィルタ件数を含む
- エラー: error レベル、exception を含む

### 6. 既存ログの移行

現在 `logging` で出力している15ファイルのログを structlog に移行する。

## 受け入れ条件

### ログ基盤
- [x] structlog が `pyproject.toml` の依存に追加されている
- [x] `LOG_LEVEL` 環境変数でログレベルを制御でき、デフォルト値は `DEBUG`
- [x] `LOG_FORMAT=console` 設定時にカラー付きコンソール出力される
- [x] `LOG_FORMAT=json` 設定時にJSON形式で出力される
- [x] ログ出力先は stdout

### acid コンテキスト
- [x] router層で acid が `structlog.bind()` でバインドされ、以降の全ログに `acid` フィールドが自動付与される

### レイヤー別ログ
- [x] router層: リクエスト受信時に `event=request_received, method, path, acid` が info で出力される
- [x] router層: レスポンス返却時に `event=request_completed, status_code, elapsed_ms` が info で出力される
- [x] nodes層: 全12ノードで `event=node_started, node={ノード名}` が info で出力される
- [x] nodes層: 全12ノードで `event=node_completed, node={ノード名}, elapsed_ms` が info で出力される
- [x] infra層: LLM通信で `event=llm_response, provider, elapsed_ms` が info で出力される
- [x] infra層: longterm_memory/user_attributes の取得で elapsed_ms が info で出力される
- [x] db層: DynamoDB操作で `event=dynamo_*, acid, elapsed_ms` が info で出力される

### パフォーマンス計測
- [x] LLM呼び出しの elapsed_ms がログに含まれる
- [x] DB操作の elapsed_ms がログに含まれる
- [x] リクエスト全体の elapsed_ms がログに含まれる

### 既存ログの移行
- [x] 15ファイルの `import logging` / `logging.getLogger(__name__)` が `structlog.get_logger()` に置き換わっている
- [x] 既存のログ出力内容（エラーメッセージ、警告メッセージ）が失われていない

### テスト
- [x] 既存テストが全件パスする（`uv run pytest` がエラーなく完了する）

## 成功指標

- 全15ファイル + infra層3ファイルで構造化ログが出力される
- `LOG_FORMAT=json` 時に全ログ行が有効なJSONとしてパースできる
- acid が全ログに含まれ、リクエスト単位のフィルタリングが可能

## スコープ外

以下はこのフェーズでは実装しません:

- ログのファイル出力（stdout のみ）
- ログローテーション
- 外部ログ基盤（CloudWatch、Datadog等）への送信
- 分散トレーシング（OpenTelemetry等）
- リクエストIDの自動生成（acid を使用）

## 参照ドキュメント

- `docs/ideas/20260321-structured-logging.md` - アイデアファイル
- `docs/core/architecture.md` - アーキテクチャ設計書
- `docs/core/development-guidelines.md` - 開発ガイドライン
