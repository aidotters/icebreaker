from unittest.mock import MagicMock, patch

import boto3
import pytest
from botocore.exceptions import EndpointConnectionError
from moto import mock_aws

from scripts.init_dynamodb import TABLE_NAME, create_table_if_not_exists, wait_for_dynamodb


class TestCreateTableIfNotExists:
    def test_creates_table(self, monkeypatch: object) -> None:
        """テーブルが存在しない場合に作成される."""
        with mock_aws():
            monkeypatch.setattr("scripts.init_dynamodb.REGION", "ap-northeast-1")  # type: ignore[attr-defined]
            monkeypatch.setattr("scripts.init_dynamodb.ENDPOINT_URL", "")  # type: ignore[attr-defined]
            create_table_if_not_exists()

            dynamodb = boto3.resource("dynamodb", region_name="ap-northeast-1")
            table_names = [t.name for t in dynamodb.tables.all()]
            assert TABLE_NAME in table_names

    def test_skips_existing_table(self, monkeypatch: object) -> None:
        """テーブルが既に存在する場合はスキップする."""
        with mock_aws():
            dynamodb = boto3.resource("dynamodb", region_name="ap-northeast-1")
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

            monkeypatch.setattr("scripts.init_dynamodb.REGION", "ap-northeast-1")  # type: ignore[attr-defined]
            monkeypatch.setattr("scripts.init_dynamodb.ENDPOINT_URL", "")  # type: ignore[attr-defined]
            create_table_if_not_exists()

            table_names = [t.name for t in dynamodb.tables.all()]
            assert table_names.count(TABLE_NAME) == 1


class TestWaitForDynamodb:
    @patch("scripts.init_dynamodb.boto3")
    @patch("scripts.init_dynamodb.time")
    def test_connects_on_first_attempt(self, mock_time: MagicMock, mock_boto3: MagicMock) -> None:
        """1回目の試行で接続成功する."""
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client
        mock_client.list_tables.return_value = {"TableNames": []}

        wait_for_dynamodb(max_retries=3, interval=1.0)

        mock_client.list_tables.assert_called_once()
        mock_time.sleep.assert_not_called()

    @patch("scripts.init_dynamodb.boto3")
    @patch("scripts.init_dynamodb.time")
    def test_retries_then_succeeds(self, mock_time: MagicMock, mock_boto3: MagicMock) -> None:
        """数回失敗後にリトライで接続成功する."""
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client
        mock_client.list_tables.side_effect = [
            EndpointConnectionError(endpoint_url="http://localhost:8000"),
            EndpointConnectionError(endpoint_url="http://localhost:8000"),
            {"TableNames": []},
        ]

        wait_for_dynamodb(max_retries=5, interval=0.1)

        assert mock_client.list_tables.call_count == 3
        assert mock_time.sleep.call_count == 2

    @patch("scripts.init_dynamodb.boto3")
    @patch("scripts.init_dynamodb.time")
    def test_timeout_exits(self, mock_time: MagicMock, mock_boto3: MagicMock) -> None:
        """全リトライ失敗で sys.exit(1) が呼ばれる."""
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client
        mock_client.list_tables.side_effect = EndpointConnectionError(
            endpoint_url="http://localhost:8000"
        )

        with pytest.raises(SystemExit) as exc_info:
            wait_for_dynamodb(max_retries=3, interval=0.1)

        assert exc_info.value.code == 1
        assert mock_client.list_tables.call_count == 3
        assert mock_time.sleep.call_count == 3
