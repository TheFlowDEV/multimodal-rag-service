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


def test_ml_service_endpoints(ml_client) -> None:
    client, mock_s3_storage = ml_client
    assert client.get("/health").json() == {"status": "ok"}

    r_text = client.post("/embed/texts", json={"texts": ["hello"]})
    assert r_text.status_code == HTTP_200_OK
    assert r_text.json() == {"vectors": [[0.1, 0.2]]}

    r_img_q = client.post("/embed/image-queries", json={"texts": ["chart"]})
    assert r_img_q.status_code == HTTP_200_OK
    assert r_img_q.json() == {"vectors": [[0.3, 0.4]]}

    r_img = client.post(
        "/embed/images", json={"s3_keys": ["chats/1/docs/1/images/0.png"]}
    )
    assert r_img.status_code == HTTP_200_OK
    assert r_img.json() == {"vectors": [[0.5, 0.6]]}
    mock_s3_storage.download.assert_awaited_once_with("chats/1/docs/1/images/0.png")

    r_rerank = client.post(
        "/rerank", json={"query": "q", "documents": ["doc1", "doc2"]}
    )
    assert r_rerank.status_code == HTTP_200_OK
    assert r_rerank.json() == {"scores": [0.9, 0.1]}
