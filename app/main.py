"""ZPC AI service. Post notification is the first registered use case."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.adapters.kafka.consumer import PostEventConsumer
from app.api.routes import router
from app.container import build_container
from app.settings import load_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("zpc.ai")
_LOCAL_ENVS = {"local", "dev", "development", "test"}


def _reject_default_tokens(settings) -> None:
    if (settings.env or "").lower() in _LOCAL_ENVS:
        return
    if settings.admin_token in {"", "change-me"} or settings.internal_service_token in {"", "change-me"}:
        raise RuntimeError("Set ZPC_AI_ADMIN_TOKEN and INTERNAL_SERVICE_TOKEN before starting outside local/dev")


@asynccontextmanager
async def lifespan(app: FastAPI):
    container = build_container()
    _reject_default_tokens(container.settings)
    app.state.container = container
    consumer = PostEventConsumer(container.settings, container.service)
    consumer.start()
    app.state.consumer = consumer
    logger.info("zpc-ai started")
    yield
    consumer.stop()


settings = load_settings()
app = FastAPI(
    title="ZPC AI",
    version="1.0.0",
    description=(
        "Reads member posts, finds SELL / BUY / RENT / INVEST posts, and emails nearby agents and builders."
    ),
    lifespan=lifespan,
)
app.include_router(router, prefix="/api/v1")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "healthy", "service": "zpc-ai"}


@app.get("/")
def root():
    return {
        "service": "ZPC AI",
        "use_cases": ["post_notification"],
        "health": "/health",
        "ingest": "POST /api/v1/internal/posts",
        "history": "GET /api/v1/admin/post-notifications",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.port, reload=False)
