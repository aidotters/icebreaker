# ドキュメントレビューレポート

> 生成日時: 2026-03-21
> 対象: 全ファイル

## サマリー

| 観点 | 評価 | 問題数 |
|------|------|--------|
| 完全性 | A | 0件 |
| 最新性 | A | 0件 |
| 正確性 | B | 3件 |
| 分かりやすさ | A | 0件 |
| 一貫性 | A | 0件 |
| **総合評価** | **B** | **3件** |

### レビュー対象ファイル

| ファイル | レビュー済 | 問題数 |
|----------|-----------|--------|
| CLAUDE.md | ✅ | 0件 |
| README.md | ✅ | 0件 |
| docs/core/architecture.md | ✅ | 1件 |
| docs/core/functional-design.md | ✅ | 2件 |
| docs/core/repository-structure.md | ✅ | 0件 |
| docs/core/development-guidelines.md | ✅ | 0件 |
| docs/core/glossary.md | ✅ | 0件 |

## 1. 完全性

全モジュール・ノード・API・設定項目がドキュメントに記載されている。

- モジュールカバレッジ: 100%（src/ 以下の全ディレクトリ・ファイルが repository-structure.md に記載）
- ノードカバレッジ: 100%（11ノード + decide_next_node が全て記載。前回指摘の `next_round.py` は修正済み）
- 設定項目カバレッジ: 100%（README.md の環境変数テーブルが config.py の全フィールドをカバー）
- 定数カバレッジ: 100%（glossary.md の定数テーブルが constants.py と完全一致）

問題なし。

## 2. 最新性

docs/core/ と src/ の最終更新日が共に 2026-03-21 であり、同日に更新されている。コミット履歴は4件（initial implementation → acid-header/dynamo-ttl/next-round-retry → ollama llm options → structured logging）で、ドキュメントとコードは同期している。

問題なし。

## 3. 正確性

### コードとの乖離

| # | 項目 | ドキュメント | 実際 | ファイル |
|---|------|-------------|------|----------|
| 1 | Mermaid図: evaluate_llm_results の分岐 | 3分岐（is_success→apply_guardrails, error→fail_node, fallback→load_preset） | 4分岐（+accumulated_messages有り かつ is_success=False → apply_guardrails） | docs/core/architecture.md:112-114 |
| 2 | POST /messages レスポンス例 | `"saved_count": 5` のみ | `saved_count` は実際の保存数（在庫容量依存）。スキップ/失敗時に `"reason"` フィールドあり | docs/core/functional-design.md:303-313 |
| 3 | FirstMessageState 定義 | `user_attributes: SourceState` / `longterm_memory: SourceState`（直接型指定） | `Field(default_factory=lambda: SourceState(acid=""))` でデフォルトファクトリ指定 | docs/core/functional-design.md:70-71 |

**詳細:**

**問題1 — architecture.md Mermaid図の分岐漏れ**

`decide_after_llm_eval` 関数（`src/api/v1/services/nodes/decide_next_node.py:11-29`）の実際の分岐ロジック:

```python
if state.is_success:           → "apply_guardrails"
elif state.error:              → "fail_node"
elif state.accumulated_messages:  → "apply_guardrails"  # ← 図に未記載
else:                          → "load_preset"
```

3番目のパス（`is_success=False` かつ `error` なし かつ `accumulated_messages` あり）は、リトライ中にLLMが失敗した場合に、それまでの累積メッセージでガードレール処理へ進むケースに対応する。architecture.md:103-121 の Mermaid 図にはこのパスが欠落している。

**問題2 — functional-design.md POST /messages レスポンス仕様の不完全性**

実際のコード（`src/api/v1/router/first_message_generate.py`）では3パターンのレスポンスが返される:

| 条件 | レスポンス |
|------|----------|
| 在庫満杯 | `{"messages": [], "skipped": true, "reason": "inventory full"}` |
| 生成失敗 | `{"messages": [], "skipped": false, "reason": "generation failed"}` |
| 正常 | `{"messages": [...], "skipped": false, "saved_count": N}` |

functional-design.md:303-313 には正常系のレスポンス例のみが記載されており、`"reason"` フィールドを含むスキップ/失敗ケースが記載されていない。また `"saved_count": 5` は固定値ではなく在庫容量に依存する値。

**問題3 — functional-design.md FirstMessageState 定義の省略（軽微）**

型アノテーション自体は正確だが、`user_attributes` / `longterm_memory` フィールドのデフォルト値初期化方法（`Field(default_factory=lambda: SourceState(acid="")))`）が省略されている。コード理解には影響しないが、厳密な再現性のためには記載が望ましい。

### 存在しないパス

なし。repository-structure.md に記載された全パスの存在を Glob で確認済み（`main.py`, `scripts/init_dynamodb.py`, `Dockerfile`, `docker-compose.yml`, `.env.example` 含む）。

### CLAUDE.md チェック

| 項目 | 結果 |
|------|------|
| コンポーネント一覧 | src/ のモジュール構造と一致 ✅ |
| Design Patterns | 実装と一致 ✅ |
| Data Flow | 実装と一致（next_round リトライループ含む） ✅ |
| Configuration | config.py と一致 ✅ |

### README.md チェック

| 項目 | 結果 |
|------|------|
| 環境変数テーブル | config.py の全16フィールドと一致 ✅ |
| API エンドポイント | 実際のルーティング（main.py prefix + router paths）と一致 ✅ |
| curl コマンド例 | 正しいURL・ヘッダー ✅ |
| Docker 構成 | Dockerfile / docker-compose.yml が存在 ✅ |

## 4. 分かりやすさ

| 項目 | 結果 |
|------|------|
| 概要説明 | 全セクション冒頭に目的・概要あり ✅ |
| コード例 | 主要APIにcurl例・Pythonコード例あり ✅ |
| 図表 | Mermaid図（アーキテクチャ図、グラフ図、シーケンス図、ER図、状態遷移図）が豊富 ✅ |
| エラー説明 | functional-design.md にエラー分類テーブルあり ✅ |
| 前提条件 | README.md にセットアップ手順が詳細に記載 ✅ |
| 曖昧表現 | 「適宜」「必要に応じて」「〜的な」等の曖昧表現なし ✅ |

問題なし。

## 5. 一貫性

### 命名規則

全ドキュメントで統一:
- クラス名: PascalCase（`Settings`, `FirstMessageState`, `UpdateStatusRequest`）
- 関数名: snake_case（`validate_acid`, `generate_messages`, `build_graph`）
- 定数: UPPER_SNAKE_CASE（`GENERATION_COUNT`, `RETURN_COUNT`, `MAX_RETRY_COUNT`）
- ファイル名: snake_case

### フォーマット統一

| 項目 | 結果 |
|------|------|
| 見出しレベル | # → ## → ### → #### の正しい階層構造 ✅ |
| コードブロック | 全て言語指定あり（`python`, `bash`, `toml`, `mermaid`） ✅ |
| リスト | `-` で統一 ✅ |
| テーブル | ヘッダー + 区切り線あり ✅ |

### 用語の統一

用語の揺れなし。glossary.md の定義に従った用語が全ドキュメントで一貫して使用されている:
- 「ファーストメッセージ」/「First Message」
- 「ガードレール」/「Guardrail」
- 「プリセットメッセージ」/「Preset Message」
- 「acid」（小文字で統一）

問題なし。

## 6. 改善提案

### 優先度: 高

- [x] **architecture.md Mermaid図の修正**: `evaluate_llm_results` から `apply_guardrails` への分岐に `accumulated_messages` パス（`is_success=False` かつ `error` なし かつ `accumulated_messages` あり → `apply_guardrails`）を追加する

### 優先度: 中

- [x] **functional-design.md POST /messages レスポンス仕様の補完**: スキップ時（`"reason": "inventory full"`）と生成失敗時（`"reason": "generation failed"`）のレスポンス例を追加し、`"saved_count": 5` をより現実的な値に変更する

### 優先度: 低

- [x] **functional-design.md FirstMessageState 定義の補完**: `user_attributes` / `longterm_memory` フィールドのデフォルトファクトリ（`Field(default_factory=...)`）を明記する

## 7. 次のアクション

- [ ] `/update-docs` を実行して上記3件の乖離を自動修正
- [ ] 手動で architecture.md の Mermaid 図を修正する場合は、`decide_after_llm_eval` の4分岐を反映
