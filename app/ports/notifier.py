from __future__ import annotations

from typing import Optional, Protocol


class Notifier(Protocol):
    def send_email(self, *, to_email: str, subject: str, text: str, html: Optional[str] = None) -> bool:
        ...

    def send_push(self, *, user_id: str, title: str, message: str, post_id: str, category: str) -> bool:
        ...
