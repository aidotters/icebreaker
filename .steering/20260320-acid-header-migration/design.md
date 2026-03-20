# 設計書

## アーキテクチャ概要

Router レイヤーの依存関数 `validate_acid` を変更し、`Query` パラメータから `Header` パラメータへ取得元を切り替える。クリーンアーキテクチャの依存方向（router → services → infra）は変更しない。

```
クライアント
    │
    │ X-Account-Id: xxx  (HTTPヘッダー)
    ▼
Router レイヤー (dependencies.py: validate_acid)
    │ acid を抽出・バリデーション
    ▼
Service / DB レイヤー（変更なし）
```

## コンポーネント設計

### 1. `src/api/v1/dependencies.py` - 共通依存関数

**責務**:
- `X-Account-Id` ヘッダーから acid を取得
- 正規表現バリデーション

**実装の要点**:
- `fastapi.Header` を使用し、`alias="X-Account-Id"` でヘッダー名を指定
- 既存のバリデーションロジック（正規表現 `^[a-zA-Z0-9]{1,64}$`）を維持
- ヘッダー未指定時は HTTP 422 を返す

```python
from fastapi import Header, HTTPException

def validate_acid(x_account_id: str = Header(..., alias="X-Account-Id")) -> str:
    if not re.match(r"^[a-zA-Z0-9]{1,64}$", x_account_id):
        raise HTTPException(
            status_code=422,
            detail="acid must be alphanumeric and between 1 and 64 characters",
        )
    return x_account_id
```

### 2. `src/api/v1/router/first_message.py` - GET エンドポイント

**責務**:
- メッセージ取得

**実装の要点**:
- 変更不要。既に `Depends(validate_acid)` を使用しているため、`dependencies.py` の変更が自動的に反映される

### 3. `src/api/v1/router/first_message_generate.py` - POST エンドポイント

**責務**:
- メッセージ生成

**実装の要点**:
- 変更不要。既に `Depends(validate_acid)` を使用しているため、`dependencies.py` の変更が自動的に反映される

### 4. `src/api/v1/router/first_message_state.py` - PUT エンドポイント

**責務**:
- ステータス更新

**実装の要点**:
- `UpdateStatusRequest` モデルから `acid` フィールドと `validate_acid` バリデータを削除
- エンドポイント関数に `acid: str = Depends(validate_acid)` パラメータを追加
- `request.acid` の参照を `acid` に変更

## データフロー

### acid 取得フロー（変更後）
```
1. クライアントが X-Account-Id ヘッダー付きでリクエスト送信
2. FastAPI が validate_acid 依存関数を実行
3. Header から X-Account-Id の値を取得
4. 正規表現バリデーションを実施
5. バリデーション成功時: acid 文字列をエンドポイント関数に渡す
6. バリデーション失敗時: HTTP 422 を返却
```

## エラーハンドリング戦略

### エラーパターン

| 状況 | HTTPステータス | レスポンス |
|------|--------------|-----------|
| `X-Account-Id` ヘッダー未指定 | 422 | FastAPI 標準のバリデーションエラー |
| `X-Account-Id` の値が不正 | 422 | `"acid must be alphanumeric and between 1 and 64 characters"` |

## テスト戦略

### ユニットテスト
- `validate_acid` 関数の単体テスト（ヘッダーからの取得）

### APIテスト
- GET/POST/PUT の各エンドポイントで `X-Account-Id` ヘッダーを使用したテスト
- ヘッダー未指定時のエラーレスポンステスト
- ヘッダー値が不正な場合のバリデーションエラーテスト

## 依存ライブラリ

新しいライブラリの追加は不要。

## ディレクトリ構造

```
変更対象:
  src/api/v1/dependencies.py          # Header に変更
  src/api/v1/router/first_message_state.py  # UpdateStatusRequest から acid 削除、Depends 追加
  tests/test_api.py                   # テストのヘッダー方式への更新
```

## 実装の順序

1. `dependencies.py` の `validate_acid` を `Header` 方式に変更
2. `first_message_state.py` の `UpdateStatusRequest` から acid を削除し、`Depends` 方式に変更
3. テストを `X-Account-Id` ヘッダー方式に更新
4. 品質チェック（pytest, ruff, mypy）

## セキュリティ考慮事項

- acid がURLから除外されることで、サーバーログやブラウザ履歴への露出リスクが低減する
- バリデーションロジックは現行と同一のため、セキュリティレベルは維持される

## パフォーマンス考慮事項

- ヘッダーからの値取得はクエリパラメータと同等のパフォーマンスであり、影響なし

## 将来の拡張性

- ヘッダーベースの識別子取得は、将来的な認証ミドルウェア導入時にそのまま活用可能
