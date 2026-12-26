from __future__ import annotations

from typing import Any, Dict, Optional, Protocol


class LlmClient(Protocol):
    def is_configured(self) -> bool:
        ...

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_payload: Dict[str, Any],
        timeout_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        ...
