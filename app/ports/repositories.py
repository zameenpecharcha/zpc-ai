from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional, Protocol

from app.domain.models import NotificationHistory, PostSnapshot, Professional


class HistoryStore(Protocol):
    def save(self, record: NotificationHistory) -> None:
        ...

    def claim(self, record: NotificationHistory) -> bool:
        """Reserve this post for processing. False when it is already notified or in flight."""
        ...

    def get_by_post(self, post_id: str) -> Optional[NotificationHistory]:
        ...

    def list_recent(self, limit: int = 50) -> List[NotificationHistory]:
        ...

    def leads_on(self, day: date) -> Dict[str, int]:
        """How many posts each professional was notified about on this day."""
        ...


class ProfessionalDirectory(Protocol):
    def list_professionals(self) -> List[Professional]:
        ...

    def is_auto_generated(self, post_id: str) -> bool:
        ...

    def post_record(self, post_id: str) -> Optional[PostSnapshot]:
        ...

    def author_role(self, user_id: str) -> str:
        ...
