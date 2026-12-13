from litestar.datastructures import State
from temporalio.client import Client

from src.clients.qdrant import QdrantStore
from src.clients.s3 import S3Storage


def provide_qdrant(state: State) -> QdrantStore:
    return state.qdrant


def provide_s3(state: State) -> S3Storage:
    return state.s3


def provide_temporal(state: State) -> Client:
    return state.temporal
