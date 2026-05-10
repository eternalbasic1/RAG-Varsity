from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware

from .routers.search import router, set_service
from .config import RetrievalSettings
from .services.retrieval_service import RetrievalService
from .embedder.sentence_transformer import SentenceTransformerEmbedder
from .providers.azure_vector_store import AzureVectorStore
from .cache.redis_cache import RedisCache, NoOpCache
from .middleware.correlation import correlation_id_middleware
from shared_utils import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg: RetrievalSettings = app.state.settings
    embedder = SentenceTransformerEmbedder(cfg.embedding_model)
    store = AzureVectorStore(cfg.azure_search_endpoint, cfg.azure_search_key, cfg.azure_search_index)

    cache: RedisCache | NoOpCache = NoOpCache()
    if cfg.redis_url:
        import redis.asyncio as aioredis
        client = aioredis.from_url(cfg.redis_url, decode_responses=True)
        cache = RedisCache(client=client, ttl=cfg.cache_ttl_seconds)

    svc = RetrievalService(
        embedder=embedder,
        vector_store=store,
        cache=cache,
        model_name=cfg.embedding_model,
    )
    set_service(svc)
    yield


def create_app(settings: RetrievalSettings | None = None) -> FastAPI:
    cfg = settings or RetrievalSettings()
    configure_logging(level=cfg.log_level)
    app = FastAPI(title="Retrieval Service", version="1.0.0", lifespan=lifespan)
    app.add_middleware(BaseHTTPMiddleware, dispatch=correlation_id_middleware)
    app.state.settings = cfg
    app.include_router(router)
    return app


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("retrieval.main:create_app", factory=True, host="0.0.0.0", port=8002, reload=False)
