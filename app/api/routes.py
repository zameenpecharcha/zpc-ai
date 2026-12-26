from __future__ import annotations

import hmac
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query, Request

from app.api.schemas import PostIngestRequest
from app.domain.models import PostSnapshot

router = APIRouter()


def _container(request: Request):
    return request.app.state.container


def _require(token: Optional[str], expected: str, label: str) -> None:
    given = (token or "").encode("utf-8")
    want = (expected or "").encode("utf-8")
    if not given or not want or len(given) != len(want) or not hmac.compare_digest(given, want):
        raise HTTPException(status_code=403, detail=f"{label} token required")


@router.post("/internal/posts")
async def ingest_post(body: PostIngestRequest, request: Request, x_internal_token: Optional[str] = Header(default=None)):
    container = _container(request)
    _require(x_internal_token, container.settings.internal_service_token, "Internal")
    record = await container.service.handle_post(PostSnapshot(**body.model_dump()))
    if record is None:
        return {"post_id": body.post_id, "status": "SKIPPED"}
    return record.to_dict()


@router.get("/admin/post-notifications")
def list_history(
    request: Request,
    limit: int = Query(default=50, ge=1, le=500),
    x_admin_token: Optional[str] = Header(default=None),
):
    container = _container(request)
    _require(x_admin_token, container.settings.admin_token, "Admin")
    return [item.to_dict() for item in container.store.list_recent(limit)]


@router.get("/admin/post-notifications/{post_id}")
def get_history(post_id: str, request: Request, x_admin_token: Optional[str] = Header(default=None)):
    container = _container(request)
    _require(x_admin_token, container.settings.admin_token, "Admin")
    record = container.store.get_by_post(post_id)
    if not record:
        raise HTTPException(status_code=404, detail="No notification history for this post")
    return record.to_dict()
