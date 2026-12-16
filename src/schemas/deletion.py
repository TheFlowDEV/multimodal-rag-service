from uuid import UUID

import msgspec


class DeleteDocumentWorkflowInput(msgspec.Struct, frozen=True, kw_only=True):
    chat_id: UUID
    document_id: UUID
    ingestion_workflow_id: str


class TerminateWorkflowInput(msgspec.Struct, frozen=True, kw_only=True):
    workflow_id: str
    reason: str = "Document deleted by user"


class DeleteDocumentQdrantInput(msgspec.Struct, frozen=True, kw_only=True):
    document_id: UUID


class DeleteDocumentS3Input(msgspec.Struct, frozen=True, kw_only=True):
    prefix: str


class DeleteDocumentDbInput(msgspec.Struct, frozen=True, kw_only=True):
    document_id: UUID
