from typing import Annotated, Any
from uuid import UUID

from litestar import Controller, Request, delete, get, post
from litestar.datastructures import UploadFile
from litestar.di import Provide
from litestar.enums import RequestEncodingType
from litestar.params import Body
from litestar.status_codes import HTTP_202_ACCEPTED
from litestar.types import Dependencies

from src.api.dependencies.services import provide_file_service
from src.schemas.file import DocumentResponse
from src.services.file import FileService


class FileController(Controller):
    path = "/api/v1"

    dependencies: Dependencies = {
        "file_service": Provide(provide_file_service),
    }

    @post("/chats/{chat_id:uuid}/files", status_code=HTTP_202_ACCEPTED)
    async def upload_file(
        self,
        chat_id: UUID,
        request: Request[str, Any, Any],
        data: Annotated[UploadFile, Body(media_type=RequestEncodingType.MULTI_PART)],
        file_service: FileService,
    ) -> DocumentResponse:
        """Загружает файл в MinIO и запускает асинхронный пайплайн индексации."""
        content = await data.read()
        return await file_service.upload_file(
            user_id=UUID(request.user),
            chat_id=chat_id,
            filename=data.filename,
            data=content,
            content_type=data.content_type,
        )

    @get("/chats/{chat_id:uuid}/files")
    async def list_files(
        self,
        chat_id: UUID,
        request: Request[str, Any, Any],
        file_service: FileService,
    ) -> list[DocumentResponse]:
        """Возвращает список документов чата и их статусы обработки."""
        return await file_service.list_files(
            user_id=UUID(request.user),
            chat_id=chat_id,
        )

    @get("/files/{document_id:uuid}")
    async def get_file(
        self,
        document_id: UUID,
        request: Request[str, Any, Any],
        file_service: FileService,
    ) -> DocumentResponse:
        """Возвращает метаданные и статус обработки конкретного документа."""
        return await file_service.get_file(
            user_id=UUID(request.user),
            document_id=document_id,
        )

    @delete("/files/{document_id:uuid}", status_code=HTTP_202_ACCEPTED)
    async def delete_file(
        self,
        document_id: UUID,
        request: Request[str, Any, Any],
        file_service: FileService,
    ) -> None:
        """Помечает документ на удаление и запускает асинхронную очистку."""
        await file_service.delete_file(
            user_id=UUID(request.user),
            document_id=document_id,
        )
