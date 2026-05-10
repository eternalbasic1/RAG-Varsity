import io
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient, ASGITransport

from shared_contracts.documents import IngestionJob, ProcessingStage


@pytest.mark.asyncio
async def test_health_ok():
    from ingestion.main import create_app
    from ingestion.config import IngestionSettings

    cfg = IngestionSettings(
        service_name="ingestion-service",
        environment="local",
        azure_search_endpoint="https://fake.search.windows.net",
        azure_search_key="fake-key",
    )
    app = create_app(settings=cfg)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get("/ingest/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_ingest_file_returns_200():
    from ingestion.main import create_app
    from ingestion.config import IngestionSettings

    cfg = IngestionSettings(
        service_name="ingestion-service",
        environment="local",
        azure_search_endpoint="https://fake.search.windows.net",
        azure_search_key="fake-key",
    )
    app = create_app(settings=cfg)

    mock_job = IngestionJob(filename="test.pdf")
    mock_job.stage = ProcessingStage.COMPLETED
    mock_job.chunks_count = 5

    with patch("ingestion.routers.ingest._get_pipeline") as mock_get:
        mock_pipeline = AsyncMock()
        mock_pipeline.run.return_value = mock_job
        mock_get.return_value = mock_pipeline

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            pdf_bytes = io.BytesIO(b"%PDF-1.4 fake content")
            resp = await c.post(
                "/ingest/file",
                files={"file": ("test.pdf", pdf_bytes, "application/pdf")},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == ProcessingStage.COMPLETED
    assert data["chunks_indexed"] == 5
    assert data["filename"] == "test.pdf"


@pytest.mark.asyncio
async def test_ingest_rejects_non_pdf():
    from ingestion.main import create_app
    from ingestion.config import IngestionSettings

    cfg = IngestionSettings(
        service_name="ingestion-service",
        environment="local",
        azure_search_endpoint="https://fake.search.windows.net",
        azure_search_key="fake-key",
    )
    app = create_app(settings=cfg)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post(
            "/ingest/file",
            files={"file": ("doc.txt", io.BytesIO(b"text content"), "text/plain")},
        )
    assert resp.status_code == 400
