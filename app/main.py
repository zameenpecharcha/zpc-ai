"""ZPC AI service. Post notification is the first registered use case."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware

from app.adapters.kafka.consumer import PostEventConsumer
from app.api.routes import router
from app.container import build_container
from app.settings import load_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("zpc.ai")


@asynccontextmanager
async def lifespan(app: FastAPI):
    container = build_container()
    app.state.container = container
    consumer = PostEventConsumer(container.settings, container.service)
    consumer.start()
    app.state.consumer = consumer
    settings = container.settings
    logger.info(
        "zpc-ai started env=%s store=%s matching=%s mail_enabled=%s smtp_configured=%s kafka_enabled=%s llm=%s",
        settings.env,
        settings.store,
        settings.matching_enabled,
        settings.mail_enabled,
        settings.smtp_configured,
        settings.kafka_enabled,
        settings.llm_configured,
    )
    if settings.mail_enabled and not settings.smtp_configured:
        logger.error("MAIL_ENABLED is true but SMTP is incomplete. Mail will not be sent.")
    if not settings.mail_enabled:
        logger.warning("MAIL_ENABLED is false. Agent and builder lead mail is off.")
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
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health(request: Request):
    container = getattr(request.app.state, "container", None)
    consumer = getattr(request.app.state, "consumer", None)
    checks = {"store": False, "kafka": True}
    if container is not None:
        ping = getattr(container.store, "ping", None)
        try:
            checks["store"] = bool(ping()) if callable(ping) else True
        except Exception:
            logger.exception("Health check could not reach the store")
            checks["store"] = False
        if container.settings.kafka_enabled:
            checks["kafka"] = bool(consumer and consumer.alive)
    healthy = all(checks.values())
    payload = {"status": "healthy" if healthy else "unhealthy", "service": "zpc-ai", "checks": checks}
    return JSONResponse(payload, status_code=200 if healthy else 503)


@app.get("/")
def root():
    return {
        "service": "ZPC AI",
        "use_cases": ["post_notification"],
        "health": "/health",
        "ingest": "POST /api/v1/internal/posts",
        "member_ingest": "POST /api/v1/posts",
        "history": "GET /api/v1/admin/post-notifications",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.port, reload=False)
