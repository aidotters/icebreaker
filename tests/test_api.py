from unittest.mock import patch

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from src.api.v1.config import settings
from src.api.v1.main import app
from src.db.dynamo import save_messages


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
        with patch(
            "src.api.v1.services.nodes.make_first_messages_all.generate_messages",
            return_value=MOCK_LLM_RESPONSE,
        ):
            response = client.post("/api/v1/first-message/messages?acid=testuser123")
            assert response.status_code == 200
            data = response.json()
            assert "messages" in data
            assert len(data["messages"]) == 5
            assert data["skipped"] is False

    def test_generate_messages_invalid_acid(self, client):
        response = client.post("/api/v1/first-message/messages?acid=invalid!user")
        assert response.status_code == 422


class TestGetMessages:
    def test_get_messages_empty_inventory(self, client):
        with patch(
            "src.api.v1.services.nodes.make_first_messages_all.generate_messages",
            return_value=MOCK_LLM_RESPONSE,
        ):
            response = client.get("/api/v1/first-message/messages?acid=testuser123")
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

            response = client.get("/api/v1/first-message/messages?acid=testuser123")
            assert response.status_code == 200
            data = response.json()
            assert "messages" in data

    def test_get_messages_invalid_acid(self, client):
        response = client.get("/api/v1/first-message/messages?acid=bad@user")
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
                response = client.get("/api/v1/first-message/messages?acid=testuser123")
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
                response = client.get("/api/v1/first-message/messages?acid=testuser123")
                assert response.status_code == 200
                data = response.json()
                assert len(data["messages"]) == 3
                mock_bg.assert_not_called()


class TestPutMessages:
    def test_update_status_not_found(self, client):
        response = client.put(
            "/api/v1/first-message/messages",
            json={"acid": "testuser123", "message_id": "nonexistent"},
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
                json={"acid": "testuser123", "message_id": "msg1"},
            )
            assert response.status_code == 200
            assert response.json()["message"] == "status updated"
