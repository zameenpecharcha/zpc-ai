"""Strip contact details from anything agents and builders receive."""
from __future__ import annotations

import re

_PHONE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)|\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b")
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_FLAT = re.compile(
    r"\b(?:flat|flt|apartment|apt|unit|door|house)\s*(?:no\.?|number|#)\s*[A-Z]?\s*-?\s*\d{1,5}[A-Z]?\b",
    re.IGNORECASE,
)
_FLAT_CODE = re.compile(r"\b[A-Z]-\d{3,4}\b")


def scrub_contact_details(text: str) -> str:
    cleaned = text or ""
    for pattern in (_PHONE, _EMAIL, _FLAT, _FLAT_CODE):
        cleaned = pattern.sub("[hidden]", cleaned)
    return re.sub(r"[ \t]+", " ", cleaned).strip()


def contains_contact_details(text: str) -> bool:
    value = text or ""
    return any(pattern.search(value) for pattern in (_PHONE, _EMAIL, _FLAT, _FLAT_CODE))
