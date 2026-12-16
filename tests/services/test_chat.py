import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import msgspec
import pytest

from src.choices import ChatStatus, MessageRole, VectorModality
from src.exceptions import InvalidMessageError, NotFoundError
from src.orm.models import Chat, Message
from src.schemas.deletion import DeleteChatWorkflowInput
from src.schemas.qdrant import RetrievedChunk
from src.services.chat import ChatService
from src.settings.llm import LLMSettings
from src.settings.reranker import RerankerSettings
from src.settings.temporal import TemporalSettings


@pytest.fixture
def mock_uow() -> MagicMock:
    session = AsyncMock()
    uow = MagicMock()
    uow.__aenter__ = AsyncMock(return_value=session)
    uow.__aexit__ = AsyncMock(return_value=None)
    return uow


@pytest.fixture
def mock_s3() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def mock_qdrant() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def mock_temporal() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def mock_llm() -> MagicMock:
    return MagicMock()


@pytest.fixture
def mock_ml() -> AsyncMock:
    ml = AsyncMock()
    ml.embed_texts.return_value = [[0.1, 0.2]]
    ml.embed_image_queries.return_value = [[0.3, 0.4]]
    ml.rerank.side_effect = lambda query, chunks, **kwargs: list(reversed(chunks))[
        : kwargs["top_k"]
    ]
    return ml


@pytest.fixture
def chat_service(
    mock_uow: MagicMock,
    mock_s3: AsyncMock,
    mock_qdrant: AsyncMock,
    mock_temporal: AsyncMock,
    mock_llm: MagicMock,
    mock_ml: AsyncMock,
) -> ChatService:
    return ChatService(
        uow=mock_uow,
        s3=mock_s3,
        qdrant=mock_qdrant,
        temporal=mock_temporal,
        llm=mock_llm,
        ml=mock_ml,
        llm_cfg=LLMSettings(retrieval_limit=5, max_context_images=2),
        reranker_cfg=RerankerSettings(enabled=False, candidates_limit=20),
        temporal_cfg=TemporalSettings(task_queue="light-q"),
    )


def _make_chat(user_id, title: str = "Мой блокнот") -> Chat:
    chat = Chat(user_id=user_id, title=title, status=ChatStatus.ACTIVE)
    chat.id = uuid4()
    chat.created_at = datetime.datetime.now(datetime.UTC)
    return chat


def _make_message(chat_id, role: MessageRole, content: str) -> Message:
    msg = Message(chat_id=chat_id, role=role, content=content)
    msg.id = uuid4()
    msg.created_at = datetime.datetime.now(datetime.UTC)
    return msg


async def test_create_chat_returns_response(chat_service: ChatService) -> None:
    user_id = uuid4()
    chat = _make_chat(user_id, title="Диплом")

    with patch("src.services.chat.ChatRepository") as repo:
        repo.return_value.create = AsyncMock(return_value=chat)

        result = await chat_service.create_chat(user_id=user_id, title="  Диплом  ")

    assert result.id == chat.id
    assert result.title == "Диплом"
    assert result.status == ChatStatus.ACTIVE


async def test_delete_chat_marks_deleting_and_starts_workflow(
    chat_service: ChatService,
    mock_temporal: AsyncMock,
) -> None:
    user_id = uuid4()
    chat = _make_chat(user_id)

    with patch("src.services.chat.ChatRepository") as repo:
        repo.return_value.get_user_chat = AsyncMock(return_value=chat)
        repo.return_value.update_status = AsyncMock()

        await chat_service.delete_chat(user_id=user_id, chat_id=chat.id)

        repo.return_value.update_status.assert_awaited_once_with(
            chat_id=chat.id, status=ChatStatus.DELETING
        )

    mock_temporal.start_workflow.assert_awaited_once()
    wf_call = mock_temporal.start_workflow.await_args
    assert wf_call.args[1] == DeleteChatWorkflowInput(chat_id=chat.id)
    assert wf_call.kwargs["id"] == f"delete-chat-{chat.id}"
    assert wf_call.kwargs["task_queue"] == "light-q"


async def test_delete_chat_reverts_status_when_temporal_fails(
    chat_service: ChatService,
    mock_temporal: AsyncMock,
) -> None:
    user_id = uuid4()
    chat = _make_chat(user_id)
    mock_temporal.start_workflow.side_effect = RuntimeError("Temporal down")

    with patch("src.services.chat.ChatRepository") as repo:
        repo.return_value.get_user_chat = AsyncMock(return_value=chat)
        repo.return_value.update_status = AsyncMock()

        with pytest.raises(RuntimeError, match="Temporal down"):
            await chat_service.delete_chat(user_id=user_id, chat_id=chat.id)

        assert repo.return_value.update_status.await_count == 2
        assert (
            repo.return_value.update_status.await_args_list[1].kwargs["status"]
            == ChatStatus.ACTIVE
        )


async def test_prepare_answer_stream_rejects_blank_message(
    chat_service: ChatService,
) -> None:
    user_id = uuid4()
    chat_id = uuid4()

    with pytest.raises(InvalidMessageError):
        await chat_service.prepare_answer_stream(
            user_id=user_id, chat_id=chat_id, content="   "
        )


async def test_prepare_answer_stream_raises_not_found_for_missing_chat(
    chat_service: ChatService,
) -> None:
    user_id = uuid4()
    chat_id = uuid4()

    with patch("src.services.chat.ChatRepository") as repo:
        repo.return_value.get_user_chat = AsyncMock(return_value=None)

        with pytest.raises(NotFoundError):
            await chat_service.prepare_answer_stream(
                user_id=user_id, chat_id=chat_id, content="Привет"
            )


async def test_prepare_answer_stream_runs_multimodal_rag_and_streams_sse(
    chat_service: ChatService,
    mock_s3: AsyncMock,
    mock_qdrant: AsyncMock,
    mock_llm: MagicMock,
) -> None:
    user_id = uuid4()
    chat = _make_chat(user_id)
    doc_id = uuid4()
    assistant_msg = _make_message(chat.id, MessageRole.ASSISTANT, "Ответ на вопрос")
    mock_qdrant.search.return_value = [
        RetrievedChunk(
            document_id=doc_id,
            chunk_index=0,
            score=0.88,
            modality=VectorModality.TEXT,
            text="Выручка выросла на 20%",
            page_number=3,
        ),
        RetrievedChunk(
            document_id=doc_id,
            chunk_index=0,
            score=0.31,
            modality=VectorModality.IMAGE,
            image_s3_key=f"chats/{chat.id}/documents/{doc_id}/images/0.png",
            page_number=3,
        ),
    ]
    mock_s3.download.return_value = b"\x89PNG\r\n"

    captured_messages = []

    async def _fake_stream(messages):
        captured_messages.extend(messages)
        yield "Ответ "
        yield "на вопрос"

    mock_llm.stream_chat.side_effect = _fake_stream

    with (
        patch("src.services.chat.ChatRepository") as chat_repo,
        patch("src.services.chat.MessageRepository") as msg_repo,
    ):
        chat_repo.return_value.get_user_chat = AsyncMock(return_value=chat)
        msg_repo.return_value.list_by_chat = AsyncMock(return_value=[])
        msg_repo.return_value.create = AsyncMock(
            side_effect=[
                _make_message(chat.id, MessageRole.USER, "Что с выручкой?"),
                assistant_msg,
            ]
        )

        stream = await chat_service.prepare_answer_stream(
            user_id=user_id,
            chat_id=chat.id,
            content="Что с выручкой?",
        )
        events = [event async for event in stream]

    assert [e.event for e in events] == ["sources", "delta", "delta", "done"]
    sources_data = msgspec.json.decode(str(events[0].data))
    assert len(sources_data) == 2
    assert sources_data[0]["page_number"] == 3
    assert msgspec.json.decode(str(events[1].data)) == {"text": "Ответ "}
    assert msgspec.json.decode(str(events[2].data)) == {"text": "на вопрос"}
    assert msgspec.json.decode(str(events[3].data)) == {
        "message_id": str(assistant_msg.id)
    }

    search_vectors = mock_qdrant.search.await_args.kwargs["vectors"]
    assert set(search_vectors.keys()) == {VectorModality.TEXT, VectorModality.IMAGE}

    last_user_msg = captured_messages[-1]
    assert last_user_msg["role"] == "user"
    assert isinstance(last_user_msg["content"], list)
    assert last_user_msg["content"][1]["type"] == "image_url"
    assert last_user_msg["content"][1]["image_url"]["url"].startswith(
        "data:image/png;base64,"
    )


async def test_reranker_skipped_when_flag_disabled(
    chat_service: ChatService,
    mock_qdrant: AsyncMock,
    mock_llm: MagicMock,
    mock_ml: AsyncMock,
) -> None:
    user_id = uuid4()
    chat = _make_chat(user_id)
    mock_qdrant.search.return_value = [
        RetrievedChunk(
            document_id=uuid4(),
            chunk_index=0,
            score=0.8,
            modality=VectorModality.TEXT,
            text="Чанк 0",
        )
    ]

    async def _fake_stream(messages):
        yield "ok"

    mock_llm.stream_chat.side_effect = _fake_stream

    with (
        patch("src.services.chat.ChatRepository") as chat_repo,
        patch("src.services.chat.MessageRepository") as msg_repo,
    ):
        chat_repo.return_value.get_user_chat = AsyncMock(return_value=chat)
        msg_repo.return_value.list_by_chat = AsyncMock(return_value=[])
        msg_repo.return_value.create = AsyncMock(
            side_effect=[
                _make_message(chat.id, MessageRole.USER, "q1"),
                _make_message(chat.id, MessageRole.ASSISTANT, "ok"),
            ]
        )

        stream = await chat_service.prepare_answer_stream(
            user_id=user_id, chat_id=chat.id, content="q1"
        )
        _ = [event async for event in stream]

    mock_ml.rerank.assert_not_awaited()
    assert mock_qdrant.search.await_args.kwargs["limit"] == 5


async def test_reranker_called_when_per_request_flag_enabled(
    chat_service: ChatService,
    mock_qdrant: AsyncMock,
    mock_llm: MagicMock,
    mock_ml: AsyncMock,
) -> None:
    user_id = uuid4()
    chat = _make_chat(user_id)
    doc_id = uuid4()
    mock_qdrant.search.return_value = [
        RetrievedChunk(
            document_id=doc_id,
            chunk_index=0,
            score=0.8,
            modality=VectorModality.TEXT,
            text="Чанк 0",
        ),
        RetrievedChunk(
            document_id=doc_id,
            chunk_index=1,
            score=0.7,
            modality=VectorModality.TEXT,
            text="Чанк 1",
        ),
    ]

    async def _fake_stream(messages):
        yield "ok"

    mock_llm.stream_chat.side_effect = _fake_stream

    with (
        patch("src.services.chat.ChatRepository") as chat_repo,
        patch("src.services.chat.MessageRepository") as msg_repo,
    ):
        chat_repo.return_value.get_user_chat = AsyncMock(return_value=chat)
        msg_repo.return_value.list_by_chat = AsyncMock(return_value=[])
        msg_repo.return_value.create = AsyncMock(
            side_effect=[
                _make_message(chat.id, MessageRole.USER, "q2"),
                _make_message(chat.id, MessageRole.ASSISTANT, "ok"),
            ]
        )

        stream = await chat_service.prepare_answer_stream(
            user_id=user_id, chat_id=chat.id, content="q2", use_reranker=True
        )
        events = [event async for event in stream]

    mock_ml.rerank.assert_awaited_once()
    assert mock_qdrant.search.await_args.kwargs["limit"] == 20
    sources = msgspec.json.decode(str(events[0].data))
    assert [s["chunk_index"] for s in sources] == [1, 0]
