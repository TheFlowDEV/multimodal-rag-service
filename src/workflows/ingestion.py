from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

from src.choices import FilePreprocessingStatus

with workflow.unsafe.imports_passed_through():
    from src.schemas.ingestion import (
        EmbedAndIndexInput,
        EmbedAndIndexOutput,
        ExtractDocumentInput,
        ExtractDocumentOutput,
        IngestionWorkflowInput,
        UpdateDocumentStatusInput,
    )
    from src.workflows.activities.document import DocumentActivities
    from src.workflows.activities.ingestion import IngestionActivities


@workflow.defn(name="DocumentIngestionWorkflow")
class DocumentIngestionWorkflow:
    def __init__(self) -> None:
        self._status_retry = RetryPolicy(
            maximum_attempts=5,
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(seconds=30),
        )
        self._extract_retry = RetryPolicy(
            maximum_attempts=3,
            initial_interval=timedelta(seconds=2),
            maximum_interval=timedelta(seconds=30),
            non_retryable_error_types=["ValueError"],
        )
        self._index_retry = RetryPolicy(
            maximum_attempts=3,
            initial_interval=timedelta(seconds=2),
            maximum_interval=timedelta(seconds=60),
        )

    @workflow.run
    async def run(self, params: IngestionWorkflowInput) -> EmbedAndIndexOutput:
        await workflow.execute_activity_method(
            DocumentActivities.update_document_status,
            UpdateDocumentStatusInput(
                document_id=params.document_id,
                status=FilePreprocessingStatus.PROCESSING,
            ),
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=self._status_retry,
        )

        try:
            extracted: ExtractDocumentOutput = await workflow.execute_activity_method(
                IngestionActivities.extract_document,
                ExtractDocumentInput(
                    chat_id=params.chat_id,
                    document_id=params.document_id,
                    file_s3_key=params.file_s3_key,
                    filename=params.filename,
                ),
                task_queue=params.heavy_task_queue,
                start_to_close_timeout=timedelta(minutes=5),
                retry_policy=self._extract_retry,
            )

            indexed: EmbedAndIndexOutput = await workflow.execute_activity_method(
                IngestionActivities.embed_and_index_document,
                EmbedAndIndexInput(manifest_s3_key=extracted.manifest_s3_key),
                task_queue=params.heavy_task_queue,
                start_to_close_timeout=timedelta(minutes=15),
                heartbeat_timeout=timedelta(minutes=2),
                retry_policy=self._index_retry,
            )

            await workflow.execute_activity_method(
                DocumentActivities.update_document_status,
                UpdateDocumentStatusInput(
                    document_id=params.document_id,
                    status=FilePreprocessingStatus.COMPLETED,
                ),
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=self._status_retry,
            )
            return indexed
        except Exception as exc:
            await workflow.execute_activity_method(
                DocumentActivities.update_document_status,
                UpdateDocumentStatusInput(
                    document_id=params.document_id,
                    status=FilePreprocessingStatus.FAILED,
                    error_message=str(exc),
                ),
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=self._status_retry,
            )
            raise
