from pytest import fixture
from litestar.testing import TestClient
from src.api.app import app

@fixture
def test_client():
    with TestClient(app) as client:
        yield client