# LangGraph State の TypedDict 移行

> 作成日: 2026-03-22
> ステータス: implemented
> 実装日: 2026-03-22
> ステアリングディレクトリ: .steering/20260322-langgraph-state-typeddict-migration/
> 優先度: P2
> 関連: docs/ideas/20260321-pydantic-basemodel-nested-state.md

## 概要

現在 Pydantic BaseModel で定義している `FirstMessageState` / `SourceState` を、LangGraph 公式推奨の TypedDict + dataclass 構成に移行する。ファンアウト/ファンインの安全性を暗黙の契約から明示的な型定義に引き上げる。

## 背景

### 現状の構成

Phase 4 で TypedDict → Pydantic BaseModel に変更済み（`20260321-pydantic-basemodel-nested-state.md`）:

```python
class SourceState(BaseModel):
    acid: str = ""
    information: Any = Field(default_factory=list)

class FirstMessageState(BaseModel):
    acid: str = ""
    user_attributes: SourceState = Field(default_factory=lambda: SourceState(acid=""))
    longterm_memory: SourceState = Field(default_factory=lambda: SourceState(acid=""))
    prompt: str = ""
    messages: list[dict] = Field(default_factory=list)
    accumulated_messages: list[dict] = Field(default_factory=list)
    retry_count: int = 0
    error: str = ""
    is_success: bool = False
```

### 現状の課題

**1. LangGraph の公式推奨との乖離**

LangGraph 公式ドキュメントにおける State Schema の優先順位:

| 優先度 | Schema 種別 | 用途 |
|--------|-----------|------|
| 1 (推奨) | TypedDict | 標準的なグラフ State |
| 2 | dataclass | デフォルト値が必要な場合 |
| 3 | BaseModel | ランタイムバリデーションが必要な場合 |

公式ドキュメントの記述:
> "The main documented way to specify the schema of a graph is by using a TypedDict. [...] We also support using a Pydantic BaseModel as your graph state if you want recursive data validation (though note that Pydantic is less performant than a TypedDict or dataclass)."

**2. ファンアウト/ファンインでの並列書き込みの安全性**

現在のグラフでは `fetch_user_attributes` と `fetch_longterm_memory` が START からファンアウトで並列実行される。本番環境では 4 ソース、今後さらに増加する想定。

LangGraph のマージ動作:
1. 並列ノードがそれぞれ部分 dict を返す
2. LangGraph が結果を**収集してから順次マージ**する（同時に dict に書き込むわけではない）
3. Reducer なしで**同じキーへの書き込みが競合するとエラー**、異なるキーなら安全

この安全性は State の型（TypedDict / BaseModel）に依存しない。重要なのは**各並列ノードが書き込むキーが衝突しないこと**である。

現在の SourceState ネスト設計はこの点で優れている:
- 各 fetch ノードは**1トップレベルキーのみ**に書き込む（`{"user_attributes": SourceState(...)}`）
- ソースが 4 つに増えても各ノードの書き込みキーは 1 つのまま
- ネスト構造が名前空間の分離を**構造的に保証**する

仮にフラット化した場合、各ノードが複数キーを書き込むことになり（`{"user_attributes_acid": ..., "user_attributes_information": ...}`）、ソース増加に伴いキー数が爆発する。ネスト構造はソース追加に対してスケーラブルである。

**3. BaseModel 固有の既知制限**

| 制限 | 影響 |
|------|------|
| `graph.invoke()` の戻り値が dict（BaseModel インスタンスではない） | Use Case 側で手動変換が必要 |
| ランタイムバリデーションは最初のノード入力のみ | 中間ノード間ではバリデーションが走らない |
| バリデーションエラーのスタックトレースにノード名が出ない | デバッグ困難 |
| 再帰バリデーションによるパフォーマンス劣化 | LLM 呼び出しに比べれば無視できるが不要なコスト |

**4. BaseModel 採用の当初の動機が薄い**

Phase 4 での採用理由は「`.get()` のデフォルト値処理を排除し属性アクセスで型安全にする」だったが:
- 中間ノード間でバリデーションが走らないため、型安全性の恩恵は限定的
- dataclass でも属性アクセスは可能

### 解決したいこと

- LangGraph 公式推奨に準拠し、将来のバージョンアップリスクを低減する
- ファンアウト時のマージ安全性を暗黙の契約からコード上の明示的な定義に引き上げる
- 不要なパフォーマンスコストを排除する

## 解決策

### アプローチ: TypedDict + dataclass ハイブリッド

`SourceState` を dataclass として保持し、`FirstMessageState` を TypedDict に移行する。ネスト構造（`state.user_attributes.information`）を維持しつつ LangGraph 推奨に準拠する。

### 変更後のスキーマ

```python
from dataclasses import dataclass, field
from typing import Any
from typing_extensions import TypedDict

@dataclass
class SourceState:
    acid: str = ""
    information: Any = field(default_factory=list)

class FirstMessageState(TypedDict, total=False):
    acid: str
    # 各ソース = 1トップレベルキー（ファンアウト時の書き込み分離を構造的に保証）
    user_attributes: SourceState
    longterm_memory: SourceState
    # 本番環境で追加予定のソースも同じパターンで追加
    # location: SourceState
    # schedule: SourceState
    prompt: str
    messages: list[dict]
    accumulated_messages: list[dict]
    retry_count: int
    error: str
    is_success: bool
```

**ポイント:** ソース追加時は `SourceState` 型のフィールドを 1 行追加するだけ。各ファンアウトノードは自分のキーのみに書き込むため、並列安全性が維持される。

### 代替案と比較

| 案 | メリット | デメリット | 採否 |
|----|---------|-----------|------|
| A. TypedDict + dataclass ネスト | 属性アクセス維持、LangGraph 準拠 | ノード関数のアクセスパターン変更 | **採用** |
| B. TypedDict + 完全平坦化 | 最もシンプル、Reducer を任意フィールドに適用可能 | 可読性低下、ソース追加時にフィールド爆発 | 不採用 |
| C. BaseModel 維持 + Reducer 明示 | 変更量最小 | 公式推奨外、既知制限が残る | 不採用 |

### ネスト vs フラットの判断根拠

フラット化（案B）を不採用とした理由:

**1. 並列書き込み時の安全性がネスト構造で構造的に保証される**

各ファンアウトノードが書き込むトップレベルキーの数を比較する:

```
ソース数 4（本番想定）の場合:

【ネスト】各ノードは 1 キーのみ書き込む → 計 4 キー
  fetch_user_attributes  → {"user_attributes": SourceState(...)}
  fetch_longterm_memory  → {"longterm_memory": SourceState(...)}
  fetch_location         → {"location": SourceState(...)}
  fetch_schedule         → {"schedule": SourceState(...)}

【フラット】各ノードは N キーを書き込む → 計 8 キー（SourceState 2 フィールド × 4 ソース）
  fetch_user_attributes  → {"user_attributes_acid": ..., "user_attributes_information": ...}
  fetch_longterm_memory  → {"longterm_memory_acid": ..., "longterm_memory_information": ...}
  fetch_location         → {"location_acid": ..., "location_information": ...}
  fetch_schedule         → {"schedule_acid": ..., "schedule_information": ...}
```

ネスト構造では「1ソース = 1トップレベルキー」が構造的に保証され、ソースが増えても各ノードの書き込みキーは常に 1 つのまま。フラット構造では SourceState のフィールド数に比例してキーが増殖し、キー衝突リスクの管理が命名規約依存になる。

**2. ソース追加時のスケーラビリティ**

| 操作 | ネスト | フラット |
|------|--------|---------|
| ソース追加時の TypedDict フィールド追加 | **+1**（`location: SourceState`） | +N（`location_acid`, `location_information`, ...） |
| SourceState にフィールド追加 | **TypedDict 変更不要** | TypedDict に全ソース分のフィールド追加が必要 |
| 名前空間の分離 | **構造的に保証** | 命名規約に依存（`{source}_{field}` の一貫性） |

本番環境は 4 ソースで今後増加する想定のため、ネスト構造のスケーラビリティが重要。

**3. SourceState の部分更新が発生しない**

全ノードの State アクセスパターンを確認した結果:

| ノード | SourceState 読み取り | SourceState 書き込み |
|--------|---------------------|---------------------|
| `fetch_user_attributes` | なし | `user_attributes` 全体を生成 |
| `fetch_longterm_memory` | なし | `longterm_memory` 全体を生成 |
| `evaluate_fetch_results` | `.information` を参照 | 両方を全体として再生成（逐次的に統合） |
| `parse_for_prompt` | `.information` を参照 | なし |
| その他ノード | なし | なし |

各ファンアウトノードは SourceState 全体を生成して返し、`evaluate_fetch_results` で逐次的に統合する。「サブフィールドだけ更新したい」ケースがないため、サブフィールドに Reducer を適用する必要がない。この設計は「並列で異なるオブジェクトに書き込み、後で統合する」パターンを実現している。

**4. 可読性の比較**

```python
# ネスト（採用）: ソースの構造が明確
state["user_attributes"].information
state["longterm_memory"].acid

# フラット（不採用）: フィールド名が冗長、ソース数に比例して増殖
state["user_attributes_information"]
state["longterm_memory_acid"]
```

**5. フラット化が必要になる条件（現時点では該当しない）**

以下のいずれかに該当した場合はフラット化を再検討する:
- 複数ノードが同じ SourceState のサブフィールドを蓄積的に更新する場合（Reducer がサブフィールドに必要）
- LangGraph checkpointer で State を永続化する場合（dataclass のシリアライズ問題）

### 設計判断

1. **ネスト構造を維持（最重要）**: 「並列で異なるオブジェクトに書き込み、後で統合する」パターンにより、ファンアウト時の書き込み安全性を構造的に保証する。本番環境の 4 ソース＋今後の増加に対してスケーラブル
2. **SourceState は dataclass を採用**: 属性アクセス（`state["user_attributes"].information`）を維持し、ノード内のコード変更を最小化
3. **`total=False` を使用**: TypedDict のフィールドをオプショナルにし、各ノードが必要なフィールドのみを返せるようにする（LangGraph のノード戻り値は部分更新）
4. **Reducer は必要に応じて追加**: 現時点では各ファンアウトノードが異なるフィールドを返すため Reducer 不要。将来 `accumulated_messages` 等で蓄積が必要になれば `Annotated[list[dict], operator.add]` を追加

## 実装する機能

### 機能1: SourceState の dataclass 化

- `src/api/v1/services/state.py` の `SourceState` を `BaseModel` → `@dataclass` に変更
- フィールド定義は同一（`acid: str`, `information: Any`）

### 機能2: FirstMessageState の TypedDict 化

- `src/api/v1/services/state.py` の `FirstMessageState` を `BaseModel` → `TypedDict` に変更
- `total=False` でフィールドをオプショナルに

### 機能3: ノード関数のアクセスパターン変更

- `state.field` → `state["field"]`（トップレベルフィールド）
- `state.user_attributes.information` → `state["user_attributes"].information`（ネストフィールド）
- 戻り値は変更不要（既に `dict` を返している）

### 機能4: Use Case 側の対応

- `graph.invoke()` の戻り値は変更前も変更後も `dict` のため、Use Case 側の変更は不要

### 機能5: テスト更新

- State 初期化: `FirstMessageState(acid="xxx")` → `{"acid": "xxx"}` 等
- SourceState: `SourceState(acid="xxx", information=data)` は dataclass のため変更不要

## 受け入れ条件

### State 定義
- [ ] `SourceState` が `@dataclass` で定義されている
- [ ] `FirstMessageState` が `TypedDict` で定義されている
- [ ] `SourceState` のフィールドにデフォルト値がある

### ノード互換性
- [ ] 全ノードが `state["field"]` でトップレベルフィールドにアクセスする
- [ ] ネストアクセス `state["user_attributes"].information` が動作する

### グラフ動作
- [ ] ファンアウト（fetch_user_attributes / fetch_longterm_memory の並列実行）が正常に動作する
- [ ] ファンイン（evaluate_fetch_results への合流）が正常に動作する
- [ ] リトライループ（next_round → make_first_messages_all）が正常に動作する

### テスト
- [ ] 既存テストが全パスする
- [ ] `uv run ruff check .` でリントエラー 0件
- [ ] `uv run mypy .` で型エラー 0件

## スコープ外

- Reducer の追加（現時点ではファンアウトノードが互いに異なるフィールドのみ返すため不要）
- `information: Any` の型付け強化（ソースごとの型定義は別タスク）
- グラフ構造の変更（ノード追加・削除は行わない）

## 技術的考慮事項

### 影響範囲

| ファイル | 変更内容 |
|---------|---------|
| `src/api/v1/services/state.py` | SourceState: BaseModel → dataclass, FirstMessageState: BaseModel → TypedDict |
| `src/api/v1/services/nodes/*.py` | `state.field` → `state["field"]` |
| `src/api/v1/services/graph.py` | `StateGraph(FirstMessageState)` は TypedDict でも動作するため変更不要 |
| `src/api/v1/domain/use_cases/*.py` | `graph.invoke()` の戻り値は dict のため変更なし |
| `tests/test_graph.py` | State 初期化パターンの変更 |
| `tests/test_llm_client.py` | State 初期化パターンの変更（Phase 4 で発見済みの既知影響箇所） |

### リスクと対策

| リスク | 影響度 | 対策 |
|--------|--------|------|
| ノードのアクセスパターン変更漏れ | 中 | `grep -r "state\." src/api/v1/services/nodes/` で属性アクセスを網羅的に検出 |
| テストの State 初期化変更漏れ | 中 | `grep -r "FirstMessageState(" tests/` で漏れを検出 |
| TypedDict の `total=False` と LangGraph の相性 | 低 | LangGraph は TypedDict の部分更新をサポート済み |

### LangGraph バージョン依存

本変更は LangGraph の State Schema サポートに依存する。現在使用中のバージョンで TypedDict + dataclass ネストが動作することを事前に確認すること。

## 更新履歴

- 2026-03-22: 初版作成（LangGraph State 調査結果に基づく）
- 2026-03-22: ネスト vs フラットの判断根拠を強化。本番 4 ソース＋将来増加を前提とした並列書き込み安全性の分析、「1ソース = 1キー」の構造的保証、スケーラビリティ比較を追加
