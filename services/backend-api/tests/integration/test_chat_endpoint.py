import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock
from shared_contracts import ChatResponse
from backend.config import BackendSettings

def make_test_settings():
    return BackendSettings(service_name="backend-api", environment="local")

@pytest.fixture
def mock_chat_service():
    mock = AsyncMock()
    mock.ask.return_value = ChatResponse(answer="test answer", chunks_used=["chunk 1"])
    return mock

async def test_health_returns_ok():
    from backend.main import create_app
    app = create_app(settings=make_test_settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

async def test_ready_returns_ok():
    from backend.main import create_app
    app = create_app(settings=make_test_settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get("/ready")
    assert resp.status_code == 200

async def test_chat_returns_200(mock_chat_service):
    from backend.main import create_app
    from backend.routers.chat import get_chat_service
    app = create_app(settings=make_test_settings())
    app.dependency_overrides[get_chat_service] = lambda: mock_chat_service
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post("/chat", json={"question": "What is a stock?"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["answer"] == "test answer"
    assert data["chunks_used"] == ["chunk 1"]

async def test_chat_validates_empty_question(mock_chat_service):
    from backend.main import create_app
    from backend.routers.chat import get_chat_service
    app = create_app(settings=make_test_settings())
    app.dependency_overrides[get_chat_service] = lambda: mock_chat_service
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post("/chat", json={"question": ""})
    assert resp.status_code == 422
