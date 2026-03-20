ご提示いただいた6枚の画像から、プロジェクトの概要、アーキテクチャ、処理フロー、および詳細な実装方針に関する設計ドキュメントを再現しました。
# プロジェクト概要

## 1. 目的

ユーザー向けの「初発話（first message）」を自動生成し、HTTP経由でJSON形式で返却するサービス。外部データ（Dice、長期メモリ、ユーザープロファイル等）を組み合わせて候補メッセージを作成する。

## 2. アーキテクチャ概要

* **API層:** FastAPI (`src/api/v1`)
* **永続化:** DynamoDB (`src/db`)
* **インフラ抽象:** dice, longterm_memory, user_profile 等を factory 経由で切替可能 (`src/api/v1/infra`)
* **共通ユーティリティ:** ロギング（log_idベースの構造化ログ）、日時処理、JSONパース、テキスト正規化 (`src/utils`)
* **言語グラフ:** LangGraph を用いた知識・対話管理 (`src/langgraph` 等)

## 3. 技術スタック

Python 3.x, FastAPI, LangGraph, DynamoDB, Docker, pytest, ruff, mypy, ruff format

## 4. 処理フロー（主要ステップ）

### 全体ワークフロー

1. **リクエスト受付:** クライアントが `acid` を含むリクエストでエンドポイント (`POST /api/v1/first-message/messages`) を呼び出す。
2. **グラフ初期化:** `build_graph(cfg)` を呼び出し、StateGraph をコンパイルする。
3. **ノード実行順序:**
* **並列データ取得:** `fetch_user_profile`, `fetch_user_attributes`, `fetch_dice`, `fetch_long_term_memory` を並列に実行し、結果を `evaluate_fetch_results` で評価。
* **プロンプト構築:** `parse_for_prompt` を経て `make_first_message_all` でLLMを用いて候補メッセージを生成。
* **検証・フィルタリング:** `evaluate_llm_results` の判定に基づき、プリセット読み込み (`load_preset_first_messages`) またはガードレール適用 (`apply_guardrails_prepare` -> `apply_guardrails_emit`) を行う。
* **終了処理:** 最終的な結果を `close_node` またはエラー時の `fail_node` で集約。



### `make_first_message_all` 内部ステップ（Mermaid再現）

```mermaid
graph TD
    MI["Input: combined state (state.profile / state.attributes / state.dice / state.history)"] --> MB["build_prompt(source='all', combined_information)"]
    MB --> MC["call_llm(prompt_for_all)"]
    MC --> MD["Receive response (JSONL / choices / text)"]
    MD --> ME["parse_response -> rows"]
    ME --> MF["extract_text / normalize_candidates"]
    MF --> MG["postprocess: sanitize / truncate / attach provenance"]
    MG --> MH["deduplicate & scoring (global)"]
    MH --> MALL["emit candidates -> populate state.all & per-source src_state.candidates"]
    MALL --> AG["forward to apply_guardrails_prepare / downstream"]
    MC -- "|LLM error / rate-limit|" --> ML["LLM error -> map_upstream_error -> fail_node / optional fallback"]
    ME -- "|parse fail|" --> MP["parse error -> log & skip row"]
    MALL -- "|no candidates|" --> MPF["handle empty -> maybe load preset or fail_node"]

```

## 5. 主要モジュールの責務（リファクタ後）

| ディレクトリ / ファイル | 責務 |
| --- | --- |
| `src/api/v1/first_messages.py` | 出力の集約を提供。StateGraph実行からJSONを構築する。 |
| `src/api/v1/services/graphs.py` | ノードラッパーを集め、LangGraphのStateGraphを構築・コンパイルする。 |
| `src/api/v1/services/llm.py` | LLMへのHTTP呼出し (`call_llm`) とレスポンス正規化。 |
| `src/api/v1/services/guardrail.py` | Guardrailサービス呼出し (`call_guardrail`) と判定ロジック。 |
| `src/api/v1/services/common.py` | 共通ユーティリティ（URL組立、認証ヘッダ、上流エラーのマッピング等）。 |
| `src/api/v1/services/constants.py` | 定数や構成に関する定義（プロンプト名や返却数など）。 |
| `src/api/v1/services/nodes/` | 各ノードの具象実装（`fetch_...`, `make_...`, `apply_...`, `fail_node` 等）。 |
| `src/api/v1/response_utils.py` | JSON-first 用のビルダ（成功時の payload / エラー payload の生成）。 |
| `src/api/v1/config.py` | 環境変数からの設定読み込み（LLM/GuardrailsのベースURL、APIキー等）。 |

## 6. 実装上の制約・方針

* **言語:** docstring / コメントは日本語で記述する。
* **ドキュメント:** 実装ファイル / テストファイルとも冒頭にそのファイルの概要・目的を簡潔に記述する。
* **エラーハンドリング:**
* 上流（LLM/Guardrail）からのエラーは `common.py` で適切な `HTTPException` やエラーオブジェクトに変換。
* 非UTF-8やパース失敗は集約処理内で例外化し、HTTP 500等として扱う。
* 軽微な失敗（個別候補の検査失敗等）はログに記録し、その候補をスキップして処理を継続する。


* **テスト:** `pytest` ベース。LLM/Guardrail呼出しのモック、出力集約の検証、エラーパスの検証を中心に構成。

---

追加でいただいた8枚の画像に基づき、前回の内容をさらに深掘りした「アーキテクチャ詳細設計書」としてドキュメントを再構成・詳細化しました。

リポジトリ構造からエラーハンドリング、開発・テスト戦略まで網羅しています。

---

# アーキテクチャ詳細設計：dcmag-first-message-generation-agent

## 1. 概要

本ドキュメントは、開発者が実装全体を理解できるように各コンポーネントの役割、データフロー、主要ファイルの所在、運用上の注意点を詳細にまとめたものです。`src/api/v1` 配下のリサーチベースのFirst-Message生成ワークフロー（LangGraphベース）を中心に解説します。

---

## 2. リポジトリ構造（詳細）

```text
src/
 └── src/api/v1/
      ├── main.py                # FastAPIルーティング、依存注入（エントリポイント）
      ├── first_messages.py      # StateGraph実行と集約 (generate_messages_json の実装)
      ├── response_utils.py      # 成功/エラー JSONペイロード組立ユーティリティ
      ├── sse_response.py        # 旧SSE互換shim（廃止方向）
      ├── config.py              # 環境変数読み込みと設定（タイムアウト等）
      ├── infra/                 # infraクライアントの factory と mock 実装
      └── services/
           ├── state.py          # グラフの状態定義 (FirstMessageState TypedDict)
           ├── graphs.py         # LangGraphノードラッパー集約とStateGraph組立
           ├── llm.py            # call_llm とレスポンス正規化ロジック
           ├── guardrail.py      # call_guardrail と判定ロジック
           ├── common.py         # 共通ヘルパ（上流エラーのマッピング等）
           ├── constants.py      # プロンプト名、デフォルト値等
           └── nodes/            # 各ノード実装 (fetch_*, make_first_message, apply_guardrails等)
 ├── src/db/                     # DynamoDB関連（永続化・マイグレーション）
 ├── src/utils/                  # ロギング、日時、JSONパーサ等ユーティリティ
tests/                           # pytestベースのテスト群（unit / integration）
mock/                            # ローカル用mockサービス (mock_services.py)
docs/                            # ドキュメント（本ファイル含む）
scripts/                         # 開発支援スクリプト（リンクチェック、可視化等）
deploy/                          # デプロイ関連（ECSタスク定義等）

```

---

## 3. エントリポイントと API 契約

* **エンドポイント:** `POST /api/v1/first-message/messages`
* **入力バリデーション (Pydantic):**
* `body` に最低限 `acid` を取得（またはヘッダ `X-Account-ID`）。
* `X-Account-ID` ヘッダを優先使用。未指定時は 400 エラー。


* **コンテキスト伝播:**
* `X-Request-ID` があれば `ContextVar` に伝播し、全ログに自動付与。下流サービス（LLM/Guardrail）呼出時にも伝播。


* **レスポンス:**
* 成功時: `{"messages": [{"message_id": "...", "message": "..."}]}`
* エラー時: `HTTPException` を用いて適切なステータスコードで返却。



---

## 4. コア概念: JSON-first と LangGraph

* **JSON-first:** 従来の SSE ストリームを廃止し、同期的に `application/json` を返却する方針。StateGraph の挙動を集約して最終 JSON を構築。
* **StateGraph 構成:**
* ワークフローはノード (`fetch`, `prepare`, `make_first_message`, `apply_guardrails` 等) で表現。
* `graphs.py` が各ノードを繋ぎ、`build_graph(cfg, source=...)` を提供。
* `emit` ノードは `writer` を通じて結果を出力する設計。



---

## 5. データフロー（詳細ステップ）

### 5.1 受信・検証

API層で `acid` を取得し、Pydantic でバリデーション。失敗は 400。

### 5.2 並列データ取得 (`fetch_all_parallel`)

`fetch_user_profile`, `fetch_user_attributes`, `fetch_dice`, `fetch_long_term_memory` を並列実行。各 fetch の失敗は設定に応じて `recoverable` (ログ記録のみ) または `fatal` として扱う。

### 5.3 メッセージ生成 (`make_first_message_all`)

1. **プロンプト構築:** 取得した全情報を統合。
2. **LLM呼出:** `call_llm` を実行。JSONL / choices / plain text 等の多様なフォーマットを正規化。
3. **後処理:** `extract_text` -> `normalize` -> `sanitize` -> `truncate` -> `deduplicate` -> `scoring` を経て候補を `state.all` に格納。

### 5.4 ガードレール適用（2フェーズ）

1. **prepare:** 並列で各候補を `call_guardrail` に送信し、判定結果を state に書き戻す。
2. **emit:** 判定結果から `accepted` なもののみを `writer` に出力。この分離によりテスト可能性を高めている。

### 5.5 集約・返却

`pick_n` に基づきソースごとに上限数を選択し、`generate_messages_json` が最終ペイロードを構築。全候補が除外された場合は、互換性のために `200 OK` + 空の `messages` 配列を返す。

---

## 6. エラーハンドリング・ロギング方針

### エラーハンドリング

* **上流 HTTP エラー:** `common.py` のマッピング関数で解析し、適切な `HTTPException` を返却（上流メタデータも保持）。
* **パース系障害:** 非UTF-8やJSONパース失敗は、集約側で 500。
* **個別候補の失敗:** Guardrail 判定エラー等は候補単位でスキップし、理由は構造化ログに残す。
* **致命的障害:** `fail_node` を経由して早期停止し 5xx。エラーコード・説明・上流メタを含める。

### ロギング・観測（必須項目）

* `request_id` / `acid` / `timestamp` / `module` / `level` / `message`
* LLM呼出メタ（プロンプトID、長さ、upstream ID）
* LLMレスポンスメタ（ステータス、レイテンシ、パース成否）
* Guardrail判定結果（candidate_id、verdict、reason、latency）

---

## 7. 開発・テスト戦略

### テスト分類

* **単体テスト:** `nodes/` 単位の実装を `pytest` で実装。外部依存は `monkeypatch` で差し替え。
* **統合テスト:** `mock/mock_services.py` を利用した E2E テスト。
* **主要ケース:** JSONLパース、非UTF-8ハンドリング、Guardrail並列検査、StateGraphのラウンド制御。

### 運用上の注意

* 本番環境では `INFRA_USE_MOCKS=0`、`SKIP_GUARDRAILS=false` を厳守。
* APIキーは環境変数ではなく、Secrets Manager 等で管理することを推奨。

---

## 8. ワークフロー可視化（Mermaid）

```mermaid
graph TD
    Start(("__start__")) --> FetchAll[fetch_all_parallel]
    
    FetchAll --> FProf[fetch_user_profile]
    FetchAll --> FAttr[fetch_user_attributes]
    FetchAll --> FDice[fetch_dice]
    FetchAll --> FHist[fetch_long_term_memory]
    
    FProf & FAttr & FDice & FHist --> Eval[evaluate_fetch_results]
    
    Eval --> S1[ ]
    style S1 fill:transparent,stroke:transparent
    
    %% プリセット経路
    S1 --> Load[load_preset_first_messages]
    Load --> AGEmit[apply_guardrails_emit]
    AGEmit --> Close[close_node]
    Close --> End(("__end__"))
    
    %% 通常経路
    S1 --> Prep[prepare_first_messages]
    Prep --> MakeAll[make_first_message_all]
    MakeAll --> EvalLLM[evaluate_llm_results]
    
    EvalLLM -- "use_preset" --> Load
    EvalLLM -- "no_preset" --> AGPrep[apply_guardrails_prepare]
    AGPrep --> AGEmit

```
