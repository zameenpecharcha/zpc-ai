"""OpenAI-compatible chat client shared by every AI use case."""
from __future__ import annotations

from typing import Any, Dict, Optional

import httpx

from app.ai.json_extract import extract_json_object


class OpenAiCompatibleClient:
    def __init__(
        self,
        *,
        api_key: Optional[str],
        base_url: str,
        model: str,
        timeout_seconds: float = 30.0,
        client: Optional[httpx.AsyncClient] = None,
    ):
        self._api_key = (api_key or "").strip()
        self._base_url = (base_url or "").rstrip("/")
        self._model = model
        self._timeout = timeout_seconds
        self._client = client

    def is_configured(self) -> bool:
        return bool(self._api_key and self._base_url and self._model)

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_payload: Dict[str, Any],
        timeout_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("LLM is not configured")
        body = {
            "model": self._model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": __import__("json").dumps(user_payload, ensure_ascii=False)},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        timeout = timeout_seconds or self._timeout
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient()
        try:
            response = await client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=body,
                timeout=timeout,
            )
        except httpx.TimeoutException as exc:
            raise RuntimeError("LLM request timed out") from exc
        finally:
            if owns_client:
                await client.aclose()
        if response.status_code >= 400:
            raise RuntimeError(f"LLM request failed with status {response.status_code}")
        payload = response.json()
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Unexpected LLM response shape") from exc
        return extract_json_object(content)
