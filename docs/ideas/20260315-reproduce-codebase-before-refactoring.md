# コードベース再現（リファクタリング前の状態）

> 作成日: 2026-03-15
> ステータス: implemented
> 実装日: 2026-03-15
> ステアリングディレクトリ: .steering/20260315-reproduce-codebase-before-refactoring/

## 概要

元プロジェクト（dcmag-first-message-generation-agent）の簡略版を再現し、クリーンアーキテクチャへのリファクタリングを検討するためのベースコードを構築する。

## 背景

### 現状の課題

- 元プロジェクトではビジネスロジック（在庫管理、生成判定等）が router に直接実装されており、テスタビリティや保守性に課題がある
- クリーンアーキテクチャへのリファクタリングを検討するために、まず現状を再現する必要がある

### 解決したいこと

- 元プロジェクトの構造を簡略化しつつ忠実に再現する
- 動作する状態（FastAPI + LangGraph）で再現し、リファクタリング前後の比較を可能にする

## 解決策

### アプローチ

元プロジェクトの4つのデータソースを2つ（longterm_memory, user_attributes）に絞り、LLM は Gemini 2.5 Flash、ガードレールは簡易ルールベース、DynamoDB は moto でモックする簡略版を構築する。

### 設計方針

1. **簡略化**: データソースを2つに絞り、ガードレールはモック実装
2. **動作可能**: FastAPI + LangGraph が実際に動く状態にする
3. **元構造の忠実な再現**: router にビジネスロジックが密結合した状態をそのまま再現する

## 技術スタック

| コンポーネント | 技術 |
|--------------|------|
| API フレームワーク | FastAPI + uvicorn |
| ワークフロー | LangGraph (StateGraph) |
| LLM | Gemini 2.5 Flash (google-genai) |
| 永続化 | DynamoDB (moto でローカルモック) |
| テスト | pytest |
| リント/フォーマット | ruff, mypy |

## API エンドポイント

### POST `/api/v1/first-message/messages`

- 5件のメッセージを生成
- リアルタイム/非リアルタイムそれぞれ在庫（status=0,1）が6件を超える場合は生成しない
- 生成結果を DynamoDB に保存

### GET `/api/v1/first-message/messages`

- 3件のメッセージを返却
- 在庫（status=0,1）が合計3件未満 → 5件生成して結果から3件返す
- リアルタイム/非リアルタイムそれぞれ6件以内 → 在庫から3件返却＋`BackgroundTasks.add_task`で裏で生成
- 6件超 → 在庫から3件返却のみ

### PUT `/api/v1/first-message/messages`

- リクエストボディで `message_id` を指定
- status を 1（表示中）→ 2（選択済み）に更新

### バリデーション

- `acid` は英数字で桁数チェック（dependencies で実装）

## DynamoDB テーブル構造

```
テーブル名: first_messages
- PK: acid (String)
- SK: message_id (String)
- message: メッセージ本文 (String)
- source: 生成ソース ("llm" / "preset")
- status: 0=未選択 / 1=表示中 / 2=選択済み
- category: カテゴリ ("健康", "スポーツ", "音楽", "天気" 等)
- realtime: bool (数時間で陳腐化する話題=True, それ以外=False)
- created_at: 生成日時 (ISO8601)
```

## LangGraph ワークフロー

### 処理フロー

```
POST /api/v1/first-message/messages  { "acid": "..." }
  → [並列] fetch_user_attributes (mock) + fetch_longterm_memory (mock)
  → evaluate_fetch_results
  → parse_for_prompt
  → make_first_messages_all (Gemini 2.5 Flash)
  → evaluate_llm_results
    → [失敗時] load_preset_first_messages
    → [成功時] apply_guardrails (簡易ルールベース)
  → close_node → DynamoDB に生成結果を保存
  → fail_node (エラー時)
  → JSON response: {"messages": [{"message_id": "...", "message": "..."}]}
```

### LLM 出力フォーマット

LLM にはJSONL形式で5件の初発話を生成させる:

```jsonl
{"message": "今日はいい天気ですね！", "realtime": true, "category": "天気"}
{"message": "最近運動していますか？", "realtime": false, "category": "スポーツ"}
{"message": "好きな音楽のジャンルは？", "realtime": false, "category": "音楽"}
{"message": "体調はいかがですか？", "realtime": false, "category": "健康"}
{"message": "今日のニュース見ましたか？", "realtime": true, "category": "天気"}
```

## 現在の構造（リファクタリング前 = 再現対象）

```
src/api/v1/
├── main.py                  # FastAPI エントリポイント
├── first_messages.py        # make_first_message_json(): グラフ実行+JSON生成
├── config.py                # 環境変数から設定読み込み（mock切替含む）
├── dependencies.py          # acid バリデーション
├── router/
│   ├── first_message.py             # GET ルーティング + ビジネスロジック
│   ├── first_message_generate.py    # POST ルーティング + ビジネスロジック
│   └── first_message_state.py       # PUT ルーティング + ステータス更新
├── infra/
│   ├── factory.py                   # mock/実API切替コントロール
│   ├── longterm_memory/
│   │   ├── longterm_memory_client_interface.py
│   │   ├── longterm_memory_client_impl.py
│   │   └── longterm_memory_client_mock.py
│   └── user_attributes/
│       ├── user_attributes_client_interface.py
│       ├── user_attributes_client_impl.py
│       └── user_attributes_client_mock.py
├── services/
│   ├── state.py             # LangGraph State（TypedDict）定義
│   ├── graph.py             # LangGraph StateGraph 構築
│   ├── llm_client.py        # Gemini API 呼び出し
│   ├── guardrail.py         # 簡易ガードレール
│   ├── common.py            # 共通ヘルパ
│   ├── constants.py         # 定数定義
│   └── nodes/               # 各ノード実装
│       ├── fetch_longterm_memory.py
│       ├── fetch_user_attributes.py
│       ├── evaluate_fetch_results.py
│       ├── parse_for_prompt.py
│       ├── make_first_messages_all.py
│       ├── evaluate_llm_results.py
│       ├── load_preset_first_messages.py
│       ├── apply_guardrails.py
│       ├── close_node.py
│       ├── fail_node.py
│       ├── decide_next_node.py
│       └── next_round.py
src/db/
└── dynamo.py                # DynamoDB CRUD操作
```

### infra 切替の仕組み

- `config.py` で環境変数（例: `USE_MOCK_LONGTERM_MEMORY=true`）を読み込み
- `infra/factory.py` が config の設定に基づいて mock または実装クライアントを返却
- interface → impl / mock のパターンで切替可能

## 受け入れ条件

### API 動作
- [ ] POST で5件のメッセージが生成され DynamoDB に保存される
- [ ] GET で在庫状況に応じた3件返却ロジックが動作する
- [ ] PUT で status が 1→2 に更新される
- [ ] acid バリデーションが動作する

### ワークフロー
- [ ] LangGraph の StateGraph が正常に実行される
- [ ] fetch_user_attributes と fetch_longterm_memory が並列実行される
- [ ] Gemini 2.5 Flash でJSONL形式の5件メッセージが生成される
- [ ] ガードレール（簡易ルール）が適用される
- [ ] LLM失敗時にプリセットメッセージにフォールバックする

### インフラ
- [ ] moto で DynamoDB がモックされ、CRUD が動作する
- [ ] infra の factory パターンで mock/実装が切替可能

## スコープ外

### 今回対象外
- クリーンアーキテクチャへのリファクタリング（次フェーズ）
- dice, user_profile データソース
- SSE レスポンス（廃止済み）
- 本番デプロイ関連（ECS等）
- src/utils/ ユーティリティ群

### 将来対応予定
- クリーンアーキテクチャへのリファクタリング
- テストの充実（unit / integration）

## 更新履歴

- 2026-03-15: 初版作成（ブレインストーミングセッション）
