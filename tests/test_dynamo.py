import boto3
import pytest
from moto import mock_aws

from src.api.v1.config import settings
from src.db.dynamo import count_inventory, get_messages_by_acid, save_messages, update_message_status
from tests.conftest import make_test_message


@pytest.fixture
def dynamodb_resource():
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
        yield dynamodb


class TestSaveMessages:
    def test_save_messages(self, dynamodb_resource):
        messages = [
            make_test_message(message_id="msg1", message="hello", source="llm", realtime=False, category="挨拶"),
            make_test_message(message_id="msg2", message="world", source="preset", realtime=True, category="天気"),
        ]
        save_messages("acid1", messages, dynamodb_resource)
        items = get_messages_by_acid("acid1", dynamodb=dynamodb_resource)
        assert len(items) == 2


class TestGetMessages:
    def test_get_all_messages(self, dynamodb_resource):
        messages = [
            make_test_message(message_id=f"msg{i}", message=f"msg {i}", status=i % 3, realtime=False)
            for i in range(5)
        ]
        save_messages("acid1", messages, dynamodb_resource)
        items = get_messages_by_acid("acid1", dynamodb=dynamodb_resource)
        assert len(items) == 5

    def test_get_messages_with_status_filter(self, dynamodb_resource):
        messages = [
            make_test_message(message_id="msg0", message="a", status=0, realtime=False),
            make_test_message(message_id="msg1", message="b", status=1, realtime=False),
            make_test_message(message_id="msg2", message="c", status=2, realtime=False),
        ]
        save_messages("acid1", messages, dynamodb_resource)
        items = get_messages_by_acid("acid1", status_filter=[0, 1], dynamodb=dynamodb_resource)
        assert len(items) == 2


class TestUpdateStatus:
    def test_update_status(self, dynamodb_resource):
        messages = [make_test_message(message_id="msg1", message="test", status=1, realtime=False)]
        save_messages("acid1", messages, dynamodb_resource)
        update_message_status("acid1", "msg1", 2, dynamodb_resource)
        items = get_messages_by_acid("acid1", status_filter=[2], dynamodb=dynamodb_resource)
        assert len(items) == 1
        assert items[0]["message_id"] == "msg1"


class TestCountInventory:
    def test_count_inventory(self, dynamodb_resource):
        messages = [
            make_test_message(message_id="msg0", message="a", status=0, realtime=True),
            make_test_message(message_id="msg1", message="b", status=0, realtime=True),
            make_test_message(message_id="msg2", message="c", status=0, realtime=False),
            make_test_message(message_id="msg3", message="d", status=1, realtime=False),
            make_test_message(message_id="msg4", message="e", status=2, realtime=False),
        ]
        save_messages("acid1", messages, dynamodb_resource)
        inventory = count_inventory("acid1", dynamodb=dynamodb_resource)
        assert inventory.realtime_count == 2
        assert inventory.non_realtime_count == 2
        assert inventory.total == 4

    def test_empty_inventory(self, dynamodb_resource):
        inventory = count_inventory("nonexistent", dynamodb=dynamodb_resource)
        assert inventory.total == 0
        assert inventory.realtime_count == 0
        assert inventory.non_realtime_count == 0
