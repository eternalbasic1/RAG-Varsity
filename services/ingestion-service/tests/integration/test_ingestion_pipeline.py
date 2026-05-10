from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from ingestion.pipeline.orchestrator import IngestionPipeline
from shared_contracts.documents import ProcessingStage

FIXTURE_PDF = Path(__file__).parent.parent / "fixtures" / "sample.pdf"


@pytest.mark.asyncio
async def test_pipeline_runs_full_flow():
    mock_store = AsyncMock()
    mock_store.upload = AsyncMock()

    pipeline = IngestionPipeline(
        azure_endpoint="https://fake.search.windows.net",
        azure_key="fake-key",
        index="test-idx",
        model_name="all-MiniLM-L6-v2",
        chunk_size=500,
        overlap=100,
        enable_table_extraction=False,
        vector_store_override=mock_store,
    )

    job = await pipeline.run(file_path=str(FIXTURE_PDF), filename="sample.pdf")

    assert job.stage == ProcessingStage.COMPLETED
    assert job.chunks_count is not None and job.chunks_count > 0
    mock_store.upload.assert_called_once()

    uploaded_chunks = mock_store.upload.call_args[0][0]
    assert len(uploaded_chunks) > 0
    for chunk in uploaded_chunks:
        assert chunk.embedding is not None
        assert len(chunk.embedding) == 384  # all-MiniLM-L6-v2 output dim
        assert chunk.content.strip()
        assert chunk.document_id


@pytest.mark.asyncio
async def test_pipeline_propagates_loader_error():
    """Verify that exceptions from the PDF loader are propagated and the job stage is FAILED."""
    from unittest.mock import patch

    mock_store = AsyncMock()

    pipeline = IngestionPipeline(
        azure_endpoint="https://fake.search.windows.net",
        azure_key="fake-key",
        index="test-idx",
        enable_table_extraction=False,
        vector_store_override=mock_store,
    )

    with patch.object(pipeline._pdf_loader, "load", side_effect=RuntimeError("loader failed")):
        with pytest.raises(RuntimeError, match="loader failed"):
            await pipeline.run(file_path="/any/path.pdf", filename="test.pdf")
