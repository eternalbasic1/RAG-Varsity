import os
import tempfile

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse

from ..pipeline.orchestrator import IngestionPipeline
from ..config import IngestionSettings

router = APIRouter(prefix="/ingest", tags=["ingestion"])


def _get_pipeline() -> IngestionPipeline:
    s = IngestionSettings()
    return IngestionPipeline(
        azure_endpoint=s.azure_search_endpoint,
        azure_key=s.azure_search_key,
        index=s.azure_search_index,
        model_name=s.embedding_model,
        chunk_size=s.chunk_size,
        overlap=s.overlap,
        enable_table_extraction=s.enable_table_extraction,
    )


@router.post("/file")
async def ingest_file(file: UploadFile = File(...)) -> JSONResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    try:
        pipeline = _get_pipeline()
        job = await pipeline.run(file_path=tmp_path, filename=file.filename)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        os.unlink(tmp_path)

    return JSONResponse({
        "job_id": job.id,
        "status": job.stage,
        "chunks_indexed": job.chunks_count,
        "filename": job.filename,
    })


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}
