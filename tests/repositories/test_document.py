from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from src.choices import FilePreprocessingStatus
from src.orm.models import Document
from src.repositories.document import DocumentRepository
from tests.repositories.conftest import compile_pg_sql


async def test_document_repo_create_adds_and_flushes(mock_session: AsyncMock) -> None:
    doc_id = uuid4()
    chat_id = uuid4()
    repo = DocumentRepository(mock_session)

    doc = await repo.create(
        document_id=doc_id,
        chat_id=chat_id,
        filename="report.pdf",
        file_s3_key="chats/1/report.pdf",
        file_size_bytes=512,
    )

    assert isinstance(doc, Document)
    assert doc.id == doc_id
    assert doc.chat_id == chat_id
    assert doc.filename == "report.pdf"
    assert doc.status == FilePreprocessingStatus.PENDING
    mock_session.add.assert_called_once_with(doc)
    mock_session.flush.assert_awaited_once()


async def test_document_repo_get_user_document_joins_active_chat_and_excludes_deleting(
    mock_session: AsyncMock,
) -> None:
    doc_id = uuid4()
    user_id = uuid4()
    expected = Document(
        chat_id=uuid4(),
        filename="a.pdf",
        file_s3_key="k",
        file_size_bytes=10,
    )
    exec_result = MagicMock()
    exec_result.scalar_one_or_none.return_value = expected
    mock_session.execute.return_value = exec_result
    repo = DocumentRepository(mock_session)

    result = await repo.get_user_document(document_id=doc_id, user_id=user_id)

    assert result is expected
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "JOIN chats ON documents.chat_id = chats.id" in sql
    assert "documents.status != 'DELETING'" in sql
    assert "chats.user_id =" in sql
    assert "chats.status = 'ACTIVE'" in sql


async def test_document_repo_list_by_chat_excludes_deleting_ordered_desc(
    mock_session: AsyncMock,
) -> None:
    chat_id = uuid4()
    docs = [
        Document(chat_id=chat_id, filename="1.pdf", file_s3_key="k1", file_size_bytes=1)
    ]
    exec_result = MagicMock()
    exec_result.scalars.return_value.all.return_value = docs
    mock_session.execute.return_value = exec_result
    repo = DocumentRepository(mock_session)

    result = await repo.list_by_chat(chat_id)

    assert list(result) == docs
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "documents.status != 'DELETING'" in sql
    assert "ORDER BY documents.created_at DESC" in sql


async def test_document_repo_update_status_updates_status_and_error(
    mock_session: AsyncMock,
) -> None:
    doc_id = uuid4()
    repo = DocumentRepository(mock_session)

    await repo.update_status(
        document_id=doc_id,
        status=FilePreprocessingStatus.FAILED,
        error_message="broken pdf",
    )

    mock_session.execute.assert_awaited_once()
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "UPDATE documents SET status='FAILED', error_message='broken pdf'" in sql


async def test_document_repo_list_active_ingestion_ids_filters_pending_and_processing(
    mock_session: AsyncMock,
) -> None:
    chat_id = uuid4()
    active_ids = [uuid4(), uuid4()]
    exec_result = MagicMock()
    exec_result.scalars.return_value.all.return_value = active_ids
    mock_session.execute.return_value = exec_result
    repo = DocumentRepository(mock_session)

    result = await repo.list_active_ingestion_ids(chat_id)

    assert result == active_ids
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "documents.status IN ('PENDING', 'PROCESSING')" in sql


async def test_document_repo_delete_by_id_executes_delete(
    mock_session: AsyncMock,
) -> None:
    doc_id = uuid4()
    repo = DocumentRepository(mock_session)

    await repo.delete_by_id(doc_id)

    mock_session.execute.assert_awaited_once()
    sql = compile_pg_sql(mock_session.execute.await_args.args[0])
    assert "DELETE FROM documents WHERE documents.id =" in sql
