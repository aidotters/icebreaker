import os
from datetime import datetime, timedelta, timezone

import boto3
import pytest
from moto import mock_aws

from src.api.v1.config import settings
from src.api.v1.domain.constants import NON_REALTIME_TTL_SECONDS, REALTIME_TTL_SECONDS
from src.api.v1.domain.entities.first_message import FirstMessage
from src.api.v1.domain.value_objects.message_status import MessageStatus


def make_test_message(
    message_id: str = "msg1",
    acid: str = "acid1",
    message: str = "hello",
    source: str = "llm",
    category: str = "",
    realtime: bool = False,
    status: int = 0,
) -> FirstMessage:
    """テスト用 FirstMessage Entity を生成するヘルパー"""
    now = datetime.now(timezone.utc)
    ttl_seconds = REALTIME_TTL_SECONDS if realtime else NON_REALTIME_TTL_SECONDS
    return FirstMessage(
        message_id=message_id,
        acid=acid,
        message=message,
        source=source,
        category=category,
        realtime=realtime,
        expire_at=(now + timedelta(seconds=ttl_seconds)).isoformat(),
        created_at=now.isoformat(),
        status=MessageStatus(status),
    )


@pytest.fixture(autouse=True)
def aws_credentials():
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_SECURITY_TOKEN"] = "testing"
    os.environ["AWS_SESSION_TOKEN"] = "testing"
    os.environ["AWS_DEFAULT_REGION"] = "ap-northeast-1"


@pytest.fixture
def dynamodb():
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
