import datetime
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from litestar.connection import ASGIConnection
from litestar.di import Provide
from litestar.middleware import DefineMiddleware
from litestar.middleware.authentication import (
    AbstractAuthenticationMiddleware,
    AuthenticationResult,
)
from litestar.status_codes import (
    HTTP_200_OK,
    HTTP_202_ACCEPTED,
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
    HTTP_413_REQUEST_ENTITY_TOO_LARGE,
)
from litestar.testing import create_test_client

from src.api.app import app_error_handler
from src.api.routers import FileController
from src.choices import FilePreprocessingStatus
from src.exceptions import AppError, FileTooLargeError, InvalidFileError, NotFoundError
from src.schemas.file import DocumentResponse
from src.services.file import FileService

TEST_USER_ID = uuid4()


class _FakeAuthMiddleware(AbstractAuthenticationMiddleware):
    async def authenticate_request(
        self, connection: ASGIConnection
    ) -> AuthenticationResult:
        return AuthenticationResult(user=str(TEST_USER_ID), auth=None)


@pytest.fixture
def mock_file_service() -> AsyncMock:
    return AsyncMock(spec=FileService)


@pytest.fixture
def client(mock_file_service: AsyncMock, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        FileController,
        "dependencies",
        {"file_service": Provide(lambda: mock_file_service, sync_to_thread=False)},
    )
    with create_test_client(
        route_handlers=[FileController],
        middleware=[DefineMiddleware(_FakeAuthMiddleware)],
        exception_handlers={AppError: app_error_handler},
    ) as test_client:
        yield test_client


def _doc_response(chat_id: UUID, doc_id: UUID | None = None) -> DocumentResponse:
    return DocumentResponse(
        id=doc_id or uuid4(),
        chat_id=chat_id,
        filename="lecture.pdf",
        file_size_bytes=128,
        status=FilePreprocessingStatus.PENDING,
        error_message=None,
        created_at=datetime.datetime.now(datetime.UTC),
    )


def test_upload_file_returns_202(client, mock_file_service: AsyncMock) -> None:
    chat_id = uuid4()
    doc = _doc_response(chat_id)
    mock_file_service.upload_file.return_value = doc

    response = client.post(
        f"/api/v1/chats/{chat_id}/files",
        files={"file": ("lecture.pdf", b"%PDF-1.4 data", "application/pdf")},
    )

    assert response.status_code == HTTP_202_ACCEPTED
    body = response.json()
    assert body["id"] == str(doc.id)
    assert body["filename"] == "lecture.pdf"
    assert body["status"] == "PENDING"

    mock_file_service.upload_file.assert_awaited_once_with(
        user_id=TEST_USER_ID,
        chat_id=chat_id,
        filename="lecture.pdf",
        data=b"%PDF-1.4 data",
        content_type="application/pdf",
    )


@pytest.mark.parametrize(
    ("exc", "expected_status"),
    [
        (InvalidFileError("Bad format"), HTTP_400_BAD_REQUEST),
        (FileTooLargeError("Too large"), HTTP_413_REQUEST_ENTITY_TOO_LARGE),
        (NotFoundError("Chat not found"), HTTP_404_NOT_FOUND),
    ],
)
def test_upload_file_maps_domain_errors(
    client,
    mock_file_service: AsyncMock,
    exc: AppError,
    expected_status: int,
) -> None:
    chat_id = uuid4()
    mock_file_service.upload_file.side_effect = exc

    response = client.post(
        f"/api/v1/chats/{chat_id}/files",
        files={"file": ("bad.bin", b"123", "application/octet-stream")},
    )

    assert response.status_code == expected_status
    assert response.json()["detail"] == str(exc)


def test_list_files_returns_documents(client, mock_file_service: AsyncMock) -> None:
    chat_id = uuid4()
    docs = [_doc_response(chat_id), _doc_response(chat_id)]
    mock_file_service.list_files.return_value = docs

    response = client.get(f"/api/v1/chats/{chat_id}/files")

    assert response.status_code == HTTP_200_OK
    assert len(response.json()) == 2
    mock_file_service.list_files.assert_awaited_once_with(
        user_id=TEST_USER_ID, chat_id=chat_id
    )


def test_get_file_returns_single_document(client, mock_file_service: AsyncMock) -> None:
    chat_id = uuid4()
    doc = _doc_response(chat_id)
    mock_file_service.get_file.return_value = doc

    response = client.get(f"/api/v1/files/{doc.id}")

    assert response.status_code == HTTP_200_OK
    assert response.json()["id"] == str(doc.id)
    mock_file_service.get_file.assert_awaited_once_with(
        user_id=TEST_USER_ID, document_id=doc.id
    )


def test_delete_file_returns_202(client, mock_file_service: AsyncMock) -> None:
    doc_id = uuid4()

    response = client.delete(f"/api/v1/files/{doc_id}")

    assert response.status_code == HTTP_202_ACCEPTED
    mock_file_service.delete_file.assert_awaited_once_with(
        user_id=TEST_USER_ID, document_id=doc_id
    )
