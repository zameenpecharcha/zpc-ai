"""In-memory history and directory for tests and local runs."""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Dict, Iterable, List, Optional, Set

from app.domain.enums import NotificationStatus
from app.domain.models import NotificationHistory, PostSnapshot, Professional


class MemoryHistoryStore:
    def __init__(self) -> None:
        self.records: Dict[str, NotificationHistory] = {}

    def save(self, record: NotificationHistory) -> None:
        self.records[record.post_id] = record

    def claim(self, record: NotificationHistory) -> bool:
        existing = self.records.get(record.post_id)
        if existing and existing.status in {NotificationStatus.NOTIFIED, NotificationStatus.PROCESSING}:
            return False
        self.records[record.post_id] = record
        return True

    def get_by_post(self, post_id: str) -> Optional[NotificationHistory]:
        return self.records.get(post_id)

    def list_recent(self, limit: int = 50) -> List[NotificationHistory]:
        items = sorted(
            self.records.values(),
            key=lambda item: item.created_at.timestamp() if item.created_at else 0,
            reverse=True,
        )
        return items[:limit]

    def leads_on(self, day: date) -> Dict[str, int]:
        counts: Counter = Counter()
        for record in self.records.values():
            if record.created_at and record.created_at.date() == day:
                counts.update(item.user_id for item in record.recipients)
        return dict(counts)


class MemoryDirectory:
    def __init__(self, professionals: Iterable[Professional] = (), auto_post_ids: Iterable[str] = ()):
        self.professionals: List[Professional] = list(professionals)
        self.auto_post_ids: Set[str] = set(auto_post_ids)

    def list_professionals(self) -> List[Professional]:
        return list(self.professionals)

    def is_auto_generated(self, post_id: str) -> bool:
        return post_id in self.auto_post_ids

    def post_record(self, post_id: str) -> Optional[PostSnapshot]:
        return None
