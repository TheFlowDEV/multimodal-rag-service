import asyncio
import base64
from collections.abc import AsyncIterator, Sequence
from uuid import UUID

import msgspec
import structlog
from botocore.exceptions import BotoCoreError, ClientError
from litestar.response import ServerSentEventMessage
from temporalio.client import Client

from src.choices import ChatStatus, MessageRole, VectorModality
from src.clients.llm import LLMClient
from src.clients.qdrant import QdrantStore
from src.clients.s3 import S3Storage
from src.exceptions import InvalidMessageError, NotFoundError
from src.orm.models import Chat, Message
from src.orm.unit_of_work import AsyncUnitOfWork
from src.repositories.chat import ChatRepository
from src.repositories.message import MessageRepository
from src.schemas.chat import ChatResponse, MessageResponse, SourceCitation
from src.schemas.deletion import DeleteChatWorkflowInput
from src.schemas.qdrant import RetrievedChunk
from src.services.rag.embeddings import FastEmbedder
from src.services.rag.prompts import build_rag_messages
from src.services.rag.reranker import CrossEncoderReranker
from src.settings.llm import LLMSettings, llm_settings
from src.settings.reranker import RerankerSettings, reranker_settings
from src.settings.temporal import TemporalSettings, temporal_settings
from src.workflows.deletion import DeleteChatWorkflow

logger = structlog.get_logger(__name__)


class ChatService:
    def __init__(
        self,
        uow: AsyncUnitOfWork,
        s3: S3Storage,
        qdrant: QdrantStore,
        temporal: Client,
        llm: LLMClient,
        embedder: FastEmbedder,
        reranker: CrossEncoderReranker | None = None,
        llm_cfg: LLMSettings = llm_settings,
        reranker_cfg: RerankerSettings = reranker_settings,
        temporal_cfg: TemporalSettings = temporal_settings,
    ) -> None:
        self._uow = uow
        self._s3 = s3
        self._qdrant = qdrant
        self._temporal = temporal
        self._llm = llm
        self._embedder = embedder
        self._reranker = reranker
        self._llm_cfg = llm_cfg
        self._reranker_cfg = reranker_cfg
        self._temporal_cfg = temporal_cfg

    async def create_chat(self, *, user_id: UUID, title: str) -> ChatResponse:
        cleaned = title.strip()
        if not cleaned:
            raise InvalidMessageError("Название чата не может быть пустым")
        async with self._uow as session:
            chat = await ChatRepository(session).create(user_id=user_id, title=cleaned)
            return self._to_chat_response(chat)

    async def list_chats(self, *, user_id: UUID) -> list[ChatResponse]:
        async with self._uow as session:
            chats = await ChatRepository(session).list_by_user(user_id)
            return [self._to_chat_response(chat) for chat in chats]

    async def get_chat(self, *, user_id: UUID, chat_id: UUID) -> ChatResponse:
        async with self._uow as session:
            chat = await ChatRepository(session).get_user_chat(
                chat_id=chat_id, user_id=user_id
            )
            if chat is None:
                raise NotFoundError("Чат не найден")
            return self._to_chat_response(chat)

    async def update_chat(
        self, *, user_id: UUID, chat_id: UUID, title: str
    ) -> ChatResponse:
        cleaned = title.strip()
        if not cleaned:
            raise InvalidMessageError("Название чата не может быть пустым")

        async with self._uow as session:
            repo = ChatRepository(session)
            chat = await repo.get_user_chat(chat_id=chat_id, user_id=user_id)
            if chat is None:
                raise NotFoundError("Чат не найден")
            await repo.update_title(chat_id=chat_id, title=cleaned)
            chat.title = cleaned
            return self._to_chat_response(chat)

    async def delete_chat(self, *, user_id: UUID, chat_id: UUID) -> None:
        async with self._uow as session:
            repo = ChatRepository(session)
            chat = await repo.get_user_chat(chat_id=chat_id, user_id=user_id)
            if chat is None:
                raise NotFoundError("Чат не найден")
            await repo.update_status(chat_id=chat_id, status=ChatStatus.DELETING)

        try:
            await self._temporal.start_workflow(
                DeleteChatWorkflow.run,
                DeleteChatWorkflowInput(chat_id=chat_id),
                id=f"delete-chat-{chat_id}",
                task_queue=self._temporal_cfg.task_queue,
            )
        except Exception as exc:
            logger.error(
                "delete_chat_workflow_start_failed",
                chat_id=str(chat_id),
                error=str(exc),
            )
            async with self._uow as session:
                await ChatRepository(session).update_status(
                    chat_id=chat_id, status=ChatStatus.ACTIVE
                )
            raise

        logger.info("chat_deletion_scheduled", chat_id=str(chat_id))

    async def list_messages(
        self, *, user_id: UUID, chat_id: UUID
    ) -> list[MessageResponse]:
        async with self._uow as session:
            chat = await ChatRepository(session).get_user_chat(
                chat_id=chat_id, user_id=user_id
            )
            if chat is None:
                raise NotFoundError("Чат не найден")
            messages = await MessageRepository(session).list_by_chat(chat_id)
            return [self._to_message_response(msg) for msg in messages]

    async def prepare_answer_stream(
        self,
        *,
        user_id: UUID,
        chat_id: UUID,
        content: str,
        use_reranker: bool | None = None,
    ) -> AsyncIterator[ServerSentEventMessage]:
        question = content.strip()
        if not question:
            raise InvalidMessageError("Сообщение не может быть пустым")

        async with self._uow as session:
            chat = await ChatRepository(session).get_user_chat(
                chat_id=chat_id, user_id=user_id
            )
            if chat is None:
                raise NotFoundError("Чат не найден")

            msg_repo = MessageRepository(session)
            history = await msg_repo.list_by_chat(
                chat_id, limit=self._llm_cfg.history_limit
            )
            history_pairs = [(m.role, m.content) for m in history]
            await msg_repo.create(
                chat_id=chat_id,
                role=MessageRole.USER,
                content=question,
            )

        rerank_enabled = (
            use_reranker if use_reranker is not None else self._reranker_cfg.enabled
        )
        return self._generate_sse_events(
            chat_id=chat_id,
            question=question,
            history=history_pairs,
            rerank_enabled=rerank_enabled,
        )

    async def _generate_sse_events(
        self,
        *,
        chat_id: UUID,
        question: str,
        history: Sequence[tuple[MessageRole, str]],
        rerank_enabled: bool,
    ) -> AsyncIterator[ServerSentEventMessage]:
        try:
            chunks = await self._retrieve_context(
                chat_id=chat_id,
                question=question,
                rerank_enabled=rerank_enabled,
            )
            citations = [self._to_citation(chunk) for chunk in chunks]
            yield ServerSentEventMessage(
                event="sources",
                data=msgspec.json.encode(citations).decode(),
            )

            image_data_urls = await self._load_context_images(chunks)
            messages = build_rag_messages(
                history=history,
                question=question,
                chunks=chunks,
                image_data_urls=image_data_urls,
            )

            answer_parts: list[str] = []
            async for delta in self._llm.stream_chat(messages):
                answer_parts.append(delta)
                yield ServerSentEventMessage(
                    event="delta",
                    data=msgspec.json.encode({"text": delta}).decode(),
                )

            full_answer = "".join(answer_parts)
            async with self._uow as session:
                assistant_msg = await MessageRepository(session).create(
                    chat_id=chat_id,
                    role=MessageRole.ASSISTANT,
                    content=full_answer,
                )

            yield ServerSentEventMessage(
                event="done",
                data=msgspec.json.encode(
                    {"message_id": str(assistant_msg.id)}
                ).decode(),
            )
        except Exception as exc:
            logger.exception("chat_stream_failed", chat_id=str(chat_id))
            yield ServerSentEventMessage(
                event="error",
                data=msgspec.json.encode({"detail": str(exc)}).decode(),
            )

    async def _retrieve_context(
        self, *, chat_id: UUID, question: str, rerank_enabled: bool
    ) -> list[RetrievedChunk]:
        text_vec, image_vec = await asyncio.gather(
            asyncio.to_thread(self._embedder.embed_texts, [question]),
            asyncio.to_thread(self._embedder.embed_image_queries, [question]),
        )

        should_rerank = rerank_enabled and self._reranker is not None
        search_limit = (
            max(self._llm_cfg.retrieval_limit, self._reranker_cfg.candidates_limit)
            if should_rerank
            else self._llm_cfg.retrieval_limit
        )

        chunks = await self._qdrant.search(
            chat_id=chat_id,
            vectors={
                VectorModality.TEXT: text_vec[0],
                VectorModality.IMAGE: image_vec[0],
            },
            limit=search_limit,
        )

        if (
            should_rerank and self._reranker is not None and chunks
        ):  # Check self._reranker for mypy
            return await asyncio.to_thread(
                self._reranker.rerank,
                question,
                chunks,
                top_k=self._llm_cfg.retrieval_limit,
                max_image_only=self._llm_cfg.max_context_images,
            )

        return chunks

    async def _load_context_images(self, chunks: Sequence[RetrievedChunk]) -> list[str]:
        image_keys = [
            chunk.image_s3_key for chunk in chunks if chunk.image_s3_key is not None
        ][: self._llm_cfg.max_context_images]

        data_urls: list[str] = []
        for key in image_keys:
            try:
                raw = await self._s3.download(key)
            except (BotoCoreError, ClientError, OSError) as exc:
                logger.warning("context_image_download_failed", key=key, error=str(exc))
                continue
            encoded = base64.b64encode(raw).decode("ascii")
            data_urls.append(f"data:image/png;base64,{encoded}")
        return data_urls

    @staticmethod
    def _to_citation(chunk: RetrievedChunk) -> SourceCitation:
        preview = (
            f"{chunk.text[:200]}..."
            if chunk.text and len(chunk.text) > 200
            else chunk.text
        )
        return SourceCitation(
            document_id=chunk.document_id,
            chunk_index=chunk.chunk_index,
            modality=chunk.modality,
            score=chunk.score,
            page_number=chunk.page_number,
            text_preview=preview,
            image_s3_key=chunk.image_s3_key,
        )

    @staticmethod
    def _to_chat_response(chat: Chat) -> ChatResponse:
        return ChatResponse(
            id=chat.id,
            title=chat.title,
            status=chat.status,
            created_at=chat.created_at,
        )

    @staticmethod
    def _to_message_response(message: Message) -> MessageResponse:
        return MessageResponse(
            id=message.id,
            chat_id=message.chat_id,
            role=message.role,
            content=message.content,
            created_at=message.created_at,
        )
