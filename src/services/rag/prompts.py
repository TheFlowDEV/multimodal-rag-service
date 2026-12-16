from collections.abc import Sequence

from openai.types.chat import (
    ChatCompletionAssistantMessageParam,
    ChatCompletionContentPartImageParam,
    ChatCompletionContentPartParam,
    ChatCompletionContentPartTextParam,
    ChatCompletionMessageParam,
    ChatCompletionSystemMessageParam,
    ChatCompletionUserMessageParam,
)

from src.choices import MessageRole
from src.schemas.qdrant import RetrievedChunk

RAG_SYSTEM_PROMPT = (
    "Ты ассистент для работы с документами и изображениями. "
    "Отвечай точно и по делу, опираясь на предоставленные фрагменты и изображения. "
    "Если в источниках указан номер страницы, ссылайся на него. "
    "Если информации в контексте недостаточно, честно сообщи об этом."
)

RAG_CONTEXT_TEMPLATE = (
    "Контекст из документов:\n\n{context}\n\nВопрос пользователя: {question}"
)


def format_context_prompt(*, question: str, chunks: Sequence[RetrievedChunk]) -> str:
    context_lines: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        if chunk.text:
            page_info = (
                f", стр. {chunk.page_number}" if chunk.page_number is not None else ""
            )
            context_lines.append(f"[Источник {idx}{page_info}]\n{chunk.text}")

    if not context_lines:
        return question

    return RAG_CONTEXT_TEMPLATE.format(
        context="\n\n".join(context_lines),
        question=question,
    )


def build_rag_messages(
    *,
    history: Sequence[tuple[MessageRole, str]],
    question: str,
    chunks: Sequence[RetrievedChunk],
    image_data_urls: Sequence[str],
) -> list[ChatCompletionMessageParam]:
    messages: list[ChatCompletionMessageParam] = [
        ChatCompletionSystemMessageParam(role="system", content=RAG_SYSTEM_PROMPT)
    ]

    for role, text in history:
        if not text.strip():
            continue
        if role == MessageRole.USER:
            messages.append(ChatCompletionUserMessageParam(role="user", content=text))
        elif role == MessageRole.ASSISTANT:
            messages.append(
                ChatCompletionAssistantMessageParam(role="assistant", content=text)
            )

    prompt_text = format_context_prompt(question=question, chunks=chunks)

    if not image_data_urls:
        messages.append(
            ChatCompletionUserMessageParam(role="user", content=prompt_text)
        )
        return messages

    parts: list[ChatCompletionContentPartParam] = [
        ChatCompletionContentPartTextParam(type="text", text=prompt_text),
        *(
            ChatCompletionContentPartImageParam(
                type="image_url", image_url={"url": url}
            )
            for url in image_data_urls
        ),
    ]
    messages.append(ChatCompletionUserMessageParam(role="user", content=parts))
    return messages
