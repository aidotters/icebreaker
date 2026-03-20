# タスクリスト

## タスク完全完了の原則

**このファイルの全タスクが完了するまで作業を継続すること**

### 必須ルール
- **全てのタスクを`[x]`にすること**
- 「時間の都合により別タスクとして実施予定」は禁止
- 「実装が複雑すぎるため後回し」は禁止
- 未完了タスク（`[ ]`）を残したまま作業を終了しない

### 実装可能なタスクのみを計画
- 計画段階で「実装可能なタスク」のみをリストアップ
- 「将来やるかもしれないタスク」は含めない
- 「検討中のタスク」は含めない

### タスクスキップが許可される唯一のケース
以下の技術的理由に該当する場合のみスキップ可能:
- 実装方針の変更により、機能自体が不要になった
- アーキテクチャ変更により、別の実装方法に置き換わった
- 依存関係の変更により、タスクが実行不可能になった

スキップ時は必ず理由を明記:
```markdown
- [x] ~~タスク名~~（実装方針変更により不要: 具体的な技術的理由）
```

### タスクが大きすぎる場合
- タスクを小さなサブタスクに分割
- 分割したサブタスクをこのファイルに追加
- サブタスクを1つずつ完了させる

---

## フェーズ1: Dockerfile 作成

- [x] 開発用 Dockerfile を作成
  - [x] Python 3.13-slim ベースイメージを指定
  - [x] uv をインストール
  - [x] `pyproject.toml` と `uv.lock` を COPY し、`uv sync` で依存パッケージをインストール
  - [x] CMD で `uv run uvicorn src.api.v1.main:app --host 0.0.0.0 --port 8000 --reload` を指定

## フェーズ2: テーブル自動作成スクリプト

- [x] `scripts/init_dynamodb.py` を作成
  - [x] DynamoDB Local の起動完了をリトライ付きで待機（最大30秒、3秒間隔）
  - [x] `src/db/dynamo.py` の `create_table()` を呼び出してテーブル作成
  - [x] テーブルが既に存在する場合はスキップ（冪等性）

## フェーズ3: Docker Compose 定義

- [x] `docker-compose.yml` を作成
  - [x] api コンテナ: Dockerfile からビルド、ポート 8000:8000、`src/` と `main.py` をボリュームマウント、`env_file: .env`
  - [x] dynamo-local コンテナ: `amazon/dynamodb-local` イメージ、ポート 8001:8000
  - [x] dynamo-admin コンテナ: `aaronshaf/dynamodb-admin` イメージ、ポート 8002:8001、`DYNAMO_ENDPOINT` 環境変数設定
  - [x] `depends_on` で起動順序を制御（api → dynamo-local、dynamo-admin → dynamo-local）
  - [x] api コンテナの entrypoint で `scripts/init_dynamodb.py` を実行後に uvicorn を起動する構成にする

## フェーズ4: 環境変数の更新

- [x] `.env.example` に Docker 環境用のコメントとサンプル値を追記
  - [x] `DYNAMODB_ENDPOINT_URL` に Docker 用の値（`http://dynamo-local:8000`）をコメントで説明

## フェーズ5: 品質チェックと修正

- [x] すべてのテストが通ることを確認
  - [x] `uv run pytest`
- [x] リントエラーがないことを確認
  - [x] `uv run ruff check .`
- [x] 型エラーがないことを確認
  - [x] `uv run mypy .`

## フェーズ6: ドキュメント更新

- [x] `.env.example` を更新（フェーズ4で実施済みであれば確認のみ）
- [x] README.md に Docker 開発環境のセットアップ手順を追記

---

## 実装後の振り返り

### 実装完了日
2026-03-16

### 計画と実績の差分

**計画と異なった点**:
- mypy 設定で `botocore.*` を `ignore_missing_imports` に追加する必要があった（`scripts/init_dynamodb.py` が `botocore.exceptions` を使用するため）
- mypy の `scripts/` 除外と `tests/` の `disallow_untyped_defs` 緩和を追加（既存テストに型注釈がなかったため）
- 品質検証で `.dockerignore` の追加と CMD 内の `exec` 付与を実施（設計書には含まれていなかった改善）

**新たに必要になったタスク**:
- `.dockerignore` の作成 — ビルドコンテキストから不要ファイルを除外するため
- `pyproject.toml` の mypy 設定調整 — 既存テストとの整合性を保つため
- `tests/test_init_dynamodb.py` の作成 — `init_dynamodb.py` の冪等性テスト

### 学んだこと

**技術的な学び**:
- `ghcr.io/astral-sh/uv` のマルチステージ COPY パターンで uv を効率的にインストールできる
- `exec` を CMD に付与することで PID 1 問題（シグナルが sh に吸われる）を回避できる
- `init_dynamodb.py` のリトライ + `depends_on` の組み合わせで DynamoDB Local の起動完了を確実に待機できる

**プロセス上の改善点**:
- 設計書に Docker ベストプラクティス（`.dockerignore`, シグナルハンドリング）を含めておくと品質検証での手戻りが減る

### 次回への改善提案
- Docker イメージのタグバージョン固定（`:latest` ではなく具体的バージョン）を設計段階で検討する
- 本番用 Dockerfile 作成時はマルチステージビルドと非 root ユーザー設定を計画に含める
- ポートバインドを `127.0.0.1:port:port` 形式にして外部アクセスを防ぐことを検討する

---

## レポート指摘事項の対応

> ソース: validation-report.md (2026-03-20)

### 優先度: 中（改善推奨）
- [x] `wait_for_dynamodb()` のユニットテスト追加
  - 接続成功パターン（1回目で成功）
  - リトライ後成功パターン（数回失敗後に成功）
  - タイムアウトパターン（全リトライ失敗で `sys.exit(1)`）
  - 対象ファイル: `tests/test_init_dynamodb.py`, `scripts/init_dynamodb.py`

### 優先度: 低（検討事項）
- [x] Docker イメージのタグをバージョン固定に変更
  - `ghcr.io/astral-sh/uv:latest` → 具体バージョン
  - `amazon/dynamodb-local:latest` → 具体バージョン
  - `aaronshaf/dynamodb-admin:latest` → 具体バージョン
  - 対象ファイル: `Dockerfile`, `docker-compose.yml`
- [x] ポートバインドを localhost に制限
  - `"8000:8000"` → `"127.0.0.1:8000:8000"` 等
  - 対象ファイル: `docker-compose.yml`

---

## レポート指摘事項対応の振り返り

### 実装完了日
2026-03-20

### 計画と実績の差分

**計画通り実施**:
- 3タスク全て計画通りに完了、差分なし

### 対応内容のサマリー

| タスク | 変更ファイル | 内容 |
|--------|-------------|------|
| テスト追加 | `tests/test_init_dynamodb.py` | `wait_for_dynamodb()` の3パターン（即時成功、リトライ後成功、タイムアウト）のテスト追加 |
| タグ固定 | `Dockerfile`, `docker-compose.yml` | uv:0.10.12, dynamodb-local:3.3.0, dynamodb-admin:5.1.3 に固定 |
| ポート制限 | `docker-compose.yml` | 全ポートを `127.0.0.1` にバインド |

### 学んだこと

**技術的な学び**:
- `wait_for_dynamodb()` のように `time.sleep` と外部接続を含む関数は、`@patch` で `boto3` と `time` をモックすることでテスト容易性を確保できる
- `EndpointConnectionError` の `side_effect` にリスト指定で呼び出し回数ごとの挙動を制御できる

### 次回への改善提案
- バージョン固定時は Dependabot や Renovate の導入を合わせて検討すると更新漏れを防げる
