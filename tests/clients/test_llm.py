from unittest.mock import AsyncMock, MagicMock, patch

from openai.types.chat import ChatCompletionUserMessageParam

from src.clients.llm import LLMClient
from src.settings.llm import LLMSettings


def _make_chunk(content: str | None, *, has_choices: bool = True) -> MagicMock:
    chunk = MagicMock()
    if not has_choices:
        chunk.choices = []
        return chunk
    choice = MagicMock()
    choice.delta.content = content
    chunk.choices = [choice]
    return chunk


async def test_stream_chat_yields_non_empty_deltas() -> None:
    settings = LLMSettings(
        base_url="http://localhost:11434/v1",
        api_key="test-key",
        model="test-model",
        temperature=0.1,
        max_tokens=512,
    )

    async def _raw_stream():
        yield _make_chunk(None, has_choices=False)
        yield _make_chunk(None)
        yield _make_chunk("Привет, ")
        yield _make_chunk("")
        yield _make_chunk("мир!")

    mock_openai = MagicMock()
    mock_openai.chat.completions.create = AsyncMock(return_value=_raw_stream())
    messages = [ChatCompletionUserMessageParam(role="user", content="Скажи привет")]

    with patch("src.clients.llm.AsyncOpenAI", return_value=mock_openai):
        client = LLMClient(settings=settings)

        tokens = [token async for token in client.stream_chat(messages)]

    assert tokens == ["Привет, ", "мир!"]
    mock_openai.chat.completions.create.assert_awaited_once_with(
        model="test-model",
        messages=messages,
        temperature=0.1,
        max_tokens=512,
        stream=True,
    )


async def test_close_closes_underlying_openai_client() -> None:
    mock_openai = AsyncMock()
    with patch("src.clients.llm.AsyncOpenAI", return_value=mock_openai):
        client = LLMClient()

        await client.close()

    mock_openai.close.assert_awaited_once()
