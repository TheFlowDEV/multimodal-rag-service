from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from temporalio.service import RPCError, RPCStatusCode
from temporalio.testing import ActivityEnvironment

from src.activities.deletion import DeletionActivities
from src.schemas.deletion import (
    DeleteChatDbInput,
    DeleteChatQdrantInput,
    DeleteChatWorkflowInput,
    DeleteDocumentDbInput,
    DeleteDocumentQdrantInput,
    DeleteDocumentWorkflowInput,
    DeleteS3PrefixInput,
    ListActiveChatDocumentsInput,
    TerminateWorkflowInput,
)
from src.workflows.deletion import DeleteChatWorkflow, DeleteDocumentWorkflow


@pytest.fixture
def deletion_deps() -> tuple[DeletionActivities, AsyncMock, AsyncMock, MagicMock]:
    session_maker = MagicMock(return_value=AsyncMock())
    s3 = AsyncMock()
    qdrant = AsyncMock()
    temporal = MagicMock()
    activities = DeletionActivities(
        session_maker=session_maker,
        s3=s3,
        qdrant=qdrant,
        temporal=temporal,
    )
    return activities, s3, qdrant, temporal


async def test_terminate_workflow_ignores_not_found(deletion_deps) -> None:
    activities, _, _, temporal = deletion_deps
    handle = AsyncMock()
    handle.terminate.side_effect = RPCError("not found", RPCStatusCode.NOT_FOUND, b"")
    temporal.get_workflow_handle.return_value = handle
    env = ActivityEnvironment()

    await env.run(
        activities.terminate_workflow,
        TerminateWorkflowInput(workflow_id="ingest-document-123"),
    )

    handle.terminate.assert_awaited_once()


async def test_list_active_chat_documents_returns_ids(deletion_deps) -> None:
    activities, _, _, _ = deletion_deps
    chat_id = uuid4()
    expected_ids = [uuid4(), uuid4()]
    env = ActivityEnvironment()

    with patch("src.activities.deletion.DocumentRepository") as doc_repo:
        doc_repo.return_value.list_active_ingestion_ids = AsyncMock(
            return_value=expected_ids
        )

        result = await env.run(
            activities.list_active_chat_documents,
            ListActiveChatDocumentsInput(chat_id=chat_id),
        )

    assert result == expected_ids


async def test_delete_document_vectors_calls_qdrant(deletion_deps) -> None:
    activities, _, qdrant, _ = deletion_deps
    doc_id = uuid4()
    env = ActivityEnvironment()

    await env.run(
        activities.delete_document_vectors,
        DeleteDocumentQdrantInput(document_id=doc_id),
    )

    qdrant.delete_by_document.assert_awaited_once_with(doc_id)


async def test_delete_chat_vectors_calls_qdrant(deletion_deps) -> None:
    activities, _, qdrant, _ = deletion_deps
    chat_id = uuid4()
    env = ActivityEnvironment()

    await env.run(
        activities.delete_chat_vectors,
        DeleteChatQdrantInput(chat_id=chat_id),
    )

    qdrant.delete_by_chat.assert_awaited_once_with(chat_id)


async def test_delete_s3_prefix_calls_s3_storage(deletion_deps) -> None:
    activities, s3, _, _ = deletion_deps
    prefix = f"chats/{uuid4()}/"
    env = ActivityEnvironment()

    await env.run(
        activities.delete_s3_prefix,
        DeleteS3PrefixInput(prefix=prefix),
    )

    s3.delete_prefix.assert_awaited_once_with(prefix)


async def test_delete_document_record_deletes_in_repository(deletion_deps) -> None:
    activities, _, _, _ = deletion_deps
    doc_id = uuid4()
    env = ActivityEnvironment()

    with patch("src.activities.deletion.DocumentRepository") as doc_repo:
        doc_repo.return_value.delete_by_id = AsyncMock()

        await env.run(
            activities.delete_document_record,
            DeleteDocumentDbInput(document_id=doc_id),
        )

        doc_repo.return_value.delete_by_id.assert_awaited_once_with(doc_id)


async def test_delete_chat_record_deletes_in_repository(deletion_deps) -> None:
    activities, _, _, _ = deletion_deps
    chat_id = uuid4()
    env = ActivityEnvironment()

    with patch("src.activities.deletion.ChatRepository") as chat_repo:
        chat_repo.return_value.delete_by_id = AsyncMock()

        await env.run(
            activities.delete_chat_record,
            DeleteChatDbInput(chat_id=chat_id),
        )

        chat_repo.return_value.delete_by_id.assert_awaited_once_with(chat_id)


async def test_delete_document_workflow_order() -> None:
    chat_id = uuid4()
    doc_id = uuid4()
    wf = DeleteDocumentWorkflow()
    params = DeleteDocumentWorkflowInput(
        chat_id=chat_id,
        document_id=doc_id,
        ingestion_workflow_id=f"ingest-document-{doc_id}",
    )
    calls: list[tuple[str, object]] = []

    async def _fake_execute(method, arg, **kwargs):
        calls.append((method.__name__, arg))

    with patch(
        "src.workflows.deletion.workflow.execute_activity_method",
        side_effect=_fake_execute,
    ):
        await wf.run(params)

    names = [name for name, _ in calls]
    assert names[0] == "terminate_workflow"
    assert set(names[1:3]) == {"delete_document_vectors", "delete_s3_prefix"}
    assert names[3] == "delete_document_record"
    assert calls[0][1] == TerminateWorkflowInput(
        workflow_id=f"ingest-document-{doc_id}"
    )
    assert calls[3][1] == DeleteDocumentDbInput(document_id=doc_id)


async def test_delete_chat_workflow_terminates_active_docs_and_cleans_up() -> None:
    chat_id = uuid4()
    doc1 = uuid4()
    doc2 = uuid4()
    wf = DeleteChatWorkflow()
    params = DeleteChatWorkflowInput(chat_id=chat_id)
    calls: list[tuple[str, object]] = []

    async def _fake_execute(method, arg, **kwargs):
        calls.append((method.__name__, arg))
        if method.__name__ == "list_active_chat_documents":
            return [doc1, doc2]
        return None

    with patch(
        "src.workflows.deletion.workflow.execute_activity_method",
        side_effect=_fake_execute,
    ):
        await wf.run(params)

    names = [name for name, _ in calls]
    assert names[0] == "list_active_chat_documents"
    assert names[1:3] == ["terminate_workflow", "terminate_workflow"]
    assert set(names[3:5]) == {"delete_chat_vectors", "delete_s3_prefix"}
    assert names[5] == "delete_chat_record"
    assert calls[5][1] == DeleteChatDbInput(chat_id=chat_id)
