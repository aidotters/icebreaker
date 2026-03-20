from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import boto3
from boto3.dynamodb.conditions import Attr, Key

from src.api.v1.config import settings

logger = logging.getLogger(__name__)


def get_dynamodb_resource() -> Any:
    kwargs: dict[str, str] = {"region_name": settings.aws_default_region}
    if settings.dynamodb_endpoint_url:
        kwargs["endpoint_url"] = settings.dynamodb_endpoint_url
    return boto3.resource("dynamodb", **kwargs)


def create_table(dynamodb: Any = None) -> None:
    if dynamodb is None:
        dynamodb = get_dynamodb_resource()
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


def get_table(dynamodb: Any = None) -> Any:
    if dynamodb is None:
        dynamodb = get_dynamodb_resource()
    return dynamodb.Table(settings.dynamodb_table_name)


def save_messages(acid: str, messages: list[dict[str, Any]], dynamodb: Any = None) -> None:
    table = get_table(dynamodb)
    now = datetime.now(timezone.utc).isoformat()
    with table.batch_writer() as batch:
        for msg in messages:
            batch.put_item(
                Item={
                    "acid": acid,
                    "message_id": msg["message_id"],
                    "message": msg["message"],
                    "source": msg.get("source", "llm"),
                    "status": msg.get("status", 0),
                    "category": msg.get("category", ""),
                    "realtime": msg.get("realtime", False),
                    "created_at": now,
                }
            )


def get_messages_by_acid(
    acid: str, status_filter: list[int] | None = None, dynamodb: Any = None
) -> list[dict[str, Any]]:
    table = get_table(dynamodb)
    kwargs: dict[str, Any] = {"KeyConditionExpression": Key("acid").eq(acid)}
    if status_filter is not None:
        if len(status_filter) == 1:
            kwargs["FilterExpression"] = Attr("status").eq(status_filter[0])
        else:
            filter_expr = Attr("status").eq(status_filter[0])
            for s in status_filter[1:]:
                filter_expr = filter_expr | Attr("status").eq(s)
            kwargs["FilterExpression"] = filter_expr
    response = table.query(**kwargs)
    items: list[dict[str, Any]] = response.get("Items", [])
    return items


def update_message_status(acid: str, message_id: str, new_status: int, dynamodb: Any = None) -> None:
    table = get_table(dynamodb)
    table.update_item(
        Key={"acid": acid, "message_id": message_id},
        UpdateExpression="SET #s = :val",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":val": new_status},
    )


def count_inventory(acid: str, dynamodb: Any = None) -> dict[str, Any]:
    items = get_messages_by_acid(acid, status_filter=[0, 1], dynamodb=dynamodb)
    realtime_count = sum(1 for item in items if item.get("realtime") is True)
    non_realtime_count = sum(1 for item in items if item.get("realtime") is not True)
    return {
        "realtime": realtime_count,
        "non_realtime": non_realtime_count,
        "total": len(items),
        "items": items,
    }
