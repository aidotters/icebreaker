# 設計書

## アーキテクチャ概要

TypedDict + dataclass ハイブリッド構成を採用する。`FirstMessageState`（グラフのトップレベル State）を TypedDict に、`SourceState`（ネストされるデータ構造）を dataclass にすることで、LangGraph 公式推奨に準拠しつつネスト構造を維持する。

```
変更前: BaseModel + BaseModel ネスト
  FirstMessageState(BaseModel) → SourceState(BaseModel)

変更後: TypedDict + dataclass ネスト
  FirstMessageState(TypedDict) → SourceState(@dataclass)
```

## コンポーネント設計

### 1. SourceState（dataclass）

**責務**:
- 情報ソース（ユーザー属性、長期記憶等）のデータコンテナ
- ファンアウトノードごとに 1 つの SourceState を返すことで、並列書き込みの名前空間分離を構造的に保証

**実装の要点**:
- `@dataclass` デコレータを使用し、属性アクセス（`.acid`, `.information`）を維持
- デフォルト値あり（`acid: str = ""`, `information: Any = field(default_factory=list)`）
- BaseModel と同じインスタンス化構文（`SourceState(acid="xxx", information=data)`）のため、呼び出し元の変更は不要

### 2. FirstMessageState（TypedDict）

**責務**:
- LangGraph StateGraph のトップレベル State スキーマ
- 各ノードの入出力型定義

**実装の要点**:
- `TypedDict` + `total=False` で全フィールドをオプショナルに
- LangGraph のノードは部分 dict を返す設計のため、`total=False` が必須
- `StateGraph(FirstMessageState)` は TypedDict をそのまま受け付ける

### 3. ノード関数（アクセスパターン変更）

**責務**:
- 各ノードが State から必要なフィールドを読み取り、処理結果を部分 dict で返す

**実装の要点**:
- トップレベルアクセス: `state.field` → `state["field"]`
- ネストアクセス: `state.user_attributes.information` → `state["user_attributes"].information`
- 戻り値は既に `dict` を返しているため変更不要
- 型アノテーション `state: FirstMessageState` は維持（TypedDict は型チェッカーで有効）

## データフロー

### メッセージ生成フロー（変更前後の比較）

```
変更前:
  graph.invoke(FirstMessageState(acid="xxx"))
  → ノード内: state.acid, state.user_attributes.information
  → 戻り値: dict (BaseModel でも invoke 結果は dict)

変更後:
  graph.invoke({"acid": "xxx"})
  → ノード内: state["acid"], state["user_attributes"].information
  → 戻り値: dict (同じ)
```

Use Case 側は `graph.invoke()` に dict を渡し、dict を受け取る。変更前も変更後も戻り値は dict のため、Use Case の変更は不要。

## エラーハンドリング戦略

### 変更なし

既存のエラーハンドリングパターンに変更はない:
- 外部データ取得失敗: デフォルト値の SourceState を返す（`SourceState(acid=state["acid"])`）
- LLM失敗: プリセットにフォールバック
- バリデーション: TypedDict は実行時バリデーションなし（BaseModel でも中間ノード間では走っていなかった）

## テスト戦略

### ユニットテスト

- State 初期化の変更: `FirstMessageState(acid="xxx")` → `{"acid": "xxx"}`
- SourceState 初期化: 変更なし（dataclass も同じ構文）
- 全既存テストの網羅的更新

### 統合テスト

- ファンアウト/ファンインの正常動作確認
- リトライループの正常動作確認
- `graph.invoke()` の入出力が dict であることの確認

## 依存ライブラリ

新規ライブラリの追加なし。`pydantic` の import を `state.py` から除去（他のファイルでは引き続き使用）。

## ディレクトリ構造

```
変更対象ファイル:
src/api/v1/services/
├── state.py                          # SourceState: BaseModel→dataclass, FirstMessageState: BaseModel→TypedDict
├── graph.py                          # 変更なし（StateGraph(FirstMessageState) は TypedDict でも動作）
└── nodes/
    ├── fetch_user_attributes.py      # state.acid → state["acid"]
    ├── fetch_longterm_memory.py      # state.acid → state["acid"]
    ├── evaluate_fetch_results.py     # state.user_attributes → state["user_attributes"]
    ├── parse_for_prompt.py           # state.user_attributes → state["user_attributes"]
    ├── make_first_messages_all.py    # state.prompt → state["prompt"]
    ├── evaluate_llm_results.py       # state.messages → state["messages"], state.error → state["error"]
    ├── apply_guardrails.py           # state.messages → state["messages"]
    ├── decide_next_node.py           # 複数フィールドのアクセスパターン変更
    ├── next_round.py                 # state.accumulated_messages → state["accumulated_messages"]
    ├── close_node.py                 # state.accumulated_messages → state["accumulated_messages"]
    ├── fail_node.py                  # state.error → state["error"]
    └── load_preset_first_messages.py # 変更なし（state からのフィールド読み取りなし）

tests/
├── test_graph.py                     # FirstMessageState(...) → dict リテラル
├── test_next_round_retry.py          # FirstMessageState(...) → dict リテラル
└── test_llm_client.py                # FirstMessageState(...) → dict リテラル
```

## 実装の順序

1. `state.py` の SourceState を dataclass に変更
2. `state.py` の FirstMessageState を TypedDict に変更
3. 全ノードファイル（12ファイル）のアクセスパターンを `state["field"]` に変更
4. テストファイル（3ファイル）の State 初期化を dict リテラルに変更
5. リント・型チェック・テスト実行で品質確認

## パフォーマンス考慮事項

- BaseModel の再帰バリデーションが除去されることで、微小なパフォーマンス改善が期待される
- LLM 呼び出しのレイテンシに比べれば無視できるレベルだが、不要なコストを排除

## 将来の拡張性

- **ソース追加**: `SourceState` 型のフィールドを TypedDict に 1 行追加するだけ
- **Reducer 追加**: 必要に応じて `Annotated[list[dict], operator.add]` 等を追加可能
- **checkpointer 導入時**: dataclass のシリアライズ問題があれば、その時点でフラット化を再検討
