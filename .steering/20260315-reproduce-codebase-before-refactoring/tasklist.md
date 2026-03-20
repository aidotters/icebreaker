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

## フェーズ1: プロジェクト基盤

- [x] pyproject.toml に依存ライブラリを追加
  - [x] fastapi, uvicorn, langgraph, google-genai, boto3, pydantic-settings, moto[dynamodb], python-dotenv を追加
  - [x] `uv sync` で依存関係をインストール
- [x] .env.example を更新
  - [x] GOOGLE_API_KEY, USE_MOCK_LONGTERM_MEMORY, USE_MOCK_USER_ATTRIBUTES, AWS_DEFAULT_REGION 等を記載
- [x] config.py を実装
  - [x] pydantic-settings の BaseSettings で環境変数を読み込み
  - [x] mock 切替フラグ、API キー、DynamoDB 設定を定義
- [x] dependencies.py を実装
  - [x] acid パラメータの英数字バリデーション

## フェーズ2: データ層

- [x] db/dynamo.py を実装
  - [x] DynamoDB テーブル作成関数（moto 用）
  - [x] メッセージ保存（batch_write）
  - [x] メッセージ取得（query by acid, status フィルタ）
  - [x] ステータス更新（update_item）
  - [x] 在庫カウント（realtime/非realtime 別）

## フェーズ3: インフラ層

- [x] longterm_memory_client_interface.py を実装
  - [x] ABC で `get_memory(acid: str) -> dict` を定義
- [x] longterm_memory_client_mock.py を実装
  - [x] モックデータを返却する実装
- [x] longterm_memory_client_impl.py を実装
  - [x] 実 API 呼び出しのスタブ（NotImplementedError）
- [x] user_attributes_client_interface.py を実装
  - [x] ABC で `get_attributes(acid: str) -> dict` を定義
- [x] user_attributes_client_mock.py を実装
  - [x] モックデータを返却する実装
- [x] user_attributes_client_impl.py を実装
  - [x] 実 API 呼び出しのスタブ（NotImplementedError）
- [x] infra/factory.py を実装
  - [x] config の設定に基づいて mock/実装クライアントを返却する関数

## フェーズ4: サービス層（ノード）

- [x] router/first_message_state.py を実装
  - [x] LangGraph State の TypedDict 定義
- [x] services/constants.py を実装
  - [x] 定数定義（生成件数=5, 返却件数=3, 在庫上限=6, カテゴリ一覧等）
- [x] services/common.py を実装
  - [x] 共通ヘルパー関数
- [x] services/llm_client.py を実装
  - [x] google-genai SDK で Gemini 2.5 Flash を呼び出す関数
  - [x] JSONL 形式で5件のメッセージを生成するプロンプト
- [x] services/guardrail.py を実装
  - [x] 文字数制限チェック
  - [x] NGワードチェック（簡易実装）
- [x] services/nodes/fetch_longterm_memory.py を実装
  - [x] infra 経由で長期記憶を取得し State に格納
- [x] services/nodes/fetch_user_attributes.py を実装
  - [x] infra 経由でユーザー属性を取得し State に格納
- [x] services/nodes/evaluate_fetch_results.py を実装
  - [x] 取得結果の検証、欠損時のデフォルト値設定
- [x] services/nodes/parse_for_prompt.py を実装
  - [x] user_attributes と longterm_memory から LLM プロンプトを構築
- [x] services/nodes/make_first_messages_all.py を実装
  - [x] llm_client を呼び出して5件のメッセージを生成
- [x] services/nodes/evaluate_llm_results.py を実装
  - [x] LLM 出力の JSONL パース、件数・フォーマット検証
- [x] services/nodes/load_preset_first_messages.py を実装
  - [x] フォールバック用のプリセットメッセージ5件を返却
- [x] services/nodes/apply_guardrails.py を実装
  - [x] guardrail.py を使用してメッセージをフィルタリング
- [x] services/nodes/close_node.py を実装
  - [x] DynamoDB にメッセージを保存（リアルタイム/非リアルタイムそれぞれ在庫上限6件を超えない範囲で保存）
- [x] services/nodes/fail_node.py を実装
  - [x] エラーログ出力、エラーステートの設定
- [x] services/nodes/decide_next_node.py を実装
  - [x] evaluate_llm_results の結果に応じた条件分岐ロジック
- [x] services/nodes/next_round.py を実装
  - [x] 次ラウンドの処理制御

## フェーズ5: グラフ構築とグラフ実行

- [x] services/graph.py を実装
  - [x] StateGraph の構築（ノード登録、エッジ定義）
  - [x] 並列ノード: fetch_user_attributes, fetch_longterm_memory
  - [x] 条件分岐: evaluate_llm_results → apply_guardrails / load_preset
  - [x] 終了ノード: close_node, fail_node
- [x] first_messages.py を実装
  - [x] `make_first_message_json()` 関数でグラフ実行と結果変換

## フェーズ6: ルーター層

- [x] router/first_message_generate.py を実装
  - [x] POST エンドポイント
  - [x] リアルタイム/非リアルタイムの在庫チェックロジック（各6件超で生成スキップ）
  - [x] first_messages.make_first_message_json() 呼び出し
  - [x] 保存時に在庫上限6件を超える分を除外するロジック
- [x] router/first_message.py を実装
  - [x] GET エンドポイント（在庫判定 + 返却 + 裏生成ロジック、在庫上限6件制約を含む）
  - [x] PUT エンドポイント（ステータス更新）
- [x] main.py を実装
  - [x] FastAPI アプリケーション初期化
  - [x] ルーター登録

## フェーズ7: 品質チェックと修正

- [x] すべてのテストが通ることを確認
  - [x] `uv run pytest`（32件パス）
- [x] リントエラーがないことを確認
  - [x] `uv run ruff check .`
- [x] フォーマットが統一されていることを確認
  - [x] `uv run ruff format --check .`
- [x] 型エラーがないことを確認
  - [x] `uv run mypy src/`

## フェーズ8: ドキュメント更新

- [x] .env.example を更新（必要な環境変数をすべて記載）
- [x] README.md を更新（セットアップ手順、実行方法、API 仕様）

## レポート指摘事項の対応

> ソース: validation-report.md, acceptance-test-report.md (2026-03-20)

### 優先度: 低（検討事項）
- [x] GET エンドポイントの裏生成条件の境界値修正: `<=` を `<` に変更し、在庫が6件ぴったりの場合に不要な裏生成をトリガーしないようにする
  - 対象: `src/api/v1/router/first_message.py`
  - 現状: `inventory["realtime"] <= INVENTORY_LIMIT and inventory["non_realtime"] <= INVENTORY_LIMIT` で在庫6件でも裏生成がトリガーされる（保存時にcapされるため実害なし）
- [x] config.py の AWS デフォルト値を空文字に変更: 本番環境への拡張を見据え、`aws_access_key_id`/`aws_secret_access_key` のデフォルト値を `"testing"` から `""` に変更
  - 対象: `src/api/v1/config.py`
  - 注意: moto テスト時は `.env` または環境変数で明示的に設定する運用に変更

---

## 実装後の振り返り

### 実装完了日
2026-03-15

### 計画と実績の差分

**計画と異なった点**:
- `boto3.resource` の型ヒントに `|` 演算子が使えないため、`Any` に変更し `from __future__ import annotations` を追加
- LangGraph `compiled_graph.invoke()` の型がオーバーロードで厳密なため `type: ignore[call-overload]` を付与
- `__init__.py` ファイルが存在しなかったため全パッケージに作成が必要だった
- 品質検証で並列 fetch が直列実装になっていた点が指摘され、LangGraph の fan-out/fan-in パターン（START から複数ノードへエッジ）に修正
- 品質検証で fail_node がグラフに未接続だった点が指摘され、END へのエッジを追加
- 品質検証で PUT エンドポイントの acid バリデーション漏れが指摘され、Pydantic field_validator を追加

**新たに必要になったタスク**:
- pytest, ruff, mypy を dev dependencies として追加（pyproject.toml に未記載だった）
- mypy overrides 設定の追加（boto3, moto, google, langgraph のスタブ不足対応）

**技術的理由でスキップしたタスク**: なし

### 学んだこと

**技術的な学び**:
- LangGraph の並列実行は START から複数ノードにエッジを張るだけで実現でき、同じノードに合流するエッジを張ればファンインになる
- `boto3.resource` は関数であり型ではないため、型ヒントには `Any` を使う必要がある
- moto の `mock_aws` コンテキストマネージャ内で DynamoDB リソースを作成し、テスト用 fixture として提供するパターンが有効

**プロセス上の改善点**:
- 設計書に基づいたスケルトンファイルが事前に用意されていたため、実装の方向性に迷いがなかった
- 品質検証サブエージェントにより設計書との乖離を早期発見できた

### 次回への改善提案
- dev dependencies（pytest, ruff, mypy）はタスクリスト作成時に含めておくべき
- 並列処理パターンは実装前に LangGraph のドキュメントを確認してから着手する
- テストの moto 設定は conftest.py に集約し、各テストファイルでの重複を避ける

---

## レポート指摘事項対応の振り返り

### 対応完了日
2026-03-20

### 対応内容
- GET裏生成条件: `<=` → `<` に変更し、さらに `and` → `or` に修正。片方のカテゴリだけに空きがある場合にも裏生成が走るようにした
- config.pyデフォルト値: `"testing"` → `""` に変更。テストは conftest.py の環境変数設定で引き続き動作

### 申し送り事項
- 在庫が片方だけ上限に達しているケースのテストが未追加（品質検証で推奨されたが、低優先度のため今回は対象外）
- `.env.example` には引き続き `AWS_ACCESS_KEY_ID=testing` が記載されており、開発時はこれを `.env` にコピーして使用する運用

## レポート指摘事項の対応（2回目）

> ソース: validation-report.md, acceptance-test-report.md (2026-03-20)

### 優先度: 低（検討事項）
- [x] fail_node への入力エッジ追加を検討・実装: evaluate_llm_results の条件分岐に fail_node を追加。error フィールドがセットされた場合に fail_node へルーティング。make_first_messages_all の LLM 例外は回復可能エラーとして error を設定せず load_preset へフォールバックする既存動作を維持
  - 対象: `src/api/v1/services/graph.py`, `src/api/v1/services/nodes/decide_next_node.py`, `src/api/v1/services/nodes/make_first_messages_all.py`
- [x] GET エンドポイントの裏生成条件における片方満杯テスト追加: 片方のカテゴリのみ上限に達している場合に裏生成がトリガーされるテストと、両方上限の場合にトリガーされないテストを追加
  - 対象: `tests/test_api.py`

---

## レポート指摘事項対応（2回目）の振り返り

### 対応完了日
2026-03-20

### 対応内容

**fail_node への入力エッジ追加**:
- `decide_after_llm_eval` を3方向分岐に変更: `is_success=True` → apply_guardrails / `error` あり → fail_node / それ以外 → load_preset
- `graph.py` の `conditional_edges` マッピングに `fail_node` を追加
- `make_first_messages_all` の LLM 例外時は `error` フィールドを設定しないよう変更（回復可能エラーとして `load_preset` へフォールバック）
- `error` フィールドは致命的エラー（例: `"No prompt provided"`）のみに使用する設計方針を確立

**裏生成条件テスト追加**:
- 片方のカテゴリのみ上限に達しているケース（realtime=6, non_realtime=2）で裏生成がトリガーされることを検証
- 両カテゴリとも上限に達しているケース（realtime=6, non_realtime=6）で裏生成がトリガーされないことを検証

**品質検証からの追加対応**:
- fail_node へのグラフ統合テストを追加（`parse_for_prompt` をモックして空プロンプト→ error 設定→ fail_node パスを検証）
- `decide_after_llm_eval` に `error` フィールドのセット元を明示するコメントを追加

### 計画と実績の差分

**計画と異なった点**:
- 当初は `decide_after_llm_eval` で `error` チェックを追加するだけの予定だったが、LLM 例外時に設定される `error` がフォールバックパスを壊すことが判明。`make_first_messages_all` の例外ハンドラから `error` フィールドを除去し、LLM 例外は回復可能エラー、`error` フィールドは致命的エラー専用とする設計方針に変更
- グラフ統合テストで `compiled_graph` がモジュールレベルのシングルトンであるためパッチが効かない問題に遭遇。`build_graph()` を呼び出してグラフを再構築するアプローチで解決（パッチ対象は `src.api.v1.services.graph.parse_for_prompt`）

### 学んだこと

**技術的な学び**:
- LangGraph の `compiled_graph` はモジュールレベルで生成されるため、ノード関数への直接パッチはテストで機能しない。ノード内部で呼ばれる関数をパッチするか、`build_graph()` でグラフを再構築する必要がある
- パッチ対象は関数が定義されたモジュールではなく、関数が使用されるモジュールの名前空間を指定する必要がある（例: `src.api.v1.services.graph.parse_for_prompt`）

### 申し送り事項
- テストの DynamoDB セットアップが複数テストで重複している。将来的に共通フィクスチャへの切り出しを検討
- 前回の申し送り事項「在庫が片方だけ上限に達しているケースのテスト未追加」は今回で解消済み
