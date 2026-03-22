# ドキュメントレビューレポート

> 生成日時: 2026-03-22
> 対象: 全ファイル
> 備考: 前回レポート (`review-report.md`) の指摘は修正済み。本レポートは新規発見の問題のみ

## サマリー

| 観点 | 評価 | 問題数 |
|------|------|--------|
| 完全性 | B | 2件 |
| 最新性 | A | 0件 |
| 正確性 | B | 3件 |
| 分かりやすさ | A | 0件 |
| 一貫性 | B | 1件 |
| **総合評価** | **B** | **6件** |

### レビュー対象ファイル

| ファイル | レビュー済 | 問題数 |
|----------|-----------|--------|
| CLAUDE.md | ✅ | 0件 |
| README.md | ✅ | 0件 |
| docs/core/architecture.md | ✅ | 1件 |
| docs/core/functional-design.md | ✅ | 2件 |
| docs/core/repository-structure.md | ✅ | 1件 |
| docs/core/development-guidelines.md | ✅ | 0件 |
| docs/core/glossary.md | ✅ | 2件 |

### 前回レポートの修正状況

前回 (`review-report.md`) の指摘事項はすべて修正済み:
- ✅ `dynamo_repository.py` のドキュメント追加（CLAUDE.md, architecture.md, repository-structure.md）
- ✅ PUT エンドポイントのアーキテクチャ例外明記

---

## 1. 完全性

### API レスポンスフィールドの欠落

| # | フィールド | ドキュメント | 実際のコード | ファイル |
|---|-----------|-------------|-------------|---------|
| 1 | `expire_at` | GET レスポンス例に含まれない | `_entity_to_dict()` が `expire_at` を返す | functional-design.md:307-320 |

### 未記載ディレクトリ

| # | ディレクトリ | 推奨対応 |
|---|------------|----------|
| 2 | `phases/` （phase-0〜phase-4のスナップショット） | repository-structure.md に参考用ディレクトリとして追記、または `.gitignore` に追加 |

---

## 2. 最新性

全ドキュメントの最終更新日は 2026-03-22 であり、コードの最終更新日と同日。問題なし。

---

## 3. 正確性

### コードとの乖離

| # | 項目 | ドキュメント | 実際 | ファイル |
|---|------|-------------|------|----------|
| 1 | GET レスポンス例に `acid` フィールドが含まれる | `"acid": "user123"` | `_entity_to_dict()` は `acid` を含めない（`message_id`, `message`, `source`, `status`, `category`, `realtime`, `created_at`, `expire_at` のみ） | functional-design.md:310 |
| 2 | infra 命名規則に `interface` 種別が残存 | `{サービス名}_client_{種別}.py（種別: interface, impl, mock）` | Gateway IF は `domain/gateways/` に移動済み。`infra/` に `*_interface.py` は存在しない | repository-structure.md:143 |
| 3 | MessageStatus=0 の日本語名が `UNSELECTED` と不一致 | `0=未表示` | コードは `UNSELECTED = 0`（未選択）。`DISPLAYED = 1`（表示済み）と対比すると「未表示」の意味は近いが、英名との対応がずれている | architecture.md:177, glossary.md:226 |

### 存在しないパス

該当なし。

---

## 4. 分かりやすさ

全ドキュメントで概要・構造・具体例が適切に記載されており、問題なし。

曖昧表現（`等`）は 9 箇所あるが、いずれも列挙の省略として自然な用法。

---

## 5. 一貫性

### 用語の不統一

| # | 項目 | 出現パターン | 推奨 |
|---|------|-------------|------|
| 1 | MessageStatus=0 の日本語訳 | architecture.md/glossary.md: `未表示` / コード: `UNSELECTED`（未選択） | `未選択` に統一（コード `UNSELECTED` に合わせる）、または `未選択（未表示）` と補足 |

### フォーマットの不統一

該当なし。

---

## 6. 改善提案

### 優先度: 高

- [x] **functional-design.md GET レスポンス例の修正** (L307-320): `acid` フィールドを削除し、`expire_at` フィールドを追加。実際の `_entity_to_dict()` の返り値と一致させる
- [x] **repository-structure.md infra 命名規則の修正** (L143): `（種別: interface, impl, mock）` から `interface` を削除 → `（種別: impl, mock）`

### 優先度: 中

- [x] **architecture.md / glossary.md のステータス名称統一**: `0=未表示` を `0=未選択` に修正（`UNSELECTED` に合わせる）

### 優先度: 低

- [x] **repository-structure.md に `phases/` ディレクトリの説明追加**: リファクタリングフェーズ別スナップショット（開発参考用）として記載

---

## 7. 次のアクション

- [x] `/update-docs --from-report` を実行して自動更新
- [x] functional-design.md の GET レスポンス例を修正（`acid` 削除、`expire_at` 追加）
- [x] repository-structure.md L143 から `interface` を削除
- [x] architecture.md / glossary.md のステータス名称を `未選択` に統一
- [x] repository-structure.md に `phases/` ディレクトリを追記
