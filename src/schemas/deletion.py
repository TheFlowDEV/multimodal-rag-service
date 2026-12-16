from uuid import UUID

import msgspec


class DeleteDocumentWorkflowInput(msgspec.Struct, frozen=True, kw_only=True):
    chat_id: UUID
    document_id: UUID
    ingestion_workflow_id: str


class DeleteChatWorkflowInput(msgspec.Struct, frozen=True, kw_only=True):
    chat_id: UUID


class TerminateWorkflowInput(msgspec.Struct, frozen=True, kw_only=True):
    workflow_id: str
    reason: str = "Resource deleted by user"


class ListActiveChatDocumentsInput(msgspec.Struct, frozen=True, kw_only=True):
    chat_id: UUID


class DeleteDocumentQdrantInput(msgspec.Struct, frozen=True, kw_only=True):
    document_id: UUID


class DeleteChatQdrantInput(msgspec.Struct, frozen=True, kw_only=True):
    chat_id: UUID


class DeleteS3PrefixInput(msgspec.Struct, frozen=True, kw_only=True):
    prefix: str


class DeleteDocumentDbInput(msgspec.Struct, frozen=True, kw_only=True):
    document_id: UUID


class DeleteChatDbInput(msgspec.Struct, frozen=True, kw_only=True):
    chat_id: UUID
