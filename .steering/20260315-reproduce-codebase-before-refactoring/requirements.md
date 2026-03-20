# 要求内容

## 概要

元プロジェクト（dcmag-first-message-generation-agent）の簡略版を再現し、クリーンアーキテクチャへのリファクタリングを検討するためのベースコードを構築する。データソースを2つ（longterm_memory, user_attributes）に絞り、FastAPI + LangGraph が動作する状態で再現する。

## 背景

- 元プロジェクトではビジネスロジック（在庫管理、生成判定等）が router に直接実装されており、テスタビリティや保守性に課題がある
- クリーンアーキテクチャへのリファクタリングを検討するために、まず現状（リファクタリング前）を再現する必要がある
- 動作する状態で再現し、リファクタリング前後の比較を可能にする

## 実装対象の機能

### 1. POST `/api/v1/first-message/messages` - メッセージ生成
- 5件のファーストメッセージを LangGraph ワークフロー経由で生成する
- リアルタイム/非リアルタイムそれぞれ在庫（status=0,1）が6件を超える場合は生成をスキップする
- 生成結果を DynamoDB に保存する。ただし保存時にリアルタイム/非リアルタイムそれぞれ在庫上限6件を超えないよう、超過分は保存しない

### 2. GET `/api/v1/first-message/messages` - メッセージ取得
- 在庫から3件のメッセージを返却する
- 在庫（status=0,1）が合計3件未満の場合、5件生成して結果から3件返す（在庫上限6件を超える分は保存しない）
- リアルタイム/非リアルタイムそれぞれ6件以内の場合、在庫から3件返却し BackgroundTasks で裏で生成する（在庫上限6件を超える分は保存しない）
- リアルタイム/非リアルタイムともに6件超の場合、在庫から3件返却のみ

### 3. PUT `/api/v1/first-message/messages` - ステータス更新
- リクエストボディで message_id を指定し、status を 1（表示中）→ 2（選択済み）に更新する

### 4. LangGraph ワークフロー
- fetch_user_attributes と fetch_longterm_memory を並列実行する
- evaluate_fetch_results → parse_for_prompt → make_first_messages_all（Gemini 2.5 Flash）
- evaluate_llm_results で成功/失敗を判定する
- 失敗時: load_preset_first_messages にフォールバックする
- 成功時: apply_guardrails（簡易ルールベース）を適用する
- close_node で DynamoDB に保存する

### 5. インフラストラクチャ
- DynamoDB CRUD 操作（moto でモック）
- infra factory パターンで mock/実装クライアントを切替可能にする
- acid バリデーション（dependencies で実装）

## 受け入れ条件

### API 動作
- [x] POST `/api/v1/first-message/messages` で5件のメッセージが生成され、リアルタイム/非リアルタイムそれぞれ在庫上限6件を超えない範囲で DynamoDB に保存される
- [x] GET `/api/v1/first-message/messages` で在庫が3件未満の場合、生成後に3件返却される
- [x] GET `/api/v1/first-message/messages` で在庫が3件以上の場合、在庫から3件返却される
- [x] GET `/api/v1/first-message/messages` で在庫がリアルタイム/非リアルタイムそれぞれ6件以内の場合、BackgroundTasks で裏生成が実行される
- [x] PUT `/api/v1/first-message/messages` で status が 1→2 に更新される
- [x] acid パラメータが英数字でない場合、バリデーションエラーが返却される

### ワークフロー
- [x] LangGraph の StateGraph が正常に実行され、5件のメッセージを生成する
- [x] fetch_user_attributes と fetch_longterm_memory が並列実行される
- [x] Gemini 2.5 Flash で JSONL 形式の5件メッセージが生成される
- [x] ガードレール（簡易ルールベース）が適用され、100文字超のメッセージまたはNGワードを含むメッセージが除外される
- [x] LLM 失敗時にプリセットメッセージにフォールバックする

### インフラ
- [x] moto で DynamoDB がモックされ、CRUD（作成・読取・更新）が動作する
- [x] infra の factory パターンで mock/実装クライアントが環境変数で切替可能である
- [x] 環境変数 `USE_MOCK_LONGTERM_MEMORY`, `USE_MOCK_USER_ATTRIBUTES` で mock が有効化される

## 成功指標

- すべての API エンドポイント（POST/GET/PUT）が正常に動作すること
- LangGraph ワークフローが正常フロー・異常フロー（フォールバック）の両方で動作すること
- moto による DynamoDB モックでテストが実行可能であること

## スコープ外

以下はこのフェーズでは実装しません:

- クリーンアーキテクチャへのリファクタリング（次フェーズ）
- dice, user_profile データソース
- SSE レスポンス（廃止済み）
- 本番デプロイ関連（ECS 等）
- src/utils/ ユーティリティ群

## 参照ドキュメント

- `docs/ideas/20260315-reproduce-codebase-before-refactoring.md` - アイデアファイル
