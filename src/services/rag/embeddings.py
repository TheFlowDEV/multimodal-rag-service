from collections.abc import Sequence
from pathlib import Path

from fastembed import ImageEmbedding, TextEmbedding
from PIL import Image

from src.settings.embeddings import EmbeddingsSettings, embeddings_settings


class FastEmbedder:
    def __init__(self, settings: EmbeddingsSettings = embeddings_settings) -> None:
        self.text_model = TextEmbedding(settings.text_model)
        self.clip_text_model = TextEmbedding(settings.clip_text_model)
        self.image_model = ImageEmbedding(settings.clip_image_model)

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self.text_model.embed(texts)]

    def embed_image_queries(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self.clip_text_model.embed(texts)]

    def embed_images(
        self, images: Sequence[str | Path | Image.Image]
    ) -> list[list[float]]:
        return [v.tolist() for v in self.image_model.embed(images)]
