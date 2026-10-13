from litestar.status_codes import HTTP_200_OK


def test_index(test_client):
    response = test_client.get("/")

    assert response.status_code == HTTP_200_OK
    assert response.text == "Multimodal RAG app is ready"
