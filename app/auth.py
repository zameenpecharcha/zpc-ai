"""Verify member JWTs issued by auth_service."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import jwt

_PUBLIC_KEY = (Path(__file__).resolve().parents[1] / "config" / "public.pem").read_text(encoding="utf-8")


def decode_member_token(token: str) -> Optional[Dict[str, Any]]:
    raw = (token or "").strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    if not raw:
        return None
    try:
        payload = jwt.decode(
            raw,
            _PUBLIC_KEY,
            algorithms=["RS256"],
            audience="graphql-api",
            issuer="ZPC",
        )
    except jwt.PyJWTError:
        return None
    if str(payload.get("token_use") or "").strip().lower() == "refresh":
        return None
    return payload


def member_from_authorization(authorization: Optional[str]) -> Optional[Dict[str, str]]:
    payload = decode_member_token(authorization or "")
    if not payload:
        return None
    user_id = str(payload.get("sub") or payload.get("user_id") or "").strip()
    role = str(payload.get("role") or "").strip().upper()
    if not user_id:
        return None
    return {"user_id": user_id, "role": role}
