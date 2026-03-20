# 受け入れテストレポート

> 生成日時: 2026-03-20
> 対象: .steering/20260320-dynamodb-ttl

## サマリー

| 項目 | 件数 |
|------|------|
| 受け入れ条件 総数 | 12 |
| 自動検証 PASS | 12 |
| 自動検証 FAIL | 0 |
| 手動確認 必要 | 0 |
| **総合判定** | **PASS** |

## 1. 自動検証結果

### PASS (12件)

#### TTL付与

| # | 条件 | カテゴリ | 根拠 |
|---|------|----------|------|
| 1 | `realtime=True` のレコード作成時、`ttl` が作成時刻+7200秒のUnixタイムスタンプとして保存される | CODE_EXISTS + BEHAVIOR | `src/db/dynamo.py:53` で `REALTIME_TTL_SECONDS` を使用、`tests/test_api.py:313` テストPASS |
| 2 | `realtime=False` のレコード作成時、`ttl` が作成時刻+604800秒のUnixタイムスタンプとして保存される | CODE_EXISTS + BEHAVIOR | `src/db/dynamo.py:53` で `NON_REALTIME_TTL_SECONDS` を使用、`tests/test_api.py:324` テストPASS |
| 3 | `expire_at` が `created_at` と同じISO 8601フォーマットで保存される | CODE_EXISTS + BEHAVIOR | `src/db/dynamo.py:66` で `isoformat()` 使用、`tests/test_api.py:335` テストPASS |
| 4 | `ttl` と `expire_at` の示す時刻が一致する | BEHAVIOR | `src/db/dynamo.py:65-66` 同一 `expire_datetime` から生成、`tests/test_api.py:344` テストPASS |

#### GETフィルタ

| # | 条件 | カテゴリ | 根拠 |
|---|------|----------|------|
| 5 | `expire_at` が現在時刻より過去のレコードが返却リストに含まれない | BEHAVIOR | `src/db/dynamo.py:95` でフィルタ実装、`tests/test_api.py:355` テストPASS |
| 6 | `expire_at` が現在時刻より未来のレコードは正常に取得できる | BEHAVIOR | `src/db/dynamo.py:95-96` で未来の場合はappend、`tests/test_api.py:376` テストPASS |
| 7 | `expire_at` が存在しない既存レコードは除外せず正常に取得できる | BEHAVIOR | `src/db/dynamo.py:90-92` でNoneチェック実装、`tests/test_api.py:398` テストPASS |
| 8 | `count_inventory` が期限切れレコードを在庫数としてカウントしない | BEHAVIOR | `src/db/dynamo.py:114` で `get_messages_by_acid` を利用（フィルタ済み）、`tests/test_api.py:439` テストPASS |

#### テスト

| # | 条件 | カテゴリ | 根拠 |
|---|------|----------|------|
| 9 | `save_messages` のテストで `ttl` と `expire_at` が正しく設定されることを検証 | BEHAVIOR | `TestSaveMessagesTTL` クラス（4テスト）全PASS |
| 10 | `realtime=True` / `realtime=False` それぞれのTTL値がテストされている | BEHAVIOR | `test_realtime_true_sets_ttl_2hours`, `test_realtime_false_sets_ttl_7days` 両方PASS |
| 11 | 期限切れレコードがフィルタされるテストが存在する | BEHAVIOR | `test_expired_records_are_filtered` PASS |
| 12 | 既存レコード（`expire_at`なし）が除外されないテストが存在する | BEHAVIOR | `test_records_without_expire_at_are_not_filtered` PASS |

### FAIL (0件)

なし

## 2. 成功指標

| 指標 | 結果 |
|------|------|
| 全テストがパスする (`uv run pytest`) | PASS (30/30) |
| `ruff check .` でリントエラーが0件 | PASS (0件) |
| `mypy src/db/dynamo.py` で型エラーが0件 | PASS (0件) |

## 3. 次のアクション

### PASSのため
- [x] 全受け入れ条件を充足
- [ ] 実装完了を宣言
- [ ] requirements.md の受け入れ条件を完了マーク
