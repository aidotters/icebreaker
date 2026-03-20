# 要求内容

## 概要

LLM生成→Guardrail通過後に有効メッセージが3件未満の場合、next_roundノードで再生成を行い、累積で3件以上を目指すリトライ機能を実装する。

## 背景

- `next_round.py` が存在するが未使用の状態
- LLM呼び出しで5件生成を指示しているが、Parse失敗やGuardrailでの除外により有効メッセージが3件未満になるケースがある
- 有効メッセージが不足しても再生成する仕組みがないため、ユーザーに返却するメッセージが不足する

## 実装対象の機能

### 1. 有効メッセージ数チェックと条件分岐

Guardrail通過後に有効メッセージの累積数をチェックし、3件（`RETURN_COUNT`）未満であれば`next_round`に遷移する条件分岐をグラフに追加する。

- `apply_guardrails` → `close_node` の直接エッジを条件付きエッジに変更
- 有効メッセージ数が `RETURN_COUNT` 以上、またはリトライ回数が上限に達している場合は `close_node` へ遷移
- それ以外は `next_round` へ遷移

### 2. next_round ノードの実装

`next_round.py` を実装し、メッセージの累積とリトライカウンタの管理を行う。LLM再呼び出し・評価・Guardrailは既存ノード（`make_first_messages_all` → `evaluate_llm_results` → `apply_guardrails`）をループで再利用する。

- 現ラウンドの `messages`（Guardrail通過済み）を `accumulated_messages` に累積する
- リトライカウンタをインクリメントする
- グラフのエッジで `make_first_messages_all` に遷移し、LLM再呼び出しを行う

### 3. リトライカウンタ・累積メッセージ管理

`FirstMessageState` に以下のフィールドを追加する。

- `retry_count: int` - リトライ回数（`next_round` 実行ごとに +1、最大2回 `MAX_RETRY_COUNT`）
- `accumulated_messages: list[dict]` - ラウンド間の有効メッセージの蓄積

## 受け入れ条件

### リトライ動作
- [x] Guardrail通過後の有効メッセージが3件未満の場合、`next_round` に遷移する
- [x] `next_round` は現ラウンドの `messages` を `accumulated_messages` に累積し、`make_first_messages_all` に遷移してLLMを再呼び出しする
- [x] 各ラウンドの有効メッセージ（Guardrail通過後）が `accumulated_messages` に累積される
- [x] `accumulated_messages` + 現ラウンドの `messages` が合計3件（`RETURN_COUNT`）以上になった時点で `close_node` へ遷移しリトライを停止する

### リトライ上限
- [x] 最大2回（`MAX_RETRY_COUNT`）のリトライで `close_node` へ遷移し停止する
- [x] 最大リトライ後に3件未満でも、取得できた分だけレスポンスに含める（エラーにしない）
- [x] リトライ回数が `FirstMessageState.retry_count` で管理される
- [x] 累積メッセージが `FirstMessageState.accumulated_messages` で管理される

### エラーハンドリング
- [x] リトライ中のLLM呼び出しで例外が発生した場合、その回のメッセージは空として扱い、リトライカウンタはインクリメントする（既存の累積メッセージは失わない）

### テスト
- [x] 1回目で3件以上の場合リトライしないケースがテストされている
- [x] 3件未満→リトライ→累積3件以上で停止するケースがテストされている
- [x] 最大リトライ回数（2回）到達で停止するケースがテストされている
- [x] リトライ中のLLMエラー時に既存メッセージが保持されるケースがテストされている

## 成功指標

- Guardrail通過後に有効メッセージが3件未満になる確率が減少する
- 最大リトライ2回の上限により、レイテンシの増加は最大で初回の3倍以内に収まる

## スコープ外

以下はこのフェーズでは実装しません:

- リトライ時のプロンプト最適化（前回失敗した内容を踏まえた生成指示）
- `RETURN_COUNT`・`MAX_RETRY_COUNT` の動的変更（API パラメータ化等）
- リトライ回数のメトリクス収集・モニタリング

## 参照ドキュメント

- `docs/ideas/20260320-next-round-retry.md` - アイデアファイル
- `docs/core/architecture.md` - アーキテクチャ設計書
- `docs/core/functional-design.md` - 機能設計書
