from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

import boto3
import structlog
from boto3.dynamodb.conditions import Attr, Key

from src.api.v1.config import settings
from src.api.v1.domain.constants import NON_REALTIME_TTL_SECONDS, REALTIME_TTL_SECONDS
from src.api.v1.domain.value_objects.inventory import Inventory

logger = structlog.get_logger()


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


def _calc_ttl(expire_at: str) -> int:
    """expire_at ISO 8601 文字列を epoch int に変換する"""
    return int(datetime.fromisoformat(expire_at).timestamp())


def save_messages(acid: str, messages: list[dict[str, Any]], dynamodb: Any = None) -> None:
    start = time.perf_counter()
    table = get_table(dynamodb)
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    with table.batch_writer() as batch:
        for msg in messages:
            is_realtime = msg.get("realtime", False)
            ttl_seconds = REALTIME_TTL_SECONDS if is_realtime else NON_REALTIME_TTL_SECONDS
            expire_at = (now + timedelta(seconds=ttl_seconds)).isoformat()
            batch.put_item(
                Item={
                    "acid": acid,
                    "message_id": msg["message_id"],
                    "message": msg["message"],
                    "source": msg.get("source", "llm"),
                    "status": msg.get("status", 0),
                    "category": msg.get("category", ""),
                    "realtime": is_realtime,
                    "created_at": now_iso,
                    "ttl": _calc_ttl(expire_at),
                    "expire_at": expire_at,
                }
            )
    elapsed_ms = round((time.perf_counter() - start) * 1000)
    logger.info("dynamo_put_messages", acid=acid, count=len(messages), elapsed_ms=elapsed_ms)


def get_messages_by_acid(
    acid: str, status_filter: list[int] | None = None, dynamodb: Any = None
) -> list[dict[str, Any]]:
    start = time.perf_counter()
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
    now = datetime.now(timezone.utc)
    filtered: list[dict[str, Any]] = []
    expired_count = 0
    for item in items:
        expire_at_str = item.get("expire_at")
        if expire_at_str is None:
            filtered.append(item)
            continue
        try:
            expire_at = datetime.fromisoformat(expire_at_str)
            if expire_at > now:
                filtered.append(item)
            else:
                expired_count += 1
        except (ValueError, TypeError):
            logger.warning("dynamo_invalid_expire_at", acid=acid, expire_at=expire_at_str)
            filtered.append(item)
    if expired_count > 0:
        logger.warning("dynamo_expired_filtered", acid=acid, filtered_count=expired_count)
    elapsed_ms = round((time.perf_counter() - start) * 1000)
    logger.info("dynamo_get_messages", acid=acid, count=len(filtered), elapsed_ms=elapsed_ms)
    return filtered


def update_message_status(acid: str, message_id: str, new_status: int, dynamodb: Any = None) -> None:
    start = time.perf_counter()
    table = get_table(dynamodb)
    table.update_item(
        Key={"acid": acid, "message_id": message_id},
        UpdateExpression="SET #s = :val",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":val": new_status},
    )
    elapsed_ms = round((time.perf_counter() - start) * 1000)
    logger.info("dynamo_update_status", acid=acid, message_id=message_id, new_status=new_status, elapsed_ms=elapsed_ms)


def count_inventory(acid: str, dynamodb: Any = None) -> Inventory:
    items = get_messages_by_acid(acid, status_filter=[0, 1], dynamodb=dynamodb)
    realtime_count = sum(1 for item in items if item.get("realtime") is True)
    non_realtime_count = sum(1 for item in items if item.get("realtime") is not True)
    return Inventory(realtime_count=realtime_count, non_realtime_count=non_realtime_count)
