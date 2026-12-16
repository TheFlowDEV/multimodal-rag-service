import asyncio
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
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
    from src.workflows.activities.deletion import DeletionActivities


@workflow.defn(name="DeleteDocumentWorkflow")
class DeleteDocumentWorkflow:
    def __init__(self) -> None:
        self._retry = RetryPolicy(
            maximum_attempts=5,
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(seconds=30),
        )

    @workflow.run
    async def run(self, params: DeleteDocumentWorkflowInput) -> None:
        await workflow.execute_activity_method(
            DeletionActivities.terminate_workflow,
            TerminateWorkflowInput(workflow_id=params.ingestion_workflow_id),
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=self._retry,
        )

        prefix = f"chats/{params.chat_id}/documents/{params.document_id}/"
        await asyncio.gather(
            workflow.execute_activity_method(
                DeletionActivities.delete_document_vectors,
                DeleteDocumentQdrantInput(document_id=params.document_id),
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=self._retry,
            ),
            workflow.execute_activity_method(
                DeletionActivities.delete_s3_prefix,
                DeleteS3PrefixInput(prefix=prefix),
                start_to_close_timeout=timedelta(minutes=5),
                retry_policy=self._retry,
            ),
        )

        await workflow.execute_activity_method(
            DeletionActivities.delete_document_record,
            DeleteDocumentDbInput(document_id=params.document_id),
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=self._retry,
        )


@workflow.defn(name="DeleteChatWorkflow")
class DeleteChatWorkflow:
    def __init__(self) -> None:
        self._retry = RetryPolicy(
            maximum_attempts=5,
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(seconds=30),
        )

    @workflow.run
    async def run(self, params: DeleteChatWorkflowInput) -> None:
        active_doc_ids = await workflow.execute_activity_method(
            DeletionActivities.list_active_chat_documents,
            ListActiveChatDocumentsInput(chat_id=params.chat_id),
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=self._retry,
        )

        if active_doc_ids:
            await asyncio.gather(
                *(
                    workflow.execute_activity_method(
                        DeletionActivities.terminate_workflow,
                        TerminateWorkflowInput(
                            workflow_id=f"ingest-document-{doc_id}",
                            reason="Chat deleted by user",
                        ),
                        start_to_close_timeout=timedelta(seconds=30),
                        retry_policy=self._retry,
                    )
                    for doc_id in active_doc_ids
                )
            )

        await asyncio.gather(
            workflow.execute_activity_method(
                DeletionActivities.delete_chat_vectors,
                DeleteChatQdrantInput(chat_id=params.chat_id),
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=self._retry,
            ),
            workflow.execute_activity_method(
                DeletionActivities.delete_s3_prefix,
                DeleteS3PrefixInput(prefix=f"chats/{params.chat_id}/"),
                start_to_close_timeout=timedelta(minutes=5),
                retry_policy=self._retry,
            ),
        )

        await workflow.execute_activity_method(
            DeletionActivities.delete_chat_record,
            DeleteChatDbInput(chat_id=params.chat_id),
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=self._retry,
        )
