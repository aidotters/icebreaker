# 要求内容

## 概要

現行コードベースのアーキテクチャ課題（Infra→Services の逆依存、Router 層へのビジネスロジック漏れ、DB 層へのビジネスルール混在）を解消し、クリーンアーキテクチャの原則に沿った構造へ段階的にリファクタリングする。Strangler Fig パターンにより、既存コードを壊さず安全に移行する。

## 背景

### 現状の課題

1. **Infra→Services の逆依存**: `llm_client_ollama.py` および `llm_client_gemini.py` が `services/llm_client.py` の `SYSTEM_PROMPT` をインポートしており、infra 層が services 層に依存している
2. **Router 層にビジネスロジックが漏れている**: 在庫容量計算（`max(0, INVENTORY_LIMIT - current_inventory["realtime"])`）が `first_message.py` と `first_message_generate.py` の計3箇所に重複
3. **DB 層にビジネスルールが混在**: TTL 計算（`REALTIME_TTL_SECONDS` / `NON_REALTIME_TTL_SECONDS`）や在庫カウント（`count_inventory`）が `dynamo.py` に存在
4. **グラフ実行がサービスとしてカプセル化されていない**: グラフの実行が `first_messages.py` ラッパーで簡易的に呼ばれている
5. **マジックナンバーの使用**: メッセージステータスが `0`, `1`, `2` のマジックナンバーで管理されている

### 解決したいこと

- 依存方向を Router → Services → Infra の一方向に統一する
- ビジネスロジックを Services 層（ドメイン層）に集約し、重複を排除する
- ドメインモデル（Entity, Value Object）を明示的に定義する
- 情報ソース追加・並列取得を容易にする拡張性を確保する

## スナップショット管理

各 Phase 完了時に `phases/` ディレクトリにプロジェクト全体のスナップショットを保存し、同時に git tag を付与する。スナップショットと git tag のダブルで検証可能な体制とする。

```
phases/
├── phase-0-original/     # 現行コードベースのスナップショット
├── phase-1-domain/       # Phase 1 完了コード
├── phase-2-interfaces/   # Phase 2 完了コード
├── phase-3-integration/  # Phase 3 完了コード
└── phase-4-optimization/ # Phase 4 完了コード
```

- 各 Phase ディレクトリにプロジェクト全体のコピー（`src/`, `tests/`, `docs/` 等）を保存
- 各 Phase 完了時に git tag を付与（`git diff` で Phase 間の差分を確認可能）
- `src/` が作業ディレクトリとして段階的にリファクタリングされる

## 実装対象の機能

### 0. Phase 0: 原本保存

- 現行コードベースのスナップショットを `phases/phase-0-original/` に保存
- リファクタリング開始前の原本として、いつでも差分比較・復帰可能にする

### 1. Phase 1: ドメイン層定義 + 逆依存解消

- `src/api/v1/domain/` ディレクトリにドメインモデルを新規定義
  - Entity: `FirstMessage`（永続化メッセージ）
  - Value Object: `MessageStatus`（`UNSELECTED=0` / `DISPLAYED=1` / `SELECTED=2`）、`Inventory`（在庫/容量管理）
- `SYSTEM_PROMPT` を infra 層からアクセス可能な場所に移動し、逆依存を解消
- 外部から見える振る舞いは一切変えない

### 2. Phase 2: Repository/Gateway インターフェース定義

- Gateway Interface（ポート）を定義: `SourceGateway`, `LlmGateway`, `GuardrailGateway`, `MessageRepository`
- 既存 `infra/` クライアントおよび `db/dynamo.py` をアダプターとして接続
- TTL 計算・在庫カウントを DB 層からドメイン層（`Inventory` Value Object / `MessageRepository`）に分離

### 3. Phase 3: Router→Domain 接続

- Use Case `GenerateFirstMessages` を定義し、メッセージ生成フロー全体をオーケストレーション
- Router が Use Case 経由でドメインロジックを呼び出すように段階的に置換
- Router 層に漏れていた在庫容量計算の重複を Use Case に集約

### 4. Phase 4: 全体最適化

- ソース追加パターンの定型化（SourceGateway 実装 + グラフノード + エッジ追加）
- ノード整理とグラフ構造の最適化
- テスト基盤整備

## 受け入れ条件

### Phase 0: 原本保存
- [x] `phases/phase-0-original/` に現行コードベースのスナップショットが保存されている
- [x] git tag `phase-0-original` が付与されている

### Phase 1: ドメイン層定義 + 逆依存解消
- [x] `phases/phase-1-domain/` にスナップショットが保存されている
- [x] `src/api/v1/domain/entities/` に `FirstMessage` Entity が `dataclass` で定義され、`message_id`, `acid`, `status`, `realtime`, `expire_at`, `created_at`, メッセージ本文を持つ
- [x] `src/api/v1/domain/value_objects/` に `MessageStatus` が Enum として定義され、`UNSELECTED=0`, `DISPLAYED=1`, `SELECTED=2` を持つ
- [x] `src/api/v1/domain/value_objects/` に `Inventory` が `frozen dataclass` で定義され、在庫容量計算ロジック（`max(0, INVENTORY_LIMIT - count)`）を持つ
- [x] `SYSTEM_PROMPT` が `src/api/v1/domain/constants.py` に移動され、`infra/llm/` が `services/` をインポートしていない
- [x] `ruff check .` でリントエラーが0件
- [x] `mypy .` で型エラーが0件
- [x] `uv run pytest` で既存テストがすべてパスする

### Phase 2: Repository/Gateway インターフェース定義
- [x] `phases/phase-2-interfaces/` にスナップショットが保存されている
- [x] `src/api/v1/domain/gateways/` に `SourceGateway`, `LlmGateway`, ~~`GuardrailGateway`~~, `MessageRepository` のインターフェース（ABC）が定義されている（GuardrailGateway は実装方針変更により不要: ガードレールはグラフのリトライループと不可分）
- [x] `dynamo.py` の `count_inventory` から在庫カウントのビジネスロジック（realtime/non-realtime 分離）がドメイン層の `Inventory` に移動している
- [x] `dynamo.py` の `save_messages` から TTL 計算ロジックが `MessageRepository` アダプター実装に移動し、Entity の `expire_at` から変換される
- [x] 既存 `infra/` クライアントがそれぞれ対応する Gateway インターフェースのアダプターとして機能している
- [x] `uv run pytest` で既存テストがすべてパスする

### Phase 3: Router→Domain 接続
- [x] `phases/phase-3-integration/` にスナップショットが保存されている
- [x] `src/api/v1/domain/use_cases/` に `GenerateFirstMessages` Use Case が定義されている
- [x] `first_message.py` と `first_message_generate.py` の在庫容量計算（計3箇所）が Use Case に集約され、Router に重複がない
- [x] Router が Use Case 経由でドメインロジックを呼び出している
- [x] API の外部インターフェース（リクエスト/レスポンス形式）が変更前と同一
- [x] `uv run pytest` で既存テストがすべてパスする

### Phase 4: 全体最適化
- [x] `phases/phase-4-optimization/` にスナップショットが保存されている
- [x] SourceGateway の新規追加手順が「Gateway 実装 + ノード定義 + エッジ2本追加」の定型パターンとして実装されている
- [x] 新規ドメインロジック（Entity, Value Object, Use Case）に対するユニットテストが存在する
- [x] テストカバレッジが 80% 以上
- [x] `uv run pytest` で全テストがパスする

## 成功指標

- 依存方向の違反が0件（`infra/` → `services/` のインポートがゼロ）
- Router 層のビジネスロジック重複が0箇所
- DB 層のビジネスルール混在が0箇所
- 各 Phase 完了時に既存テストが100%パスする
- 新規ドメインロジックのテストカバレッジ 80% 以上

## スコープ外

以下はこのフェーズでは実装しません:

- API エンドポイントの追加・変更（外部インターフェースは不変）
- 新しい情報ソースの実装（`LocationGateway`, `ScheduleGateway` 等）
- インフラ環境（AWS）の変更

## 参照ドキュメント

- `docs/ideas/20260321-clean-architecture-refactoring-plan.md` - アイデアファイル（本計画の元ネタ）
- `docs/core/architecture.md` - 現行アーキテクチャ設計書
- `docs/core/development-guidelines.md` - 開発ガイドライン
- `docs/core/repository-structure.md` - リポジトリ構造定義書
