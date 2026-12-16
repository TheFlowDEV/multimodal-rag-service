from collections.abc import Sequence
from functools import cached_property
from pathlib import Path

from fastembed import ImageEmbedding, TextEmbedding
from PIL import Image

from src.settings.embeddings import EmbeddingsSettings, embeddings_settings


class FastEmbedder:
    def __init__(self, settings: EmbeddingsSettings = embeddings_settings) -> None:
        self._settings = settings

    @cached_property
    def text_model(self) -> TextEmbedding:
        return TextEmbedding(self._settings.text_model)

    @cached_property
    def clip_text_model(self) -> TextEmbedding:
        return TextEmbedding(self._settings.clip_text_model)

    @cached_property
    def image_model(self) -> ImageEmbedding:
        return ImageEmbedding(self._settings.clip_image_model)

    def warmup(self) -> None:
        _ = self.text_model
        _ = self.clip_text_model
        _ = self.image_model

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self.text_model.embed(texts)]

    def embed_image_queries(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self.clip_text_model.embed(texts)]

    def embed_images(
        self, images: Sequence[str | Path | Image.Image]
    ) -> list[list[float]]:
        return [v.tolist() for v in self.image_model.embed(images)]
