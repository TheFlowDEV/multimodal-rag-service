import asyncio
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from src.schemas.deletion import (
        DeleteDocumentDbInput,
        DeleteDocumentQdrantInput,
        DeleteDocumentS3Input,
        DeleteDocumentWorkflowInput,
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
                DeletionActivities.delete_document_s3_files,
                DeleteDocumentS3Input(prefix=prefix),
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
