# Pydantic BaseModel 2重構造への State 変更

> 作成日: 2026-03-21
> ステータス: implemented
> 実装日: 2026-03-21
> ステアリングディレクトリ: .steering/20260321-pydantic-basemodel-nested-state/

## 概要

現在 TypedDict で定義されている `FirstMessageState` を、Pydantic BaseModel の2重構造（`SourceState` + `FirstMessageState`）に変更する。

## 背景

### 現状の課題

- `FirstMessageState` が `TypedDict` のフラットな辞書構造で、元のコードベースにあった Pydantic BaseModel の2重構造（SourceState を内包する設計）が失われている
- ソース毎の情報（user_attributes, longterm_memory）が dict として直接保持されており、型安全性が低い

### 解決したいこと

- 元のコードベースの設計思想（SourceState による情報ソースの型安全な管理）を復元する
- Pydantic BaseModel によるバリデーション・型チェックの恩恵を受ける

## 解決策

### アプローチ

`SourceState(BaseModel)` を導入し、`FirstMessageState` を `BaseModel` に変更する。

**変更後のスキーマ:**

```python
from pydantic import BaseModel, Field
from typing import Any

class SourceState(BaseModel):
    acid: str
    information: Any = Field(default_factory=list)

class FirstMessageState(BaseModel):
    acid: str
    user_attributes: SourceState
    longterm_memory: SourceState
    prompt: str = ""
    messages: list[dict] = Field(default_factory=list)
    accumulated_messages: list[dict] = Field(default_factory=list)
    retry_count: int = 0
    error: str = ""
    is_success: bool = False
```

### 設計判断

- **2ソースのみ**: profile, dice は不要。user_attributes と longterm_memory の2ソース構成を維持
- **`all` フィールド不要**: 集約用の SourceState は設けない
- **`generate_n` / `pick_n` 不要**: 現在の `constants.py` の定数で制御する
- **`model_validator` 不要**: 防御的バリデーションは入れない
- **candidates/accepted はトップレベル**: `messages` / `accumulated_messages` がそのまま担当。SourceState には持たせない

## 実装する機能

### 機能1: SourceState モデルの追加
- `src/api/v1/services/state.py` に `SourceState(BaseModel)` を定義
- `acid` と `information` フィールドのみ

### 機能2: FirstMessageState の BaseModel 化
- TypedDict から BaseModel に変更
- `user_attributes` / `longterm_memory` を `SourceState` 型に変更

### 機能3: 全ノードのアクセスパターン変更
- 辞書アクセス `state["key"]` → 属性アクセス `state.key` に変更
- ソース情報: `state["user_attributes"]` (dict) → `state.user_attributes.information` (SourceState 経由)

### 機能4: LangGraph との互換性対応
- `graph.py` の StateGraph が BaseModel を扱えるか確認・対応

## 受け入れ条件

### SourceState モデル
- [ ] `SourceState(BaseModel)` が `acid` と `information` を持つ
- [ ] `information` のデフォルト値が空リスト

### FirstMessageState
- [ ] `BaseModel` を継承している
- [ ] `user_attributes` と `longterm_memory` が `SourceState` 型
- [ ] `messages`, `accumulated_messages` はトップレベルに存在

### ノード互換性
- [ ] 全ノードが属性アクセスで state を操作する
- [ ] 既存テストが通る

### LangGraph 互換性
- [ ] StateGraph が BaseModel ベースの State で正常に動作する

## スコープ外

- profile / dice ソースの追加
- generate_n / pick_n によるソース毎の生成数制御
- model_validator による防御的バリデーション
- candidates / accepted の SourceState への移動
- parse_info モジュールの実装

## 技術的考慮事項

### 影響範囲
- `src/api/v1/services/state.py` - スキーマ定義
- `src/api/v1/services/nodes/` - 全ノード（アクセスパターン変更）
- `src/api/v1/services/graph.py` - LangGraph StateGraph 定義
- `src/api/v1/first_messages.py` - State 初期化
- `src/api/v1/router/` - State の生成・参照箇所
- `tests/` - テストコード

### リスクと対策
- **リスク1**: LangGraph の StateGraph が Pydantic BaseModel をサポートしない可能性 → **対策**: LangGraph ドキュメントで互換性を事前確認。必要に応じて `.model_dump()` 等で dict 変換
- **リスク2**: 全ノードのアクセスパターン変更による広範な修正 → **対策**: 段階的に変更し、各ノード単位でテスト
