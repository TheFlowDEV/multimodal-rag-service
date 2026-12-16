import msgspec


class EmbedTextsRequest(msgspec.Struct, frozen=True, kw_only=True):
    texts: list[str]


class EmbedImagesRequest(msgspec.Struct, frozen=True, kw_only=True):
    s3_keys: list[str]


class EmbeddingsResponse(msgspec.Struct, frozen=True, kw_only=True):
    vectors: list[list[float]]


class RerankRequest(msgspec.Struct, frozen=True, kw_only=True):
    query: str
    documents: list[str]


class RerankResponse(msgspec.Struct, frozen=True, kw_only=True):
    scores: list[float]
