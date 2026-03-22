# 開発ガイドライン (Development Guidelines)

## コーディング規約

### 命名規則

#### 変数・関数

```python
# 変数: snake_case、名詞または名詞句
user_attributes = fetch_user_attributes()
inventory_count = count_inventory(acid)

# 関数: snake_case、動詞で始める
def generate_messages(prompt: str) -> str: ...
def parse_jsonl_response(response_text: str) -> list[dict]: ...
def validate_acid(acid: str) -> str: ...

# 定数: UPPER_SNAKE_CASE
GENERATION_COUNT = 5
RETURN_COUNT = 3
INVENTORY_LIMIT = 6
MAX_MESSAGE_LENGTH = 100

# Boolean: is_, has_ で始める
is_success = True
```

#### クラス・型

```python
# クラス: PascalCase
class Settings(BaseSettings): ...
class UpdateStatusRequest(BaseModel): ...

# Entity: PascalCase + @dataclass
class FirstMessage: ...  # domain/entities/

# Value Object: PascalCase + @dataclass(frozen=True) or IntEnum
class Inventory: ...     # domain/value_objects/
class MessageStatus(IntEnum): ...  # domain/value_objects/

# Gateway インターフェース (ABC): PascalCase（domain/gateways/ に配置）
class SourceGateway(ABC): ...
class LlmGateway(ABC): ...
class MessageRepository(ABC): ...

# アダプター実装: PascalCase + Client サフィックス
class UserAttributesClientImpl(SourceGateway): ...
class LlmClientOllama(LlmGateway): ...

# 開発用モック: PascalCase + Mock サフィックス
class UserAttributesClientMock(SourceGateway): ...

# TypedDict / dataclass: PascalCase
class FirstMessageState(TypedDict, total=False): ...
@dataclass
class SourceState: ...
```

### コードフォーマット

**ツール**: Ruff (リンター + フォーマッター)

**設定** (`pyproject.toml`):
```toml
[tool.ruff]
target-version = "py313"
line-length = 120
```

- **インデント**: 4スペース (PEP 8準拠)
- **行の長さ**: 最大120文字
- **型チェック**: mypy (`disallow_untyped_defs = true`)

### エラーハンドリング

**原則**:
- 外部データ取得失敗: デフォルト値を使用して続行（グレースフルデグラデーション）
- LLM失敗: プリセットメッセージにフォールバック
- バリデーションエラー: `HTTPException` で適切なステータスコードを返却
- 個別メッセージの検証失敗: そのメッセージのみスキップして続行

```python
# 外部データ取得: 失敗時はデフォルト値（SourceState で返却）
try:
    client = get_user_attributes_client()
    attributes = client.fetch(state["acid"])
    return {"user_attributes": SourceState(acid=state["acid"], information=attributes)}
except Exception as e:
    logger.error("failed to fetch user attributes", exception=str(e))
    return {"user_attributes": SourceState(acid=state["acid"])}

# バリデーション: HTTPExceptionで返却
if not re.match(r"^[a-zA-Z0-9]{1,64}$", acid):
    raise HTTPException(status_code=422, detail="acid must be alphanumeric and between 1 and 64 characters")
```

**structlog のログ出力規約**:
- f-string ではなくキーワード引数でコンテキストを渡す（JSON出力時のパース可能性のため）
- `structlog.get_logger()` でロガーを取得
- `structlog.contextvars.bind_contextvars()` で acid 等のリクエストスコープ情報をバインド

### Gateway/Repository パターン

新しい外部サービスを追加する際の手順:

1. **Gateway IF を `domain/gateways/` に定義**
2. **アダプター実装を `infra/` に作成**（`*_impl.py` + `*_mock.py`）
3. **`factory.py` にファクトリ関数を追加**、`config.py` にモックフラグを追加

```python
# 1. Gateway インターフェース (domain/gateways/new_service_gateway.py)
from abc import ABC, abstractmethod

class NewServiceGateway(ABC):
    @abstractmethod
    def fetch(self, key: str) -> dict: ...

# 2. 実装 (infra/new_service/new_service_client_impl.py)
class NewServiceClientImpl(NewServiceGateway):
    def fetch(self, key: str) -> dict:
        # 本番API呼び出し
        ...

# 3. モック (infra/new_service/new_service_client_mock.py)
class NewServiceClientMock(NewServiceGateway):
    def fetch(self, key: str) -> dict:
        return {"mock": "data"}
```

**情報ソース追加の定型パターン**: `SourceGateway` を実装するアダプターを `infra/` に作成 + グラフノード定義 + エッジ2本追加。

## Git運用ルール

### コミットメッセージ規約

**フォーマット**:
```
<type>(<scope>): <subject>
```

**Type**:
- `feat`: 新機能
- `fix`: バグ修正
- `docs`: ドキュメント
- `style`: コードフォーマット
- `refactor`: リファクタリング
- `test`: テスト追加・修正
- `chore`: ビルド、補助ツール等

**例**:
```
feat(nodes): ガードレールノードにカスタムNGワードリスト対応を追加
fix(dynamo): 在庫カウントでrealtimeフィルタが正しく動作しない問題を修正
docs(core): アーキテクチャ設計書を更新
```

## テスト戦略

### テストの種類

#### ユニットテスト

**対象**: 個別のノード関数、ガードレールロジック、ユーティリティ関数

**カバレッジ目標**: 80%+

**例**:
```python
class TestGuardrails:
    def test_check_message_valid(self):
        """正常なメッセージはTrueを返す"""
        assert check_message("こんにちは！") is True

    def test_check_message_too_long(self):
        """100文字超のメッセージはFalseを返す"""
        assert check_message("あ" * 101) is False

    def test_check_message_ng_word(self):
        """NGワードを含むメッセージはFalseを返す"""
        assert check_message("暴力的な表現") is False
```

#### 統合テスト

**対象**: LangGraphワークフロー全体のフロー

**例**:
```python
class TestGraphIntegration:
    def test_full_graph_with_mock_llm(self):
        """モックLLMで正常系フローが完走する"""
        ...

    def test_full_graph_llm_failure_fallback(self):
        """LLM失敗時にプリセットにフォールバックする"""
        ...
```

#### APIテスト

**対象**: エンドポイントの入出力検証

**モック**: moto によるDynamoDBモック

```python
class TestGetMessages:
    def test_returns_messages_from_inventory(self, dynamodb):
        """在庫からメッセージを返却する"""
        ...

    def test_generates_when_inventory_empty(self, dynamodb):
        """在庫不足時に生成して返却する"""
        ...
```

### テスト命名規則

**パターン**: `test_{対象}_{条件}_{期待結果}` または日本語docstring

```python
# 関数名で表現
def test_check_message_with_ng_word_returns_false(self): ...
def test_fetch_user_attributes_on_failure_returns_empty(self): ...

# docstringで補足
def test_full_graph_with_mock_llm(self):
    """モックLLMで正常系フローが完走する"""
    ...
```

### モック・スタブの使用

**原則**:
- 外部API（Ollama/Gemini、ユーザー属性API、長期記憶API）: モック/monkeypatch
- DynamoDB: moto でモック
- ビジネスロジック（ノード関数、ガードレール）: 実装を使用

**フィクスチャ例**:
```python
@pytest.fixture(autouse=True)
def aws_credentials():
    """全テストにAWSテスト認証情報を適用"""
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_DEFAULT_REGION"] = "ap-northeast-1"

@pytest.fixture
def dynamodb():
    """moto でモック化した DynamoDB リソースを提供"""
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="ap-northeast-1")
        dynamodb.create_table(...)
        yield dynamodb
```

## 開発環境セットアップ

### 必要なツール

| ツール | バージョン | インストール方法 |
|--------|-----------|-----------------|
| Python | 3.13 | pyenv / asdf / 公式インストーラー |
| uv | 最新 | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| Docker | 最新 | Docker Desktop |
| Docker Compose | 最新 | Docker Desktop に同梱 |

### セットアップ手順

```bash
# 1. リポジトリのクローン
git clone <repository-url>
cd FirstMessages

# 2. Python 依存関係のインストール
uv sync

# 3. 環境変数の設定
cp .env.example .env
# .env ファイルを編集（GOOGLE_API_KEY 等を設定）

# 4. ローカル開発環境の起動
docker compose up -d

# 5. テストの実行
uv run pytest

# 6. リンター・フォーマッター
uv run ruff check .
uv run ruff format .

# 7. 型チェック
uv run mypy .
```

### ローカル開発環境

| サービス | URL | 用途 |
|---------|------|------|
| API | http://localhost:8000 | FastAPI アプリケーション（ホットリロード有効） |
| DynamoDB Local | http://localhost:8001 | ローカル DynamoDB |
| DynamoDB Admin | http://localhost:8002 | DynamoDB 管理 GUI |

### コードチェックコマンド

```bash
# 全テスト実行
uv run pytest

# 特定テスト実行
uv run pytest tests/test_graph.py

# 詳細出力付きテスト
uv run pytest -v

# リンター
uv run ruff check .

# フォーマッター
uv run ruff format .

# 型チェック
uv run mypy .
```
