from uuid import UUID, uuid5

from qdrant_client import AsyncQdrantClient, models


class QdrantStore:
    def __init__(
        self, client: AsyncQdrantClient, collection: str, vector_size: int
    ) -> None:
        self._client = client
        self._collection = collection
        self._vector_size = vector_size

    async def ensure_collection(self) -> None:
        if await self._client.collection_exists(self._collection):
            return
        await self._client.create_collection(
            collection_name=self._collection,
            vectors_config=models.VectorParams(
                size=self._vector_size, distance=models.Distance.COSINE
            ),
        )
        await self._client.create_payload_index(
            collection_name=self._collection,
            field_name="chat_id",
            field_schema=models.KeywordIndexParams(
                type=models.KeywordIndexType.KEYWORD, is_tenant=True
            ),
        )
        await self._client.create_payload_index(
            collection_name=self._collection,
            field_name="document_id",
            field_schema=models.PayloadSchemaType.KEYWORD,
        )

    async def upsert_chunks(
        self,
        chat_id: UUID,
        document_id: UUID,
        chunks: list[str],
        vectors: list[list[float]],
        start_index: int = 0,
    ) -> None:
        points = [
            models.PointStruct(
                id=str(uuid5(document_id, str(start_index + i))),
                vector=vector,
                payload={
                    "chat_id": str(chat_id),
                    "document_id": str(document_id),
                    "chunk_index": start_index + i,
                    "text": text,
                },
            )
            for i, (text, vector) in enumerate(zip(chunks, vectors, strict=True))
        ]
        await self._client.upsert(collection_name=self._collection, points=points)

    async def search(
        self, chat_id: UUID, vector: list[float], limit: int = 5
    ) -> list[str]:
        response = await self._client.query_points(
            collection_name=self._collection,
            query=vector,
            query_filter=self._filter("chat_id", chat_id),
            limit=limit,
            with_payload=True,
        )
        return [p.payload["text"] for p in response.points if p.payload]

    async def delete_by_document(self, document_id: UUID) -> None:
        await self._client.delete(
            collection_name=self._collection,
            points_selector=models.FilterSelector(
                filter=self._filter("document_id", document_id)
            ),
        )

    async def delete_by_chat(self, chat_id: UUID) -> None:
        await self._client.delete(
            collection_name=self._collection,
            points_selector=models.FilterSelector(
                filter=self._filter("chat_id", chat_id)
            ),
        )

    @staticmethod
    def _filter(field: str, value: UUID) -> models.Filter:
        return models.Filter(
            must=[
                models.FieldCondition(
                    key=field, match=models.MatchValue(value=str(value))
                )
            ]
        )
