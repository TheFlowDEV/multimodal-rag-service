from unittest.mock import AsyncMock, MagicMock

import pytest

from src.clients.s3 import S3Storage


@pytest.fixture
def mock_s3_client() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def s3_storage(mock_s3_client: AsyncMock) -> S3Storage:
    return S3Storage(client=mock_s3_client, bucket="test-bucket")


async def test_upload_without_content_type(
    s3_storage: S3Storage, mock_s3_client: AsyncMock
) -> None:
    key = "chats/1/doc.txt"
    data = b"hello"

    await s3_storage.upload(key, data)

    mock_s3_client.put_object.assert_awaited_once_with(
        Bucket="test-bucket", Key=key, Body=data
    )


async def test_upload_with_content_type(
    s3_storage: S3Storage, mock_s3_client: AsyncMock
) -> None:
    key = "chats/1/doc.pdf"
    data = b"%PDF-1.4"

    await s3_storage.upload(key, data, content_type="application/pdf")

    mock_s3_client.put_object.assert_awaited_once_with(
        Bucket="test-bucket",
        Key=key,
        Body=data,
        ContentType="application/pdf",
    )


async def test_download_reads_object_stream(
    s3_storage: S3Storage, mock_s3_client: AsyncMock
) -> None:
    body_stream = AsyncMock()
    body_stream.read.return_value = b"file-bytes"
    body_cm = AsyncMock()
    body_cm.__aenter__.return_value = body_stream
    mock_s3_client.get_object.return_value = {"Body": body_cm}

    result = await s3_storage.download("chats/1/doc.pdf")

    assert result == b"file-bytes"
    mock_s3_client.get_object.assert_awaited_once_with(
        Bucket="test-bucket", Key="chats/1/doc.pdf"
    )


async def test_delete_removes_single_object(
    s3_storage: S3Storage, mock_s3_client: AsyncMock
) -> None:
    key = "chats/1/doc.pdf"

    await s3_storage.delete(key)

    mock_s3_client.delete_object.assert_awaited_once_with(Bucket="test-bucket", Key=key)


async def test_delete_prefix_paginates_and_skips_empty_pages(
    s3_storage: S3Storage, mock_s3_client: AsyncMock
) -> None:
    async def _paginate(**kwargs):
        yield {"Contents": [{"Key": "chats/1/a.png"}, {"Key": "chats/1/b.png"}]}
        yield {}
        yield {"Contents": [{"Key": "chats/1/manifest.json"}]}

    paginator = MagicMock()
    paginator.paginate.side_effect = _paginate
    mock_s3_client.get_paginator = MagicMock(return_value=paginator)

    await s3_storage.delete_prefix("chats/1/")

    mock_s3_client.get_paginator.assert_called_once_with("list_objects_v2")
    paginator.paginate.assert_called_once_with(Bucket="test-bucket", Prefix="chats/1/")
    assert mock_s3_client.delete_objects.await_count == 2
    assert mock_s3_client.delete_objects.await_args_list[0].kwargs == {
        "Bucket": "test-bucket",
        "Delete": {"Objects": [{"Key": "chats/1/a.png"}, {"Key": "chats/1/b.png"}]},
    }
    assert mock_s3_client.delete_objects.await_args_list[1].kwargs == {
        "Bucket": "test-bucket",
        "Delete": {"Objects": [{"Key": "chats/1/manifest.json"}]},
    }
