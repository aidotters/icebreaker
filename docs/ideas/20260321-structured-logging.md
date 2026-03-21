# 構造化ログ導入（structlog）

> 作成日: 2026-03-21
> ステータス: implemented
> 実装日: 2026-03-21
> ステアリングディレクトリ: .steering/20260321-structured-logging/
> 優先度: P1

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

## 解決策

### アプローチ

structlog を導入し、全レイヤーで統一的な構造化ログを出力する。acid をコンテキストとしてバインドし、リクエストスコープで全ログに自動付与する。

```python
# 使用イメージ
import structlog

logger = structlog.get_logger()

# router層で acid をバインド
log = logger.bind(acid=acid)
log.info("request_received", method="POST", path="/api/v1/first-message/messages")

# ノード層（バインド済みコンテキストが伝播）
log.info("node_started", node="fetch_user_attributes")
log.info("node_completed", node="fetch_user_attributes", elapsed_ms=45)

# infra層
log.debug("llm_request", provider="ollama", model="gemma3", prompt_length=1200)
log.info("llm_response", provider="ollama", elapsed_ms=3200, token_count=150)
```

### 設計方針

1. **全レイヤーカバー**: router / nodes / infra / db の4層すべてにログを配置
2. **acid コンテキスト伝播**: router層で `bind(acid=...)` し、以降のレイヤーで自動付与
3. **環境別出力形式**: 開発環境はカラー付きコンソール、本番はJSON形式
4. **所要時間の計測**: LLM呼び出し・DB操作の elapsed_ms をログに含める
5. **既存ログの統合**: 現在ある logging ベースのログを structlog に移行

### 代替案と比較

| 案 | メリット | デメリット | 採否 |
|----|---------|-----------|------|
| structlog | context binding が自然、Processor パイプラインで拡張容易 | 依存追加（1パッケージ） | 採用 |
| 標準 logging + JSON フォーマッタ | 依存なし | acid 伝播が手動管理（LoggerAdapter/Filter）、コードが冗長 | 不採用 |

## 実装する機能

### 機能1: ログ基盤設定

structlog の初期設定モジュールを作成する。

**パラメータ/オプション:**
- `LOG_LEVEL`: ログレベル（環境変数、デフォルト: `DEBUG`）
- `LOG_FORMAT`: ログ出力形式（環境変数、`console` or `json`、デフォルト: `console`）

**環境別の動作:**

| 環境変数 `LOG_FORMAT` | 出力形式 | 用途 |
|----------------------|---------|------|
| `console`（デフォルト） | カラー付きコンソール出力 | 開発環境 |
| `json` | JSON形式 | 本番環境 |

### 機能2: router層ログ

リクエスト受信/レスポンス返却をログ出力し、acid をコンテキストにバインドする。

| イベント | レベル | 含める情報 |
|---------|--------|----------|
| リクエスト受信 | info | method, path, acid |
| レスポンス返却 | info | status_code, elapsed_ms |
| リクエスト/レスポンスボディ | debug | body の内容 |
| 例外発生 | error | exception, traceback |

### 機能3: nodes層ログ

各ノードの開始/終了/結果をログ出力する。

| イベント | レベル | 含める情報 |
|---------|--------|----------|
| ノード開始 | info | node名 |
| ノード完了 | info | node名, elapsed_ms, 結果サマリ |
| デフォルト値使用・部分失敗 | warning | node名, 理由 |
| 処理失敗 | error | node名, exception |
| 入出力の詳細 | debug | state の詳細内容 |

**対象ノード:**

| ノード | 固有のログ内容 |
|-------|--------------|
| fetch_user_attributes | 取得件数 |
| fetch_longterm_memory | 取得件数 |
| evaluate_fetch_results | デフォルト値使用の有無 |
| parse_for_prompt | プロンプト文字数 |
| make_first_messages_all | LLM生成メッセージ数, elapsed_ms |
| evaluate_llm_results | 有効/無効メッセージ数, 次ノード判定結果 |
| apply_guardrails | フィルタ前後のメッセージ数, 除外理由 |
| next_round | リトライ回数, 累積メッセージ数 |
| close_node | 最終メッセージ数 |
| fail_node | 失敗理由 |
| load_preset | プリセット使用の旨 |
| decide_next_node | 分岐先 |

### 機能4: infra層ログ

外部サービスとの通信をログ出力する。

| 対象 | イベント | レベル | 含める情報 |
|------|---------|--------|----------|
| LLMクライアント | リクエスト送信 | debug | provider, model, prompt_length |
| LLMクライアント | レスポンス受信 | info | provider, elapsed_ms, token_count |
| LLMクライアント | エラー | error | provider, exception |
| longterm_memory | 取得開始/完了 | info | elapsed_ms, 件数 |
| user_attributes | 取得開始/完了 | info | elapsed_ms, 件数 |

### 機能5: db層ログ

DynamoDB操作をログ出力する。

| イベント | レベル | 含める情報 |
|---------|--------|----------|
| メッセージ保存 | info | acid, 件数, TTL |
| メッセージ取得 | info | acid, 件数, elapsed_ms |
| ステータス更新 | info | acid, message_id |
| 期限切れフィルタ | warning | フィルタされた件数 |
| 操作の詳細 | debug | クエリパラメータ等 |
| エラー | error | exception |

### 機能6: 既存ログの移行

現在 `logging` で出力している15ファイルのログを structlog に移行する。

## 受け入れ条件

### ログ基盤
- [ ] structlog が依存に追加されている
- [ ] `LOG_LEVEL` 環境変数でログレベルを制御できる（デフォルト: DEBUG）
- [ ] `LOG_FORMAT=console` でカラー付きコンソール出力される
- [ ] `LOG_FORMAT=json` でJSON形式で出力される
- [ ] ログ出力先は stdout

### acid コンテキスト
- [ ] router層で acid がバインドされ、以降の全ログに自動付与される

### レイヤー別ログ
- [ ] router層: リクエスト受信/レスポンス返却が info で出力される
- [ ] nodes層: 全12ノードで開始/完了が info で出力される
- [ ] infra層: LLM/longterm_memory/user_attributes の通信がログ出力される
- [ ] db層: DynamoDB操作がログ出力される

### パフォーマンス計測
- [ ] LLM呼び出しの elapsed_ms がログに含まれる
- [ ] DB操作の elapsed_ms がログに含まれる
- [ ] リクエスト全体の elapsed_ms がログに含まれる

### 既存ログの移行
- [ ] 既存の logging ベースのログが structlog に移行されている
- [ ] 既存のログ出力内容が失われていない

### テスト
- [ ] 既存テストが通る（ログ追加による既存機能への影響なし）

## スコープ外

### 今回対象外
- ログのファイル出力（stdout のみ）
- ログローテーション
- 外部ログ基盤（CloudWatch、Datadog等）への送信
- 分散トレーシング（OpenTelemetry等）
- リクエストIDの自動生成（acid を使用）

### 将来対応予定
- 外部ログ基盤への送信設定
- 分散トレーシングとの統合
- ログベースのアラート設定

## 技術的考慮事項

### ディレクトリ構成

```
src/
├── api/v1/
│   ├── logging_config.py       # 新規: structlog 設定
│   ├── router/                 # 既存: ログ追加
│   ├── services/
│   │   ├── nodes/              # 既存: ログ追加・移行
│   │   └── ...
│   └── infra/                  # 既存: ログ追加
└── db/                         # 既存: ログ追加
```

### 既存コードとの関係

- 既存の `logging.getLogger(__name__)` を `structlog.get_logger()` に置き換え
- `src/api/v1/config.py` に `LOG_LEVEL`, `LOG_FORMAT` の環境変数設定を追加
- `.env.example` に新しい環境変数を追記

### 依存コンポーネント

| コンポーネント | 用途 |
|--------------|------|
| structlog | 構造化ログライブラリ |

### パフォーマンス考慮

- debug レベルのログ（リクエスト/レスポンスボディ等）は本番では `LOG_LEVEL=INFO` で抑制
- structlog の Processor パイプラインはオーバーヘッドが極めて小さい

### リスクと対策

| リスク | 影響度 | 対策 |
|-------|--------|------|
| 既存テストへの影響 | 低 | ログ追加は副作用のみ、ロジック変更なし |
| debug ログでの機密情報漏洩 | 中 | パスワード・トークン等はログに含めないルールを徹底 |
| ログ出力量による性能影響 | 低 | 本番では INFO レベル以上に制限 |

## 更新履歴

- 2026-03-21: 初版作成（ブレインストーミングセッション）
