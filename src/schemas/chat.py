import datetime
from typing import Annotated
from uuid import UUID

import msgspec

from src.choices import ChatStatus, MessageRole, VectorModality

ChatTitleStr = Annotated[str, msgspec.Meta(min_length=1, max_length=255)]
MessageContentStr = Annotated[str, msgspec.Meta(min_length=1, max_length=16000)]


class CreateChatPayload(msgspec.Struct, frozen=True, kw_only=True):
    title: ChatTitleStr = "Новый блокнот"


class UpdateChatPayload(msgspec.Struct, frozen=True, kw_only=True):
    title: ChatTitleStr


class SendMessagePayload(msgspec.Struct, frozen=True, kw_only=True):
    content: MessageContentStr
    use_reranker: bool | None = None


class ChatResponse(msgspec.Struct, frozen=True, kw_only=True):
    id: UUID
    title: str
    status: ChatStatus
    created_at: datetime.datetime


class MessageResponse(msgspec.Struct, frozen=True, kw_only=True):
    id: UUID
    chat_id: UUID
    role: MessageRole
    content: str
    created_at: datetime.datetime


class SourceCitation(msgspec.Struct, frozen=True, kw_only=True):
    document_id: UUID
    chunk_index: int
    modality: VectorModality
    score: float
    page_number: int | None = None
    text_preview: str | None = None
    image_s3_key: str | None = None
