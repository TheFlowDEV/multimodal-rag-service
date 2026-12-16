from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from litestar.status_codes import HTTP_200_OK
from litestar.testing import TestClient
from PIL import Image

from src.ml_service.app import app


def _make_png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (32, 32), color=(10, 20, 30)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def ml_client():
    mock_embedder = MagicMock()
    mock_embedder.embed_texts.return_value = [[0.1, 0.2]]
    mock_embedder.embed_image_queries.return_value = [[0.3, 0.4]]
    mock_embedder.embed_images.return_value = [[0.5, 0.6]]

    mock_reranker = MagicMock()
    mock_reranker.score.return_value = [0.9, 0.1]

    mock_s3_client = AsyncMock()
    mock_s3_cm = AsyncMock()
    mock_s3_cm.__aenter__.return_value = mock_s3_client
    mock_session = MagicMock()
    mock_session.client.return_value = mock_s3_cm

    mock_s3_storage = AsyncMock()
    mock_s3_storage.download.return_value = _make_png()

    with (
        patch("src.ml_service.app.FastEmbedder", return_value=mock_embedder),
        patch("src.ml_service.app.CrossEncoderReranker", return_value=mock_reranker),
        patch("src.ml_service.app.Session", return_value=mock_session),
        patch("src.ml_service.app.S3Storage", return_value=mock_s3_storage),
        TestClient(app) as client,
    ):
        yield client, mock_s3_storage


def test_health_returns_ok(ml_client) -> None:
    client, _ = ml_client

    response = client.get("/health")

    assert response.status_code == HTTP_200_OK
    assert response.json() == {"status": "ok"}


def test_embed_texts_returns_vectors(ml_client) -> None:
    client, _ = ml_client

    response = client.post("/embed/texts", json={"texts": ["hello"]})

    assert response.status_code == HTTP_200_OK
    assert response.json() == {"vectors": [[0.1, 0.2]]}


def test_embed_image_queries_returns_vectors(ml_client) -> None:
    client, _ = ml_client

    response = client.post("/embed/image-queries", json={"texts": ["chart"]})

    assert response.status_code == HTTP_200_OK
    assert response.json() == {"vectors": [[0.3, 0.4]]}


def test_embed_images_downloads_from_s3_and_returns_vectors(ml_client) -> None:
    client, mock_s3_storage = ml_client
    s3_key = "chats/1/docs/1/images/0.png"

    response = client.post("/embed/images", json={"s3_keys": [s3_key]})

    assert response.status_code == HTTP_200_OK
    assert response.json() == {"vectors": [[0.5, 0.6]]}
    mock_s3_storage.download.assert_awaited_once_with(s3_key)


def test_rerank_returns_scores(ml_client) -> None:
    client, _ = ml_client

    response = client.post(
        "/rerank", json={"query": "q", "documents": ["doc1", "doc2"]}
    )

    assert response.status_code == HTTP_200_OK
    assert response.json() == {"scores": [0.9, 0.1]}
