import pytest
from unittest.mock import AsyncMock
from httpx import AsyncClient, ASGITransport

from shared_contracts.search import SearchResult


@pytest.mark.asyncio
async def test_health_ok():
    from retrieval.main import create_app
    from retrieval.config import RetrievalSettings

    cfg = RetrievalSettings(
        service_name="retrieval-service",
        environment="local",
        azure_search_endpoint="https://fake.search.windows.net",
        azure_search_key="fake-key",
    )

    mock_svc = AsyncMock()
    mock_svc.search.return_value = []

    from retrieval.routers import search as search_mod
    search_mod._service = mock_svc

    app = create_app(settings=cfg)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_search_returns_results():
    from retrieval.main import create_app
    from retrieval.config import RetrievalSettings
    from retrieval.routers import search as search_mod

    cfg = RetrievalSettings(
        service_name="retrieval-service",
        environment="local",
        azure_search_endpoint="https://fake.search.windows.net",
        azure_search_key="fake-key",
    )

    mock_svc = AsyncMock()
    mock_svc.search.return_value = [
        {"chunk_id": "c1", "content": "stocks are equity", "score": 0.9, "document_id": "d1", "page": 1}
    ]
    search_mod._service = mock_svc

    app = create_app(settings=cfg)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post("/search", json={"query": "what is a stock", "top_k": 5})

    assert resp.status_code == 200
    data = resp.json()
    assert len(data["results"]) == 1
    assert data["results"][0]["content"] == "stocks are equity"
    mock_svc.search.assert_called_once_with("what is a stock", 5)
