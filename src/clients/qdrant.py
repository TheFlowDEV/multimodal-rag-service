from collections.abc import Mapping, Sequence
from uuid import UUID, uuid5

from qdrant_client import AsyncQdrantClient, models

from src.choices import VectorModality
from src.schemas.qdrant import ChunkToUpsert, RetrievedChunk


class QdrantStore:
    def __init__(
        self,
        client: AsyncQdrantClient,
        collection: str,
        text_vector_size: int,
        image_vector_size: int,
    ) -> None:
        self._client = client
        self._collection = collection
        self._text_vector_size = text_vector_size
        self._image_vector_size = image_vector_size

    async def ensure_collection(self) -> None:
        if await self._client.collection_exists(self._collection):
            return
        await self._client.create_collection(
            collection_name=self._collection,
            vectors_config={
                VectorModality.TEXT.value: models.VectorParams(
                    size=self._text_vector_size,
                    distance=models.Distance.COSINE,
                ),
                VectorModality.IMAGE.value: models.VectorParams(
                    size=self._image_vector_size,
                    distance=models.Distance.COSINE,
                ),
            },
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
        await self._client.create_payload_index(
            collection_name=self._collection,
            field_name="modality",
            field_schema=models.PayloadSchemaType.KEYWORD,
        )

    async def upsert_chunks(
        self,
        chat_id: UUID,
        document_id: UUID,
        chunks: Sequence[ChunkToUpsert],
    ) -> None:
        if not chunks:
            return

        points: list[models.PointStruct] = []
        for chunk in chunks:
            vectors: dict[str, models.Vector] = {}
            if chunk.text_vector is not None:
                vectors[VectorModality.TEXT.value] = chunk.text_vector
            if chunk.image_vector is not None:
                vectors[VectorModality.IMAGE.value] = chunk.image_vector

            if not vectors:
                raise ValueError(
                    f"Chunk {chunk.chunk_index} ({chunk.modality}) must have at least one vector"
                )

            points.append(
                models.PointStruct(
                    id=str(
                        uuid5(
                            document_id, f"{chunk.modality.value}:{chunk.chunk_index}"
                        )
                    ),
                    vector=vectors,
                    payload={
                        "chat_id": str(chat_id),
                        "document_id": str(document_id),
                        "chunk_index": chunk.chunk_index,
                        "modality": chunk.modality.value,
                        "text": chunk.text,
                        "image_s3_key": chunk.image_s3_key,
                        "page_number": chunk.page_number,
                    },
                )
            )

        await self._client.upsert(collection_name=self._collection, points=points)

    async def search(
        self,
        chat_id: UUID,
        vectors: Mapping[VectorModality, list[float]],
        limit: int = 5,
        prefetch_limit: int = 20,
        modality: VectorModality | None = None,
    ) -> list[RetrievedChunk]:
        if not vectors:
            raise ValueError("At least one vector must be provided")

        query_filter = self._filter(chat_id=chat_id, modality=modality)

        if len(vectors) == 1:
            [(name, vector)] = vectors.items()
            response = await self._client.query_points(
                collection_name=self._collection,
                query=vector,
                using=name.value,
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
            )
        else:
            response = await self._client.query_points(
                collection_name=self._collection,
                prefetch=[
                    models.Prefetch(
                        query=vector,
                        using=name.value,
                        filter=query_filter,
                        limit=prefetch_limit,
                    )
                    for name, vector in vectors.items()
                ],
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=limit,
                with_payload=True,
            )

        return self._to_retrieved_chunks(response.points)

    async def delete_by_document(self, document_id: UUID) -> None:
        await self._client.delete(
            collection_name=self._collection,
            points_selector=models.FilterSelector(
                filter=self._filter(document_id=document_id)
            ),
        )

    async def delete_by_chat(self, chat_id: UUID) -> None:
        await self._client.delete(
            collection_name=self._collection,
            points_selector=models.FilterSelector(filter=self._filter(chat_id=chat_id)),
        )

    @staticmethod
    def _to_retrieved_chunks(
        points: Sequence[models.ScoredPoint],
    ) -> list[RetrievedChunk]:
        results: list[RetrievedChunk] = []
        for point in points:
            payload = point.payload
            if not payload:
                continue
            results.append(
                RetrievedChunk(
                    document_id=UUID(str(payload["document_id"])),
                    chunk_index=int(payload["chunk_index"]),
                    score=point.score,
                    modality=VectorModality(str(payload["modality"])),
                    text=payload.get("text"),
                    image_s3_key=payload.get("image_s3_key"),
                    page_number=payload.get("page_number"),
                )
            )
        return results

    @staticmethod
    def _filter(**fields: UUID | str | None) -> models.Filter:
        conditions: list[models.Condition] = [
            models.FieldCondition(key=field, match=models.MatchValue(value=str(value)))
            for field, value in fields.items()
            if value is not None
        ]
        return models.Filter(must=conditions)
