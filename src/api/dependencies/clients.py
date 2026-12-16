from litestar.datastructures import State
from temporalio.client import Client

from src.clients.llm import LLMClient
from src.clients.qdrant import QdrantStore
from src.clients.s3 import S3Storage
from src.services.rag.embeddings import FastEmbedder
from src.services.rag.reranker import CrossEncoderReranker


def provide_qdrant(state: State) -> QdrantStore:
    return state.qdrant


def provide_s3(state: State) -> S3Storage:
    return state.s3


def provide_temporal(state: State) -> Client:
    return state.temporal


def provide_llm(state: State) -> LLMClient:
    return state.llm


def provide_embedder(state: State) -> FastEmbedder:
    return state.embedder


def provide_reranker(state: State) -> CrossEncoderReranker:
    return state.reranker
