# ドキュメントレビューレポート

> 生成日時: 2026-03-20
> 対象: 全ファイル

## サマリー

| 観点 | 評価 | 問題数 |
|------|------|--------|
| 完全性 | A | 0件 |
| 最新性 | A | 0件 |
| 正確性 | B | 2件 |
| 分かりやすさ | A | 0件 |
| 一貫性 | B | 1件 |
| **総合評価** | **B** | **3件** |

### レビュー対象ファイル

| ファイル | レビュー済 | 問題数 |
|----------|-----------|--------|
| CLAUDE.md | ✅ | 0件 |
| README.md | ✅ | 0件 |
| docs/core/architecture.md | ✅ | 1件 |
| docs/core/functional-design.md | ✅ | 1件 |
| docs/core/repository-structure.md | ✅ | 1件 |
| docs/core/development-guidelines.md | ✅ | 0件 |
| docs/core/glossary.md | ✅ | 0件 |

## 1. 完全性

### モジュールカバレッジ

全モジュール・ノード・インフラクライアントがドキュメントに記載されています。

- `src/api/v1/router/` の3ファイル: ✅ 記載済み
- `src/api/v1/services/nodes/` の11ノード: ✅ 記載済み（`decide_next_node.py`含む）
- `src/api/v1/infra/` の3サブディレクトリ + `factory.py`: ✅ 記載済み
- `src/api/v1/` の共通ファイル（`main.py`, `config.py`, `dependencies.py`, `first_messages.py`）: ✅ 記載済み
- `src/db/dynamo.py`: ✅ 記載済み
- `tests/` の全テストファイル（6ファイル + conftest.py）: ✅ 記載済み
- `scripts/init_dynamodb.py`: ✅ 記載済み

### 設定項目カバレッジ

`.env.example` と `config.py` の全設定項目が README.md に記載されています。

| 設定項目 | .env.example | config.py | README.md |
|----------|-------------|-----------|-----------|
| LLM_PROVIDER | ✅ | ✅ | ✅ |
| OLLAMA_BASE_URL | ✅ | ✅ | ✅ |
| OLLAMA_MODEL | ✅ | ✅ | ✅ |
| GOOGLE_API_KEY | ✅ | ✅ | ✅ |
| USE_MOCK_LONGTERM_MEMORY | ✅ | ✅ | ✅ |
| USE_MOCK_USER_ATTRIBUTES | ✅ | ✅ | ✅ |
| AWS_DEFAULT_REGION | ✅ | ✅ | ✅ |
| AWS_ACCESS_KEY_ID | ✅ | ✅ | ✅ |
| AWS_SECRET_ACCESS_KEY | ✅ | ✅ | ✅ |
| DYNAMODB_TABLE_NAME | ✅ | ✅ | ✅ |
| DYNAMODB_ENDPOINT_URL | ✅ | ✅ | ✅ |

### 定数カバレッジ

`constants.py` の全定数が `glossary.md` の定数テーブルに記載: ✅

## 2. 最新性

ドキュメントとコードは同一コミット（2026-03-20）で更新されており、最新性に問題はありません。

| 対象 | 最終更新 |
|------|---------|
| docs/core/ | 2026-03-20 |
| src/ | 2026-03-20 |
| CLAUDE.md | 2026-03-20 |
| README.md | 2026-03-20 |

## 3. 正確性

### コードとの乖離

| # | 項目 | ドキュメント | 実際 | ファイル |
|---|------|------------|------|----------|
| 1 | `decide_next_node.py` のノード名 | repository-structure.md:86 に「条件分岐ルーティングノード」と記載 | 実際にはノード関数ではなく、2つのルーティング関数 `decide_after_llm_eval()` と `decide_after_guardrails()` を定義。graph.pyでは `add_conditional_edges` の引数として使用されており、`add_node` では登録されていない。ノード数は実質10ノード + 条件分岐関数 | docs/core/repository-structure.md:86 |
| 2 | グラフノード数 | functional-design.md:145 に「11ノードの処理フローを定義」と記載 | graph.py の `add_node` は10個（fetch_user_attributes, fetch_longterm_memory, evaluate_fetch_results, parse_for_prompt, make_first_messages_all, evaluate_llm_results, apply_guardrails, load_preset, close_node, next_round, fail_node = 11個）。ただし `decide_next_node` はノードとして登録されていないため「11ノード」は正確。repository-structure.md のノード一覧に `decide_next_node.py` が含まれることで誤解を招く | docs/core/repository-structure.md:86 |

**補足**: graph.py を再確認すると `add_node` は11回呼ばれており（fail_node含む）、functional-design.md の「11ノード」は正確。ただし repository-structure.md:86 の `decide_next_node.py` の説明「条件分岐ルーティングノード」は、実際にはグラフノードではなく条件分岐関数を提供するモジュールであり、記述が誤解を招く。

### 存在しないパス

記載されている全パスの存在を確認しました。問題ありません。

- `Dockerfile`: ✅ 存在
- `docker-compose.yml`: ✅ 存在
- `.python-version`: ✅ 存在
- `main.py`: ✅ 存在
- `scripts/init_dynamodb.py`: ✅ 存在
- 全 `src/` パス: ✅ 存在
- `docs/ideas/`, `docs/ref/`: ✅ 存在

### シグネチャ検証

| 項目 | ドキュメント記載 | 実際のコード | 結果 |
|------|---------------|------------|------|
| `FirstMessageState` フィールド | functional-design.md:63-73 | state.py:4-13 | ✅ 一致 |
| `validate_acid` パターン | architecture.md:183 | dependencies.py:7 | ✅ 一致 |
| `factory.get_llm_client()` | functional-design.md:160 | factory.py:18 | ✅ 一致 |
| `factory.get_user_attributes_client()` | functional-design.md:161 | factory.py:29 | ✅ 一致 |
| `factory.get_longterm_memory_client()` | functional-design.md:162 | factory.py:7 | ✅ 一致 |
| 定数値（GENERATION_COUNT=5等） | glossary.md:235-245 | constants.py:1-13 | ✅ 全一致 |

## 4. 分かりやすさ

### 概要・説明の充実度

全ドキュメントが適切な概要、コード例、パラメータ説明を含んでいます。

| ドキュメント | 概要 | コード例 | パラメータ説明 |
|-------------|------|---------|-------------|
| architecture.md | ✅ | ✅ (Mermaid図) | ✅ |
| functional-design.md | ✅ | ✅ (シーケンス図+コード) | ✅ |
| repository-structure.md | ✅ | ✅ (ツリー構造) | ✅ |
| development-guidelines.md | ✅ | ✅ (コード例豊富) | ✅ |
| glossary.md | ✅ | N/A | ✅ |
| CLAUDE.md | ✅ | ✅ | ✅ |
| README.md | ✅ | ✅ (curl例) | ✅ |

### 曖昧表現

「適宜」「必要に応じて」「いい感じ」等の曖昧表現は検出されませんでした。

## 5. 一貫性

### 命名の不統一

| # | 項目 | 出現パターン | 場所 | 推奨 |
|---|------|------------|------|------|
| 1 | Mermaid図のノード名 `load_preset` vs ファイル名 `load_preset_first_messages.py` | architecture.md Mermaid図では `LP[load_preset]`、graph.py でも `graph.add_node("load_preset", load_preset_first_messages)` と登録。一方 repository-structure.md:88 では `load_preset_first_messages.py` と記載 | architecture.md:117, repository-structure.md:88 | 整合しているが、ノード登録名 `load_preset` とファイル名 `load_preset_first_messages.py` の不一致はコードレベルの判断なのでドキュメント上は問題なし。**対応不要** |

### フォーマット統一

- 見出しレベル: ✅ 全ドキュメントで `#` → `##` → `###` の順序
- コードブロック: ✅ 全て言語指定あり（python, bash, mermaid, toml）
- リスト: ✅ `-` で統一
- テーブル: ✅ ヘッダー + 区切り線あり

### 用語の統一

主要な用語は全ドキュメントで統一されています。

| 用語 | 表記 | 統一状況 |
|------|------|---------|
| アカウントID | `acid` | ✅ 統一 |
| ファーストメッセージ | ファーストメッセージ | ✅ 統一 |
| ガードレール | ガードレール | ✅ 統一 |
| LangGraph | LangGraph | ✅ 統一 |
| DynamoDB | DynamoDB | ✅ 統一 |

## 6. 改善提案

### 優先度: 低

- [x] repository-structure.md:86 の `decide_next_node.py` の説明を「条件分岐ルーティングノード」から「条件分岐ルーティング関数（`decide_after_llm_eval`, `decide_after_guardrails`）」に修正し、グラフノードではなくルーティング関数を提供するモジュールであることを明確化
- [x] functional-design.md:145 の「11ノードの処理フロー」の後に `decide_next_node.py` が条件分岐関数（ノードではない）を提供する旨の注記を追加検討

## 7. 次のアクション

- [x] 上記の低優先度改善を `/update-docs` で反映（任意）
- 全体的にドキュメント品質は高く、コードとの整合性も良好です
