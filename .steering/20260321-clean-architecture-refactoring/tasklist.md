# タスクリスト

## 🚨 タスク完全完了の原則

**各フェーズの全タスクが完了するまで作業を継続すること**

### 必須ルール
- **フェーズ内の全てのタスクを`[x]`にすること**
- 「時間の都合により別タスクとして実施予定」は禁止
- 「実装が複雑すぎるため後回し」は禁止
- 未完了タスク（`[ ]`）を残したままフェーズを終了しない

### フェーズ間のユーザー検証ゲート
- **各フェーズの検証タスク完了後、必ずユーザーに結果を報告して承認を得ること**
- ユーザーの承認なしに次フェーズに進むことは禁止
- ユーザーからのフィードバックにより design.md / tasklist.md の修正が必要な場合は、次フェーズ開始前に反映する
- フェーズ完了時の報告には以下を含めること:
  - 実装した内容のサマリ
  - 検証結果（テスト、リント、型チェック）
  - 次フェーズの設計に影響する気づき（あれば）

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

## フェーズ0: 原本保存

- [x] `phases/` ディレクトリ構造の作成
  - [x] `phases/phase-0-original/` を作成
- [x] 現行コードベースのスナップショット保存
  - [x] `src/` と `tests/` を `phases/phase-0-original/` にコピー
- [x] git commit + tag `phase-0-original` を付与

> **🔒 ゲート: ユーザー検証を実施し、承認を得てからフェーズ1に進むこと**

## フェーズ1: ドメイン層定義 + 逆依存解消

- [x] ドメイン層ディレクトリ構造の作成
  - [x] `src/api/v1/domain/__init__.py` を作成
  - [x] `src/api/v1/domain/entities/__init__.py` を作成
  - [x] `src/api/v1/domain/value_objects/__init__.py` を作成
  - [x] `src/api/v1/domain/constants.py` を作成

- [x] Value Object: MessageStatus の定義
  - [x] `src/api/v1/domain/value_objects/message_status.py` に `MessageStatus(IntEnum)` を定義（`UNSELECTED=0`, `DISPLAYED=1`, `SELECTED=2`）

- [x] Value Object: Inventory の定義
  - [x] `src/api/v1/domain/value_objects/inventory.py` に `@dataclass(frozen=True)` で `Inventory` を定義
  - [x] `realtime_count`, `non_realtime_count` プロパティ
  - [x] `realtime_capacity`, `non_realtime_capacity` 計算プロパティ
  - [x] `has_sufficient_stock(required)` メソッド
  - [x] `needs_replenishment` プロパティ（いずれかのカテゴリが `INVENTORY_LIMIT` 未満なら `True`）

- [x] Entity: FirstMessage の定義
  - [x] `src/api/v1/domain/entities/first_message.py` に `@dataclass` で `FirstMessage` を定義
  - [x] `message_id`, `acid`, `message`, `source`, `category`, `realtime`, `status`, `expire_at`, `created_at` フィールド
  - [x] `status` フィールドに `MessageStatus` 型を使用

- [x] ドメイン定数の移動
  - [x] `SYSTEM_PROMPT` を `services/llm_client.py` から `domain/constants.py` に移動
  - [x] `INVENTORY_LIMIT` を `services/constants.py` から `domain/constants.py` に移動（ドメイン層の Inventory VO が依存するため）
  - [x] `services/constants.py` の利用箇所のインポートを `domain/constants.py` に変更

- [x] SYSTEM_PROMPT 逆依存の解消
  - [x] `src/api/v1/services/llm_client.py` の import 先を `domain/constants.py` に変更
  - [x] `src/api/v1/infra/llm/llm_client_ollama.py` の import 先を `domain/constants.py` に変更
  - [x] `src/api/v1/infra/llm/llm_client_gemini.py` の import 先を `domain/constants.py` に変更

- [x] Entity / Value Object のユニットテスト追加
  - [x] `tests/test_domain_value_objects.py`: MessageStatus の Enum 値一致・int 相互変換テスト
  - [x] `tests/test_domain_value_objects.py`: Inventory の容量計算・`has_sufficient_stock` 境界値・`needs_replenishment` 判定テスト
  - [x] `tests/test_domain_entities.py`: FirstMessage の生成・デフォルト値テスト

- [x] Phase 1 検証
  - [x] `uv run ruff check .` でリントエラー0件を確認
  - [x] `uv run mypy .` で型エラー0件を確認
  - [x] `uv run pytest` で既存テスト＋新規テストが全パスすることを確認
  - [x] `infra/` → `services/` の逆依存インポートがゼロであることを grep で確認
  - [x] `phases/phase-1-domain/` に`src/` と `tests/` のスナップショットを保存
  - [x] git commit + tag `phase-1-domain` を付与

> **🔒 ゲート: ユーザー検証を実施し、承認を得てからフェーズ2に進むこと**

## フェーズ2: Repository/Gateway インターフェース定義

- [x] Gateway ディレクトリ構造の作成
  - [x] `src/api/v1/domain/gateways/__init__.py` を作成

- [x] SourceGateway インターフェース定義と既存インターフェース統一
  - [x] `src/api/v1/domain/gateways/source_gateway.py` に `SourceGateway(ABC)` を定義
  - [x] `fetch(acid: str) -> dict` 抽象メソッド
  - [x] `parse_for_prompt(data: dict) -> str` 抽象メソッド
  - [x] `UserAttributesClient` の基底クラスを `SourceGateway` に変更、`get_attributes()` → `fetch()` にリネーム
  - [x] `LongtermMemoryClient` の基底クラスを `SourceGateway` に変更、`get_memory()` → `fetch()` にリネーム
  - [x] 各実装に `parse_for_prompt()` を追加（既存ノードの parse 処理を移植）。※ グラフノード `parse_for_prompt` の既存ロジックはそのまま残す（ノードからの呼び出し切替は Phase 4 で実施）
  - [x] `UserAttributesClientInterface` / `LongtermMemoryClientInterface` を廃止
  - [x] 旧インターフェースの参照箇所（factory.py、ノード等）を更新

- [x] LlmGateway インターフェース定義と既存インターフェース統一
  - [x] `src/api/v1/domain/gateways/llm_gateway.py` に `LlmGateway(ABC)` を定義
  - [x] `generate_messages(prompt: str) -> str` 抽象メソッド
  - [x] `LlmClientOllama` / `LlmClientGemini` の基底クラスを `LlmGateway` に変更
  - [x] `LlmClientInterface`（`infra/llm/llm_client_interface.py`）を廃止
  - [x] 旧インターフェースの参照箇所（factory.py 等）を更新

- [x] ~~GuardrailGateway インターフェース定義~~（実装方針変更により不要: ガードレールはグラフのリトライループと不可分であり、Use Case から呼ばれないためインターフェース定義に利用箇所がない）

- [x] MessageRepository インターフェース定義
  - [x] `src/api/v1/domain/gateways/message_repository.py` に `MessageRepository(ABC)` を定義
  - [x] `save_messages`, `get_messages`, `count_inventory`, `update_status` 抽象メソッド

- [x] TTL 関連ドメイン定数の移動
  - [x] `REALTIME_TTL_SECONDS` / `NON_REALTIME_TTL_SECONDS` を `services/constants.py` から `domain/constants.py` に移動（Use Case の `_to_entity()` が `expire_at` 算出時に使用するため）
  - [x] `services/constants.py` および `dynamo.py`、テストファイル等の利用箇所のインポートを `domain/constants.py` に変更

- [x] TTL 計算ロジックの関数分離
  - [x] `dynamo.py` 内に `_calc_ttl(expire_at: str) -> int` 関数を新設（`expire_at` ISO 8601 文字列 → epoch int 変換）
  - [x] `save_messages` 内の `now + timedelta(seconds=ttl_seconds)` による直接 TTL 計算を廃止し、dict 内の既存 `expire_at` から `_calc_ttl()` で `ttl` を算出する形に変更
  - [x] ※ Phase 2 時点では `save_messages` の入力は引き続き dict。Entity 入力化は Phase 3 で実施

- [x] 在庫カウントのドメイン化
  - [x] `dynamo.py` の `count_inventory` が `Inventory` Value Object を返すように変更
  - [x] Router 内の在庫計算コード（`max(0, INVENTORY_LIMIT - ...)` の3箇所）が `Inventory` のプロパティを使用するように変更

- [x] Phase 2 検証
  - [x] `uv run ruff check .` でリントエラー0件を確認
  - [x] `uv run mypy .` で型エラー0件を確認
  - [x] `uv run pytest` で既存テストが全パスすることを確認
  - [x] `phases/phase-2-interfaces/` に`src/` と `tests/` のスナップショットを保存
  - [x] git commit + tag `phase-2-interfaces` を付与

> **🔒 ゲート: ユーザー検証を実施し、承認を得てからフェーズ3に進むこと**

**📝 フェーズ3への申し送り:**
- `count_inventory()` が `Inventory` VO を返すようになったため、Use Case で直接使用可能
- `services/constants.py` の TTL 定数は re-export として残してあり既存参照の互換性を維持。Phase 3 の Use Case は `domain/constants.py` から直接インポートすること

## フェーズ3: Router→Domain 接続

- [x] Use Case ディレクトリ構造の作成
  - [x] `src/api/v1/domain/use_cases/__init__.py` を作成

- [x] GenerateFirstMessages Use Case の定義（POST 用）
  - [x] `src/api/v1/domain/use_cases/generate_first_messages.py` に Use Case クラスを定義
  - [x] 在庫確認 → グラフ実行 → FirstMessageState→FirstMessage 変換 → 容量内のみ保存のフローを実装
  - [x] 在庫容量計算を `Inventory` Value Object に委譲

- [x] GetFirstMessages Use Case の定義（GET 用）
  - [x] `src/api/v1/domain/use_cases/get_first_messages.py` に Use Case クラスと `GetMessagesResult` dataclass を定義
  - [x] `_select_messages()` メソッド: リアルタイム優先ソート（`realtime=True` → `False` の順、同一カテゴリ内は `created_at` 昇順）し先頭 count 件を返す
  - [x] 3分岐の実装:
    - [x] ストック < RETURN_COUNT → `GenerateFirstMessages` で同期生成 → `_select_messages()` で RETURN_COUNT 件を返却
    - [x] ストック >= RETURN_COUNT かつ `Inventory.needs_replenishment == True` → `_select_messages()` で返却 + `needs_background_generation = True`
    - [x] ストック >= RETURN_COUNT かつ `needs_replenishment == False` → `_select_messages()` で返却のみ
  - [x] ステータス更新（返却メッセージを DISPLAYED に変更）を Use Case 内で実行

- [x] close_node の縮小
  - [x] `close_node.py` から `message_id` 生成（`generate_message_id()`）を削除
  - [x] `close_node.py` から `status` 付与（`msg["status"] = 0`）を削除
  - [x] `close_node` は `message`, `realtime`, `category`, `source` のみを含む dict を返すことを確認

- [x] `dynamo.py` の `save_messages` を Entity 入力化
  - [x] `save_messages` の引数を `list[dict]` から `list[FirstMessage]` に変更
  - [x] Entity の各フィールドから DynamoDB Item を構築する形に変更
  - [x] `expire_at` → `ttl` 変換に Phase 2 で作成した `_calc_ttl()` を使用

- [x] Use Case 用 Factory 関数の追加
  - [x] `infra/factory.py` に `get_message_repository()` を追加
  - [x] `infra/factory.py` に `get_generate_use_case()` を追加
  - [x] `infra/factory.py` に `get_get_use_case()` を追加

- [x] Router のリファクタリング
  - [x] `first_message_generate.py`: 在庫容量計算・メッセージ保存ロジックを `GenerateFirstMessages` Use Case に移動。Router は Factory 経由で Use Case を取得し、呼び出し + HTTPレスポンス構築のみ
  - [x] `first_message.py`: 在庫チェック・3分岐判定・同期生成ロジックを `GetFirstMessages` Use Case に移動。Router は Factory 経由で Use Case を取得し、`GetMessagesResult` を受け取り、`needs_background_generation == True` の場合のみ `background_tasks.add_task()` を呼ぶ
  - [x] Router に在庫容量計算（`max(0, INVENTORY_LIMIT - ...)`）や在庫判定（`inventory["total"] < RETURN_COUNT`）が残っていないことを確認

- [x] Use Case のユニットテスト追加
  - [x] `tests/test_domain_use_cases.py`: GenerateFirstMessages の `_to_entity()` 変換テスト
  - [x] `tests/test_domain_use_cases.py`: GenerateFirstMessages の在庫容量に応じた保存件数制御テスト
  - [x] `tests/test_domain_use_cases.py`: GetFirstMessages の3分岐判定テスト
  - [x] `tests/test_domain_use_cases.py`: GetFirstMessages の `_select_messages()` ソート・選択テスト

- [x] Phase 3 検証
  - [x] `uv run ruff check .` でリントエラー0件を確認
  - [x] `uv run mypy .` で型エラー0件を確認
  - [x] `uv run pytest` で既存テスト＋新規テストが全パスすることを確認（115件全パス）
  - [x] Router 内にビジネスロジック（容量計算、在庫判定）が残っていないことを確認
  - [x] `phases/phase-3-integration/` に`src/` と `tests/` のスナップショットを保存
  - [x] git commit + tag `phase-3-integration` を付与

> **🔒 ゲート: ユーザー検証を実施し、承認を得てからフェーズ4に進むこと**

**📝 フェーズ4への申し送り:**
- `src/api/v1/first_messages.py`（旧ラッパー）はもう Router から参照されていない。Phase 4 のノード整理時に削除可能

## フェーズ4: 全体最適化

- [x] テスト補強・カバレッジ目標達成
  - [x] Phase 1/3 で追加済みのテストを見直し、不足があれば補強
  - [x] 統合テストの補強（必要に応じて）
  - [x] 不要な `first_messages.py`（旧ラッパー、カバレッジ0%）を削除

- [x] ノード整理とグラフ構造の最適化
  - [x] グラフノード `parse_for_prompt` を各 `SourceGateway` 実装の `parse_for_prompt()` メソッド呼び出しに切替
  - [x] 切替後、不要になったノードロジックがあれば整理

- [x] ソース追加パターンの定型化
  - [x] 既存の `UserAttributesClient` を `SourceGateway` アダプターとして接続
  - [x] 既存の `LongtermMemoryClient` を `SourceGateway` アダプターとして接続
  - [x] `graph.py` のノード追加パターンがSourceGateway準拠であることを確認

- [x] Phase 4 検証
  - [x] `uv run pytest` で全テストがパスすることを確認（115件全パス）
  - [x] `uv run pytest --cov=src` でカバレッジ 80% 以上を確認（89%達成）
  - [x] `uv run ruff check .` でリントエラー0件を確認
  - [x] `uv run mypy .` で型エラー0件を確認
  - [x] `phases/phase-4-optimization/` に`src/` と `tests/` のスナップショットを保存
  - [ ] git commit + tag `phase-4-optimization` を付与

> **🔒 ゲート: ユーザー検証を実施し、承認を得てからフェーズ5に進むこと**

## フェーズ5: 品質チェックと修正

- [ ] すべてのテストが通ることを確認
  - [ ] `pytest`
- [ ] リントエラーがないことを確認
  - [ ] `ruff check .`
- [ ] 型エラーがないことを確認
  - [ ] `mypy src/`

## フェーズ6: ドキュメント更新

- [ ] `docs/core/architecture.md` を更新（Domain レイヤー追加を反映）
- [ ] `docs/core/repository-structure.md` を更新（domain/ ディレクトリ追加を反映）
- [ ] README.md を更新（アーキテクチャ図の更新）
- [ ] 実装後の振り返り（このファイルの下部に記録）

---

## 実装後の振り返り

### 実装完了日
{YYYY-MM-DD}

### 計画と実績の差分

**計画と異なった点**:
- {計画時には想定していなかった技術的な変更点}
- {実装方針の変更とその理由}

**新たに必要になったタスク**:
- {実装中に追加したタスク}
- {なぜ追加が必要だったか}

**技術的理由でスキップしたタスク**（該当する場合のみ）:
- {タスク名}
  - スキップ理由: {具体的な技術的理由}
  - 代替実装: {何に置き換わったか}

**⚠️ 注意**: 「時間の都合」「難しい」などの理由でスキップしたタスクはここに記載しないこと。全タスク完了が原則。

### 学んだこと

**技術的な学び**:
- {実装を通じて学んだ技術的な知見}
- {新しく使った技術やパターン}

**プロセス上の改善点**:
- {タスク管理で良かった点}
- {ステアリングファイルの活用方法}

### 次回への改善提案
- {次回の機能追加で気をつけること}
- {より効率的な実装方法}
- {タスク計画の改善点}
