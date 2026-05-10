from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from shared_contracts.search import SearchQuery

router = APIRouter(tags=["search"])

_service = None


def set_service(svc) -> None:
    global _service
    _service = svc


def _get_svc(request: Request):
    return _service or getattr(request.app.state, "service", None)


@router.post("/search")
async def search(query: SearchQuery, request: Request) -> JSONResponse:
    svc = _get_svc(request)
    results = await svc.search(query.query, query.top_k)
    return JSONResponse({"results": results})


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}
