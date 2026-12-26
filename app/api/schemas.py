from __future__ import annotations

from pydantic import BaseModel


class PostIngestRequest(BaseModel):
    post_id: str
    author_id: str
    title: str = ""
    content: str = ""
    post_type: str = "DISCUSSION"
    visibility: str = "PUBLIC"
    status: str = "PUBLISHED"
    is_anonymous: bool = False
    is_auto_generated: bool = False
    location_label: str = ""
