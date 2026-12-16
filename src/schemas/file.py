import datetime
from uuid import UUID

import msgspec

from src.choices import FilePreprocessingStatus


class DocumentResponse(msgspec.Struct, frozen=True, kw_only=True):
    id: UUID
    chat_id: UUID
    filename: str
    file_size_bytes: int
    status: FilePreprocessingStatus
    error_message: str | None
    created_at: datetime.datetime
