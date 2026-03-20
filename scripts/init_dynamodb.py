"""DynamoDB Local のテーブル自動作成スクリプト.

API コンテナ起動時に DynamoDB Local へ first_messages テーブルを作成する。
テーブルが既に存在する場合はスキップし、冪等性を保証する。

このスクリプトは src/ パッケージに依存せず、環境変数から直接設定を読み取る。
"""

from __future__ import annotations

import os
import sys
import time

import boto3
from botocore.exceptions import ClientError, EndpointConnectionError

TABLE_NAME = os.environ.get("DYNAMODB_TABLE_NAME", "first_messages")
ENDPOINT_URL = os.environ.get("DYNAMODB_ENDPOINT_URL", "")
REGION = os.environ.get("AWS_DEFAULT_REGION", "ap-northeast-1")


def wait_for_dynamodb(max_retries: int = 10, interval: float = 3.0) -> None:
    """DynamoDB Local の起動完了をリトライ付きで待機する."""
    kwargs: dict[str, str] = {"region_name": REGION}
    if ENDPOINT_URL:
        kwargs["endpoint_url"] = ENDPOINT_URL
    dynamodb = boto3.client("dynamodb", **kwargs)
    for attempt in range(1, max_retries + 1):
        try:
            dynamodb.list_tables()
            print(f"DynamoDB Local に接続成功 (試行 {attempt}/{max_retries})")
            return
        except (EndpointConnectionError, ConnectionRefusedError):
            print(f"DynamoDB Local に接続できません (試行 {attempt}/{max_retries})、{interval}秒後にリトライ...")
            time.sleep(interval)
    print("DynamoDB Local への接続がタイムアウトしました")
    sys.exit(1)


def create_table_if_not_exists() -> None:
    """first_messages テーブルを作成する。既に存在する場合はスキップ."""
    kwargs: dict[str, str] = {"region_name": REGION}
    if ENDPOINT_URL:
        kwargs["endpoint_url"] = ENDPOINT_URL
    dynamodb = boto3.resource("dynamodb", **kwargs)
    try:
        dynamodb.create_table(
            TableName=TABLE_NAME,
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
        print(f"テーブル '{TABLE_NAME}' を作成しました")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceInUseException":
            print(f"テーブル '{TABLE_NAME}' は既に存在します。スキップします")
        else:
            raise


if __name__ == "__main__":
    print("DynamoDB Local の起動を待機中...")
    wait_for_dynamodb()
    create_table_if_not_exists()
    print("テーブル初期化完了")
