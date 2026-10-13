from fastembed import ImageEmbedding, TextEmbedding


class FastEmbedder:
    def __init__(self):
        self.text_model = TextEmbedding("Qdrant/clip-ViT-B-32-text")
        self.image_model = ImageEmbedding("Qdrant/clip-ViT-B-32-visual")

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self.text_model.embed(texts)]

    def embed_images(self, images: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self.image_model.embed(images)]
