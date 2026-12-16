from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from temporalio.service import RPCError, RPCStatusCode
from temporalio.testing import ActivityEnvironment

from src.schemas.deletion import (
    DeleteDocumentDbInput,
    DeleteDocumentQdrantInput,
    DeleteDocumentS3Input,
    DeleteDocumentWorkflowInput,
    TerminateWorkflowInput,
)
from src.workflows.activities.deletion import DeletionActivities
from src.workflows.deletion import DeleteDocumentWorkflow


async def test_terminate_workflow_ignores_not_found() -> None:
    handle = AsyncMock()
    handle.terminate.side_effect = RPCError("not found", RPCStatusCode.NOT_FOUND, b"")
    temporal = MagicMock()
    temporal.get_workflow_handle.return_value = handle

    activities = DeletionActivities(
        session_maker=MagicMock(),
        s3=AsyncMock(),
        qdrant=AsyncMock(),
        temporal=temporal,
    )

    env = ActivityEnvironment()
    await env.run(
        activities.terminate_workflow,
        TerminateWorkflowInput(workflow_id="ingest-document-123"),
    )

    handle.terminate.assert_awaited_once()


async def test_deletion_activities_call_qdrant_s3_and_db() -> None:
    doc_id = uuid4()
    s3 = AsyncMock()
    qdrant = AsyncMock()
    session = AsyncMock()
    session_maker = MagicMock(return_value=session)

    activities = DeletionActivities(
        session_maker=session_maker,
        s3=s3,
        qdrant=qdrant,
        temporal=MagicMock(),
    )
    env = ActivityEnvironment()

    await env.run(
        activities.delete_document_vectors,
        DeleteDocumentQdrantInput(document_id=doc_id),
    )
    await env.run(
        activities.delete_document_s3_files,
        DeleteDocumentS3Input(prefix=f"chats/1/documents/{doc_id}/"),
    )
    with patch("src.workflows.activities.deletion.DocumentRepository") as doc_repo:
        doc_repo.return_value.delete_by_id = AsyncMock()
        await env.run(
            activities.delete_document_record,
            DeleteDocumentDbInput(document_id=doc_id),
        )
        doc_repo.return_value.delete_by_id.assert_awaited_once_with(doc_id)

    qdrant.delete_by_document.assert_awaited_once_with(doc_id)
    s3.delete_prefix.assert_awaited_once_with(f"chats/1/documents/{doc_id}/")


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
    assert set(names[1:3]) == {"delete_document_vectors", "delete_document_s3_files"}
    assert names[3] == "delete_document_record"
    assert calls[0][1] == TerminateWorkflowInput(
        workflow_id=f"ingest-document-{doc_id}"
    )
    assert calls[3][1] == DeleteDocumentDbInput(document_id=doc_id)
