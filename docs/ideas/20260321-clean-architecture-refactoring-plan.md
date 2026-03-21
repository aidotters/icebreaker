# クリーンアーキテクチャ段階的リファクタリング計画

> 作成日: 2026-03-21
> ステータス: draft
> 優先度: P1

## 概要

現行コードベースのアーキテクチャ課題（逆依存、ビジネスロジックの漏れ等）を解消し、クリーンアーキテクチャの原則に沿った構造へ段階的にリファクタリングする。Strangler Fig パターンにより、既存コードを壊さず安全に移行する。

## 背景

### 現状の課題

- **Infra→Services の逆依存**: `llm_client_ollama.py` が `services/llm_client.py` の `SYSTEM_PROMPT` をインポートしており、infra 層が services 層に依存している
- **Router 層にビジネスロジックが漏れている**: 在庫管理ロジックが 3 箇所に重複している
- **DB 層にビジネスルールが混在**: TTL 計算や在庫カウントが `dynamo.py` に存在している
- **グラフ実行がサービスとしてカプセル化されていない**: グラフの実行が適切に抽象化されていない
- **データ取得ノードの拡張性**: ユーザー属性と長期記憶は LangGraph のファンアウトで並列実行済み。ソース追加時はノード + エッジ追加で対応可能

### 解決したいこと

- 依存方向の一貫性を確保し、ドメイン層を中心としたアーキテクチャにする
- ビジネスロジックを適切な層に集約し、重複を排除する
- 情報ソース追加・並列取得を容易にする拡張性を確保する
- 学習成果を実際の本番プロジェクト（AWS 上で検証フェーズ中）に適用する

## 解決策

### アプローチ

Issue-based アプローチ（低リスクから順に課題を解決）と書籍アプローチ（ドメイン層から外側へ構築）のハイブリッド。Strangler Fig パターンにより、新旧コードを並行稼働させ安全に移行する。

### 設計方針

1. **Inside-Out 構築**: ドメイン層（Entity, Value Object, Use Case）を先に定義し、外側のインターフェース層・インフラ層へ向かって構築する
2. **Strangler Fig パターン**: 既存コードの横に新しいクリーンアーキテクチャコードを構築し、インターフェースで接続。問題発生時は旧実装へ即座に戻せる
3. **低リスク優先**: Phase 1（外部インターフェース変更なし）から着手し、段階的にリスクの高い変更へ進む

### 代替案と比較

| 案 | メリット | デメリット | 採否 |
|----|---------|-----------|------|
| Issue-based のみ（課題を個別修正） | 各修正が小さく理解しやすい | 全体設計なしに進むため整合性が取れない | 不採用 |
| 書籍アプローチのみ（ドメインから構築） | 理論的に正しい順序 | 最初のフェーズが大きくリスクが高い | 不採用 |
| ハイブリッド（上記の統合） | 低リスクかつ設計の一貫性を両立 | 計画が複雑 | 採用 |

## ドメイン設計

### Entity

**FirstMessage** -- 永続化されるメッセージ

| 属性 | 説明 |
|------|------|
| `message_id` | ビジネス識別子 |
| `acid` | 対象ユーザー |
| `status` | メッセージライフサイクル管理 |
| `realtime` | ビジネス分類 |
| `expire_at` | 有効期限（人間が読めるタイムスタンプ） |
| `created_at` | 作成タイムスタンプ |
| message body | メッセージ本文 |

- ライフサイクル: 生成 → 保存 → 配信 → 期限切れ
- `ttl` は Entity に含めない（DynamoDB TTL 機構用の技術的表現であり、インフラの関心事。MessageRepository 実装が `expire_at` から変換して付与する）

**FirstMessageState** -- LangGraph StateGraph の生成プロセス状態

| 属性 | 現フィールド | 説明 |
|------|-------------|------|
| `acid` | `acid` | 対象ユーザー |
| `user_attributes` | `user_attributes` (SourceState) | ユーザー属性の取得結果 |
| `longterm_memory` | `longterm_memory` (SourceState) | 長期記憶の取得結果 |
| `prompt` | `prompt` | ソースデータを LLM 用に変換した文字列 |
| `messages` | `messages` | 今回ラウンドの LLM 生成結果 |
| `accumulated_messages` | `accumulated_messages` | リトライ時の累積メッセージ |
| `retry_count` | `retry_count` | リトライ回数 |
| `error` | `error` | エラー情報 |
| `is_success` | `is_success` | 処理成否 |

- ライフサイクル: 開始 → ソース取得 → プロンプト生成 → LLM 生成 → 評価 → (リトライ) → 完了/失敗
- FirstMessage とフィールドが重複するが、目的が異なる（「生成プロセスの状態」vs「配信可能なメッセージ」）
- FirstMessageState → FirstMessage への変換は Use Case の責務

**SourceData** -- 各情報ソースの DTO 群（ソースごとにデータ形状が大きく異なるため、ソース別 DTO）

### Value Object

**MessageStatus** -- メッセージのライフサイクル状態
- `UNSELECTED` (0): 未選択（生成直後）
- `DISPLAYED` (1): 表示中（クライアントに配信済み）
- `SELECTED` (2): 選択済み（ユーザーが選択）
- 現行コードではマジックナンバー（0, 1, 2）で管理されており、これを明示的な Value Object にする

**Inventory** -- 在庫/容量管理
- realtime / non-realtime のユーザー別上限（`INVENTORY_LIMIT`）
- 容量計算ロジック

### Use Case

**GenerateFirstMessages** -- メッセージ生成フロー全体のオーケストレーション
- 処理完了時に FirstMessageState → FirstMessage への変換を担当

### Gateway Interface（ポート）

**SourceGateway** -- 情報ソースの共通インターフェース

```
SourceGateway.fetch() → 各ソース固有のDTO → parse_for_prompt で文字列化
```

- 実装: `UserAttributesGateway`, `LongtermMemoryGateway`
- 将来: `LocationGateway`, `ScheduleGateway`, `WebSearchGateway`

**LlmGateway** -- LLM 呼び出し

**GuardrailGateway** -- コンテンツフィルタリング

```
messages: list[FirstMessage]
    ↓ GuardrailGateway.filter(messages)
    ↓
filtered_messages: list[FirstMessage]  # OKなものだけ残る
```

- 本番では外部 API 呼び出し（LLM Gateway と同レベル）

**MessageRepository** -- メッセージ永続化
- FirstMessage Entity の保存・取得
- DynamoDB 実装が内部で `expire_at` を付与

### ドメイン構造まとめ

```
Domain
├── Entity
│   ├── FirstMessage          # 永続化されるメッセージ
│   ├── FirstMessageState     # 生成プロセスの状態
│   └── SourceData            # 各ソースのDTO群
├── Value Object
│   ├── MessageStatus         # メッセージライフサイクル状態（未選択/表示中/選択済み）
│   └── Inventory             # 在庫/容量管理
├── Use Case
│   └── GenerateFirstMessages # 生成フローのオーケストレーション
└── Gateway Interface
    ├── SourceGateway          # 情報ソース共通IF
    ├── LlmGateway             # LLM呼び出し
    ├── GuardrailGateway       # コンテンツフィルタ
    └── MessageRepository      # メッセージ永続化
```

## 実装する機能

### ロードマップ（段階的開発）

| Phase | 機能 | 概要 | リスク |
|-------|------|------|--------|
| 0 | 原本保存 | 現行コードベースのスナップショット | なし |
| 1 | ドメイン層定義 + 逆依存解消 | Entity, Value Object, Use Case を定義し、Infra→Services の逆依存を解消 | 最小（外部IF変更なし） |
| 2 | Repository/Gateway IF 定義 | インターフェース定義、既存 DB/Infra をアダプターとして接続 | 低（データフロー不変） |
| 3 | Router→Domain 接続 | Router から Use Case 経由で呼び出すよう段階的に置換 | 中（Router 変更がAPI動作に影響しうるが、IF自体は不変） |
| 4 | 全体最適化 | ノード整理、テスト基盤整備、グラフ構造最適化 | 中（Services 構造変更だが、Phase 1-3 の基盤上で安全） |

### Phase 1: ドメイン層定義 + 逆依存解消

ドメインモデル（Entity, Value Object, Use Case）を新規定義し、「何がドメインか」を明確にする。同時に `llm_client_ollama.py` → `services/llm_client.py` の逆依存を解消する。

- 外部から見える振る舞いは一切変わらない
- 新しいコードを既存コードの横に構築

### Phase 2: Repository/Gateway インターフェース定義

Repository と Gateway のインターフェースを定義し、既存の DB 層・Infra 層をアダプターとして接続する。

- ビジネスルール（TTL 計算、在庫カウント等）を DB 層から分離
- データフロー自体は変わらず、ロジックの配置のみ変更

### Phase 3: Router→Domain 接続

既存 Router を維持しつつ、内部的に Use Case を呼び出すように段階的に置換する。

- Router 層に漏れていたビジネスロジックを Use Case へ集約
- API インターフェース自体は不変

### Phase 4: 全体最適化

Phase 1-3 の基盤上で、Services 層をグラフ中心に再構築し、テスト基盤を整備する。

- ソース追加時のパターン整備（SourceGateway 実装 + グラフノード追加の定型化）
- ノードの整理とグラフ構造の最適化

## 受け入れ条件

### Phase 1
- [ ] ドメインモデル（Entity, Value Object, Use Case）が定義されている
- [ ] Infra→Services の逆依存が解消されている
- [ ] 既存テストがすべてパスする

### Phase 2
- [ ] Gateway Interface / Repository Interface が定義されている
- [ ] 既存 DB/Infra がアダプターとして接続されている
- [ ] TTL 計算・在庫カウントが DB 層から分離されている

### Phase 3
- [ ] Router が Use Case 経由でドメインロジックを呼び出している
- [ ] Router 層のビジネスロジック重複が解消されている
- [ ] API の外部インターフェースが不変である

### Phase 4
- [ ] ソース追加パターンが定型化されている（SourceGateway 実装 + ノード + エッジ追加）
- [ ] グラフ構造が最適化されている
- [ ] テスト基盤が整備されている

### テスト
- [ ] 各 Phase 完了時に既存テストがすべてパスする
- [ ] 新規ドメインロジックに対するユニットテストが存在する

## スコープ外

### 今回対象外
- API エンドポイントの追加・変更
- 新しい情報ソースの実装（LocationGateway 等）
- インフラ環境（AWS）の変更

### 将来対応予定
- 情報ソース追加: `LocationGateway`, `ScheduleGateway`, `WebSearchGateway`（SourceGateway 実装 + グラフノード追加で対応。LangGraph ファンアウトにより自動的に並列実行される）
- 本番プロジェクトへの成果適用

## 技術的考慮事項

### ディレクトリ構成

```
FirstMessages/
├── phases/
│   ├── phase-0-original/     # 現行コードベースのスナップショット
│   ├── phase-1-domain/       # Phase 1 完了コード
│   ├── phase-2-interfaces/   # Phase 2 完了コード
│   ├── phase-3-integration/  # Phase 3 完了コード
│   └── phase-4-optimization/ # Phase 4 完了コード
├── src/                      # 作業ディレクトリ（段階的にリファクタリング）
├── tests/
└── docs/
```

- 各 Phase ディレクトリにプロジェクト全体のコピーを保存
- 各 Phase 完了時に git tag を付与（`git diff` で Phase 間の差分を確認可能）
- `src/` が作業ディレクトリとして段階的にリファクタリングされる

### 既存コードとの関係

- `services/state.py` の `FirstMessageState` → ドメイン層の Entity として再定義
- `services/llm_client.py` の `SYSTEM_PROMPT` → ドメイン層またはLlmGateway側に移動
- `db/dynamo.py` の TTL 計算・在庫カウント → ドメイン層の Inventory / MessageRepository に分離
- `infra/` の各クライアント → Gateway Interface のアダプター実装として再接続

### グラフ構造の方針

```
# 現状（LangGraph ファンアウトで並列実行）:
START ──┬── fetch_user_attributes ──┬── evaluate_fetch_results → ...
        └── fetch_longterm_memory ──┘

# 将来（ソース追加時も同じパターンでノード追加）:
START ──┬── fetch_user_attributes ──┬── evaluate_fetch_results → ...
        ├── fetch_longterm_memory ──┤
        ├── fetch_location ─────────┤
        └── fetch_schedule ─────────┘
```

- LangGraph のファンアウト機構をそのまま活用し、各ソースを独立したグラフノードとして維持する
- ソース追加時は「SourceGateway 実装 + ノード定義 + START→ノード→evaluate のエッジ 2 本」の定型パターンで対応
- 各ノードが独立しているため、ワークフローをフローチャートとして可視化しやすい
- ノードごとにテスト・デバッグが可能で、障害時の切り分けも容易

### DynamoDB 属性のドメイン帰属

| 属性 | 帰属先 | 理由 |
|------|--------|------|
| `message_id` | FirstMessage Entity | ビジネス識別子 |
| `acid` | FirstMessage Entity | ビジネス概念: 対象ユーザー |
| `status` | FirstMessage Entity | メッセージライフサイクル管理 |
| `realtime` | FirstMessage Entity | ビジネス分類 |
| `expire_at` | FirstMessage Entity | 有効期限（人間が読めるタイムスタンプ） |
| `created_at` | FirstMessage Entity | 作成タイムスタンプ |
| `ttl` | MessageRepository 実装 | DynamoDB TTL 機構用の技術属性（`expire_at` から変換） |

### リスクと対策

| リスク | 影響度 | 対策 |
|-------|--------|------|
| Phase 間の不整合 | 中 | 各 Phase 完了時にスナップショット保存 + git tag |
| 既存テストの破壊 | 高 | 各 Phase で既存テスト全パスを受け入れ条件に含める |
| リファクタリング中の本番影響 | 低 | Strangler Fig パターンにより旧実装への即時復帰が可能 |
| ドメインモデルの設計ミス | 中 | Phase 1 で早期にレビュー、後続 Phase で修正可能 |

### 設計判断の記録

1. **GuardrailResult Value Object は不採用**: ガードレールは `list[FirstMessage]` → `list[FirstMessage]` のフィルタリングであり、専用のラッパーは不要
2. **FirstMessageState を Entity として扱う**: Use Case 内部コンテキストではなく、ビジネス上意味のあるプロセス状態として独自のライフサイクルを持つ
3. **SourceGateway は共通 IF + ソース別 DTO**: データ形状がソースごとに大きく異なるため、DTO は個別だが Gateway IF は統一
4. **各ソースを独立グラフノードとして維持**: LangGraph ファンアウトを活用し、ソースごとに独立ノードとする。ワークフローのフローチャート可視化・ノード単位のテスト・デバッグが容易

## 更新履歴

- 2026-03-21: 初版作成（ブレインストーミングセッション）
