from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.geo import GeoPoint
from app.domain.enums import NotificationStatus, PostCategory, ProfessionalRole


@dataclass
class PostSnapshot:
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
    author_role: str = ""

    @property
    def text(self) -> str:
        return f"{self.title or ''}\n{self.content or ''}".strip()


@dataclass
class PostReading:
    """What the AI understood. category is None when the post is not SELL/BUY/RENT/INVEST."""

    category: Optional[PostCategory] = None
    place_name: Optional[str] = None
    city: Optional[str] = None
    bhk: Optional[int] = None
    budget_label: Optional[str] = None
    summary: str = ""
    source: str = "heuristic"


@dataclass
class Professional:
    user_id: str
    role: ProfessionalRole
    name: str
    email: str = ""
    email_verified: bool = False
    city: str = ""
    location: Optional[GeoPoint] = None


@dataclass
class Recipient:
    user_id: str
    role: str
    name: str
    email: str
    distance_km: Optional[float] = None
    email_sent: bool = False
    push_sent: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EmailDraft:
    subject: str
    text: str
    html: str
    push_message: str


@dataclass
class NotificationHistory:
    post_id: str
    user_id: str
    category: PostCategory
    status: NotificationStatus
    post_title: str = ""
    post_message: str = ""
    city: str = ""
    locality: str = ""
    summary: str = ""
    email_subject: str = ""
    email_body: str = ""
    push_message: str = ""
    recipients: List[Recipient] = field(default_factory=list)
    reason: str = ""
    created_at: Optional[datetime] = None

    @property
    def recipient_count(self) -> int:
        return len(self.recipients)

    @property
    def emails_sent(self) -> int:
        return sum(1 for item in self.recipients if item.email_sent)

    @property
    def recipient_emails(self) -> List[str]:
        return [item.email for item in self.recipients if item.email]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "post_id": self.post_id,
            "user_id": self.user_id,
            "post_title": self.post_title,
            "post_message": self.post_message,
            "category": self.category.value,
            "city": self.city,
            "locality": self.locality,
            "summary": self.summary,
            "email_subject": self.email_subject,
            "email_body": self.email_body,
            "push_message": self.push_message,
            "recipient_count": self.recipient_count,
            "emails_sent": self.emails_sent,
            "recipient_emails": self.recipient_emails,
            "recipients": [item.to_dict() for item in self.recipients],
            "status": self.status.value,
            "reason": self.reason,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
