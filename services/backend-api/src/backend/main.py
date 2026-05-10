from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routers import health, chat
from .config import BackendSettings
from shared_utils import configure_logging

def create_app(settings: BackendSettings | None = None) -> FastAPI:
    cfg = settings or BackendSettings()
    configure_logging(level=cfg.log_level)
    app = FastAPI(title="Backend API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(chat.router)
    app.state.settings = cfg
    return app

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:create_app", factory=True, host="0.0.0.0", port=8000, reload=True)
