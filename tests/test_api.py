from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from src.api.v1.config import settings
from src.api.v1.main import app
from src.api.v1.services.constants import NON_REALTIME_TTL_SECONDS, REALTIME_TTL_SECONDS
from src.db.dynamo import count_inventory, get_messages_by_acid, save_messages


ACID_HEADER = "X-Account-Id"


@pytest.fixture
def client():
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name=settings.aws_default_region)
        dynamodb.create_table(
            TableName=settings.dynamodb_table_name,
            KeySchema=[
                {"AttributeName": "acid", "KeyType": "HASH"},
                {"AttributeName": "message_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "acid", "AttributeType": "S"},
                {"AttributeName": "message_id", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        with patch("src.db.dynamo.get_dynamodb_resource", return_value=dynamodb):
            yield TestClient(app)


MOCK_LLM_RESPONSE = """{"message": "こんにちは！趣味は何ですか？", "realtime": false, "category": "趣味"}
{"message": "今日はいい天気ですね！", "realtime": true, "category": "天気"}
{"message": "最近どんな映画を観ましたか？", "realtime": false, "category": "映画"}
{"message": "お仕事お疲れ様です！", "realtime": false, "category": "挨拶"}
{"message": "週末の予定は決まりましたか？", "realtime": false, "category": "趣味"}"""


class TestPostMessages:
    def test_generate_messages_success(self, client):
        mock_llm = MagicMock()
        mock_llm.generate_messages.return_value = MOCK_LLM_RESPONSE
        with patch(
            "src.api.v1.services.nodes.make_first_messages_all.get_llm_client",
            return_value=mock_llm,
        ):
            response = client.post(
                "/api/v1/first-message/messages",
                headers={ACID_HEADER: "testuser123"},
            )
            assert response.status_code == 200
            data = response.json()
            assert "messages" in data
            assert len(data["messages"]) == 5
            assert data["skipped"] is False

    def test_generate_messages_invalid_acid(self, client):
        response = client.post(
            "/api/v1/first-message/messages",
            headers={ACID_HEADER: "invalid!user"},
        )
        assert response.status_code == 422


class TestGetMessages:
    def test_get_messages_empty_inventory(self, client):
        mock_llm = MagicMock()
        mock_llm.generate_messages.return_value = MOCK_LLM_RESPONSE
        with patch(
            "src.api.v1.services.nodes.make_first_messages_all.get_llm_client",
            return_value=mock_llm,
        ):
            response = client.get(
                "/api/v1/first-message/messages",
                headers={ACID_HEADER: "testuser123"},
            )
            assert response.status_code == 200
            data = response.json()
            assert "messages" in data
            assert len(data["messages"]) <= 3

    def test_get_messages_with_inventory(self, client):
        with patch("src.db.dynamo.get_dynamodb_resource") as mock_dynamo:
            dynamodb = boto3.resource("dynamodb", region_name=settings.aws_default_region)
            mock_dynamo.return_value = dynamodb
            try:
                dynamodb.create_table(
                    TableName=settings.dynamodb_table_name,
                    KeySchema=[
                        {"AttributeName": "acid", "KeyType": "HASH"},
                        {"AttributeName": "message_id", "KeyType": "RANGE"},
                    ],
                    AttributeDefinitions=[
                        {"AttributeName": "acid", "AttributeType": "S"},
                        {"AttributeName": "message_id", "AttributeType": "S"},
                    ],
                    BillingMode="PAY_PER_REQUEST",
                )
            except Exception:
                pass

            msgs = [
                {"message_id": f"msg{i}", "message": f"test message {i}", "realtime": False, "status": 0}
                for i in range(4)
            ]
            save_messages("testuser123", msgs, dynamodb)

            response = client.get(
                "/api/v1/first-message/messages",
                headers={ACID_HEADER: "testuser123"},
            )
            assert response.status_code == 200
            data = response.json()
            assert "messages" in data

    def test_get_messages_invalid_acid(self, client):
        response = client.get(
            "/api/v1/first-message/messages",
            headers={ACID_HEADER: "bad@user"},
        )
        assert response.status_code == 422

    def test_get_messages_background_generation_when_one_category_full(self, client):
        """片方のカテゴリのみ上限(6件)に達している場合、or条件で裏生成がトリガーされることを確認"""
        with patch("src.db.dynamo.get_dynamodb_resource") as mock_dynamo:
            dynamodb = boto3.resource("dynamodb", region_name=settings.aws_default_region)
            mock_dynamo.return_value = dynamodb
            try:
                dynamodb.create_table(
                    TableName=settings.dynamodb_table_name,
                    KeySchema=[
                        {"AttributeName": "acid", "KeyType": "HASH"},
                        {"AttributeName": "message_id", "KeyType": "RANGE"},
                    ],
                    AttributeDefinitions=[
                        {"AttributeName": "acid", "AttributeType": "S"},
                        {"AttributeName": "message_id", "AttributeType": "S"},
                    ],
                    BillingMode="PAY_PER_REQUEST",
                )
            except Exception:
                pass

            # realtime: 6件(上限), non_realtime: 2件(空きあり) → 裏生成がトリガーされるべき
            msgs = [
                {"message_id": f"rt{i}", "message": f"realtime msg {i}", "realtime": True, "status": 0}
                for i in range(6)
            ] + [
                {"message_id": f"nrt{i}", "message": f"non-realtime msg {i}", "realtime": False, "status": 0}
                for i in range(2)
            ]
            save_messages("testuser123", msgs, dynamodb)

            with patch(
                "src.api.v1.router.first_message._background_generate"
            ) as mock_bg:
                response = client.get(
                    "/api/v1/first-message/messages",
                    headers={ACID_HEADER: "testuser123"},
                )
                assert response.status_code == 200
                data = response.json()
                assert len(data["messages"]) == 3
                mock_bg.assert_called_once_with("testuser123")

    def test_get_messages_no_background_when_both_categories_full(self, client):
        """両カテゴリとも上限(6件)に達している場合、裏生成がトリガーされないことを確認"""
        with patch("src.db.dynamo.get_dynamodb_resource") as mock_dynamo:
            dynamodb = boto3.resource("dynamodb", region_name=settings.aws_default_region)
            mock_dynamo.return_value = dynamodb
            try:
                dynamodb.create_table(
                    TableName=settings.dynamodb_table_name,
                    KeySchema=[
                        {"AttributeName": "acid", "KeyType": "HASH"},
                        {"AttributeName": "message_id", "KeyType": "RANGE"},
                    ],
                    AttributeDefinitions=[
                        {"AttributeName": "acid", "AttributeType": "S"},
                        {"AttributeName": "message_id", "AttributeType": "S"},
                    ],
                    BillingMode="PAY_PER_REQUEST",
                )
            except Exception:
                pass

            # realtime: 6件, non_realtime: 6件 → 両方上限 → 裏生成なし
            msgs = [
                {"message_id": f"rt{i}", "message": f"realtime msg {i}", "realtime": True, "status": 0}
                for i in range(6)
            ] + [
                {"message_id": f"nrt{i}", "message": f"non-realtime msg {i}", "realtime": False, "status": 0}
                for i in range(6)
            ]
            save_messages("testuser123", msgs, dynamodb)

            with patch(
                "src.api.v1.router.first_message._background_generate"
            ) as mock_bg:
                response = client.get(
                    "/api/v1/first-message/messages",
                    headers={ACID_HEADER: "testuser123"},
                )
                assert response.status_code == 200
                data = response.json()
                assert len(data["messages"]) == 3
                mock_bg.assert_not_called()


class TestPutMessages:
    def test_update_status_not_found(self, client):
        response = client.put(
            "/api/v1/first-message/messages",
            headers={ACID_HEADER: "testuser123"},
            json={"message_id": "nonexistent"},
        )
        assert response.status_code == 404

    def test_update_status_success(self, client):
        with patch("src.db.dynamo.get_dynamodb_resource") as mock_dynamo:
            dynamodb = boto3.resource("dynamodb", region_name=settings.aws_default_region)
            mock_dynamo.return_value = dynamodb
            try:
                dynamodb.create_table(
                    TableName=settings.dynamodb_table_name,
                    KeySchema=[
                        {"AttributeName": "acid", "KeyType": "HASH"},
                        {"AttributeName": "message_id", "KeyType": "RANGE"},
                    ],
                    AttributeDefinitions=[
                        {"AttributeName": "acid", "AttributeType": "S"},
                        {"AttributeName": "message_id", "AttributeType": "S"},
                    ],
                    BillingMode="PAY_PER_REQUEST",
                )
            except Exception:
                pass

            msgs = [{"message_id": "msg1", "message": "test", "realtime": False, "status": 1}]
            save_messages("testuser123", msgs, dynamodb)

            response = client.put(
                "/api/v1/first-message/messages",
                headers={ACID_HEADER: "testuser123"},
                json={"message_id": "msg1"},
            )
            assert response.status_code == 200
            assert response.json()["message"] == "status updated"


class TestAcidHeaderValidation:
    def test_missing_header_returns_422(self, client):
        response = client.get("/api/v1/first-message/messages")
        assert response.status_code == 422

    def test_invalid_header_value_returns_422(self, client):
        response = client.get(
            "/api/v1/first-message/messages",
            headers={ACID_HEADER: "invalid!@#$"},
        )
        assert response.status_code == 422

    def test_empty_header_value_returns_422(self, client):
        response = client.get(
            "/api/v1/first-message/messages",
            headers={ACID_HEADER: ""},
        )
        assert response.status_code == 422

    def test_too_long_header_value_returns_422(self, client):
        response = client.get(
            "/api/v1/first-message/messages",
            headers={ACID_HEADER: "a" * 65},
        )
        assert response.status_code == 422

    def test_post_missing_header_returns_422(self, client):
        response = client.post("/api/v1/first-message/messages")
        assert response.status_code == 422

    def test_put_missing_header_returns_422(self, client):
        response = client.put(
            "/api/v1/first-message/messages",
            json={"message_id": "any"},
        )
        assert response.status_code == 422


@pytest.fixture
def dynamodb_resource():
    """moto でモック化した DynamoDB リソースとテーブルを提供"""
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name=settings.aws_default_region)
        dynamodb.create_table(
            TableName=settings.dynamodb_table_name,
            KeySchema=[
                {"AttributeName": "acid", "KeyType": "HASH"},
                {"AttributeName": "message_id", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "acid", "AttributeType": "S"},
                {"AttributeName": "message_id", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        with patch("src.db.dynamo.get_dynamodb_resource", return_value=dynamodb):
            yield dynamodb


class TestSaveMessagesTTL:
    def test_realtime_true_sets_ttl_2hours(self, dynamodb_resource):
        """realtime=True のレコードに ttl = now + 7200秒 が設定される"""
        msgs = [{"message_id": "rt1", "message": "hello", "realtime": True}]
        save_messages("user1", msgs, dynamodb_resource)
        items = get_messages_by_acid("user1", dynamodb=dynamodb_resource)
        assert len(items) == 1
        item = items[0]
        created = datetime.fromisoformat(item["created_at"])
        expected_ttl = int((created + timedelta(seconds=REALTIME_TTL_SECONDS)).timestamp())
        assert int(item["ttl"]) == expected_ttl

    def test_realtime_false_sets_ttl_7days(self, dynamodb_resource):
        """realtime=False のレコードに ttl = now + 604800秒 が設定される"""
        msgs = [{"message_id": "nrt1", "message": "hello", "realtime": False}]
        save_messages("user1", msgs, dynamodb_resource)
        items = get_messages_by_acid("user1", dynamodb=dynamodb_resource)
        assert len(items) == 1
        item = items[0]
        created = datetime.fromisoformat(item["created_at"])
        expected_ttl = int((created + timedelta(seconds=NON_REALTIME_TTL_SECONDS)).timestamp())
        assert int(item["ttl"]) == expected_ttl

    def test_expire_at_is_iso8601(self, dynamodb_resource):
        """expire_at が ISO 8601 フォーマットで保存される"""
        msgs = [{"message_id": "msg1", "message": "hello", "realtime": False}]
        save_messages("user1", msgs, dynamodb_resource)
        items = get_messages_by_acid("user1", dynamodb=dynamodb_resource)
        item = items[0]
        expire_at = datetime.fromisoformat(item["expire_at"])
        assert expire_at.tzinfo is not None

    def test_ttl_and_expire_at_match(self, dynamodb_resource):
        """ttl と expire_at の示す時刻が一致する"""
        msgs = [{"message_id": "msg1", "message": "hello", "realtime": True}]
        save_messages("user1", msgs, dynamodb_resource)
        items = get_messages_by_acid("user1", dynamodb=dynamodb_resource)
        item = items[0]
        expire_at = datetime.fromisoformat(item["expire_at"])
        assert int(item["ttl"]) == int(expire_at.timestamp())


class TestGetMessagesTTLFilter:
    def test_expired_records_are_filtered(self, dynamodb_resource):
        """期限切れレコードがフィルタされる"""
        table = dynamodb_resource.Table(settings.dynamodb_table_name)
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        table.put_item(
            Item={
                "acid": "user1",
                "message_id": "expired1",
                "message": "old",
                "source": "llm",
                "status": 0,
                "category": "",
                "realtime": False,
                "created_at": past,
                "ttl": 0,
                "expire_at": past,
            }
        )
        items = get_messages_by_acid("user1", dynamodb=dynamodb_resource)
        assert len(items) == 0

    def test_valid_records_are_returned(self, dynamodb_resource):
        """有効期限内のレコードが正常に取得できる"""
        table = dynamodb_resource.Table(settings.dynamodb_table_name)
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        table.put_item(
            Item={
                "acid": "user1",
                "message_id": "valid1",
                "message": "new",
                "source": "llm",
                "status": 0,
                "category": "",
                "realtime": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "ttl": int((datetime.now(timezone.utc) + timedelta(days=1)).timestamp()),
                "expire_at": future,
            }
        )
        items = get_messages_by_acid("user1", dynamodb=dynamodb_resource)
        assert len(items) == 1
        assert items[0]["message_id"] == "valid1"

    def test_records_without_expire_at_are_not_filtered(self, dynamodb_resource):
        """expire_at なしの既存レコードが除外されない"""
        table = dynamodb_resource.Table(settings.dynamodb_table_name)
        table.put_item(
            Item={
                "acid": "user1",
                "message_id": "legacy1",
                "message": "legacy",
                "source": "llm",
                "status": 0,
                "category": "",
                "realtime": False,
                "created_at": "2025-01-01T00:00:00+00:00",
            }
        )
        items = get_messages_by_acid("user1", dynamodb=dynamodb_resource)
        assert len(items) == 1
        assert items[0]["message_id"] == "legacy1"

    def test_invalid_expire_at_format_is_not_filtered(self, dynamodb_resource):
        """expire_at が不正フォーマットのレコードは除外されない（安全側倒し）"""
        table = dynamodb_resource.Table(settings.dynamodb_table_name)
        table.put_item(
            Item={
                "acid": "user1",
                "message_id": "bad1",
                "message": "bad format",
                "source": "llm",
                "status": 0,
                "category": "",
                "realtime": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "expire_at": "not-a-datetime",
            }
        )
        items = get_messages_by_acid("user1", dynamodb=dynamodb_resource)
        assert len(items) == 1
        assert items[0]["message_id"] == "bad1"


class TestCountInventoryTTL:
    def test_expired_records_not_counted(self, dynamodb_resource):
        """期限切れレコードが在庫カウントに含まれない"""
        table = dynamodb_resource.Table(settings.dynamodb_table_name)
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        # 期限切れレコード
        table.put_item(
            Item={
                "acid": "user1",
                "message_id": "expired1",
                "message": "old",
                "source": "llm",
                "status": 0,
                "category": "",
                "realtime": True,
                "created_at": past,
                "ttl": 0,
                "expire_at": past,
            }
        )
        # 有効なレコード
        table.put_item(
            Item={
                "acid": "user1",
                "message_id": "valid1",
                "message": "new",
                "source": "llm",
                "status": 0,
                "category": "",
                "realtime": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "ttl": int((datetime.now(timezone.utc) + timedelta(days=1)).timestamp()),
                "expire_at": future,
            }
        )
        result = count_inventory("user1", dynamodb=dynamodb_resource)
        assert result["total"] == 1
        assert result["non_realtime"] == 1
        assert result["realtime"] == 0
