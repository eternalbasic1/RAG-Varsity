from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware

from .routers.ingest import router
from .config import IngestionSettings
from .middleware.correlation import correlation_id_middleware
from shared_utils import configure_logging


def create_app(settings: IngestionSettings | None = None) -> FastAPI:
    cfg = settings or IngestionSettings()
    configure_logging(level=cfg.log_level)
    app = FastAPI(title="Ingestion Service", version="1.0.0")
    app.add_middleware(BaseHTTPMiddleware, dispatch=correlation_id_middleware)
    app.include_router(router)
    app.state.settings = cfg
    return app


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("ingestion.main:create_app", factory=True, host="0.0.0.0", port=8001, reload=False)
