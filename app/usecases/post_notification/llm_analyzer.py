from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional

from app.domain.enums import PostCategory
from app.domain.models import PostReading, PostSnapshot
from app.ports.llm import LlmClient
from app.usecases.post_notification.analyzer import HeuristicPostAnalyzer
from app.usecases.post_notification.privacy import scrub_contact_details

logger = logging.getLogger("zpc.ai.analyzer")
_PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "post_category.txt"


def _clean(value: Any) -> Optional[str]:
    text = str(value).strip() if value is not None else ""
    return text if text and text.lower() != "null" else None


def reading_from_llm(data: Dict[str, Any], fallback: PostReading) -> PostReading:
    raw = (_clean(data.get("category")) or "").upper()
    if raw in {"", "NONE", "NULL"}:
        return PostReading(category=None, source="llm")
    if raw not in PostCategory.__members__:
        return fallback
    category = PostCategory(raw)
    try:
        bhk = int(data["bhk"]) if _clean(data.get("bhk")) else None
    except (TypeError, ValueError):
        bhk = None
    return PostReading(
        category=category,
        place_name=_clean(data.get("place_name")) or fallback.place_name,
        city=_clean(data.get("city")) or fallback.city,
        bhk=bhk or fallback.bhk,
        budget_label=_clean(data.get("budget_label")) or fallback.budget_label,
        summary=scrub_contact_details(_clean(data.get("summary")) or fallback.summary),
        source="llm",
    )


class LlmPostAnalyzer:
    def __init__(self, client: LlmClient, fallback: HeuristicPostAnalyzer):
        self._client = client
        self._fallback = fallback
        self._prompt = _PROMPT_PATH.read_text(encoding="utf-8").strip()

    async def analyze(self, post: PostSnapshot) -> PostReading:
        fallback = await self._fallback.analyze(post)
        if not self._client.is_configured():
            return fallback
        try:
            data = await self._client.complete_json(
                system_prompt=self._prompt,
                user_payload={
                    "title": post.title,
                    "content": post.content,
                    "post_type": post.post_type,
                    "location": post.location_label,
                },
            )
        except Exception:
            logger.exception("LLM reading failed for post %s; using rules", post.post_id)
            return fallback
        return reading_from_llm(data, fallback)
