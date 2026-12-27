"""zpc_ai.post_notification_history on the shared ZPC Neon database."""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.domain.enums import NotificationStatus, PostCategory
from app.domain.models import NotificationHistory, Recipient

_MIGRATION = Path(__file__).resolve().parents[3] / "migrations" / "create_zpc_ai_tables.sql"
_COLUMNS = (
    "post_id, user_id, post_title, post_message, category, city, locality, summary, "
    "email_subject, email_body, push_message, recipient_count, emails_sent, recipient_emails, "
    "recipients, status, reason, created_at"
)


def _row_to_record(row: Dict[str, Any]) -> NotificationHistory:
    recipients = row["recipients"]
    if isinstance(recipients, str):
        recipients = json.loads(recipients)
    return NotificationHistory(
        post_id=row["post_id"],
        user_id=row["user_id"],
        category=PostCategory(row["category"]),
        status=NotificationStatus(row["status"]),
        post_title=row["post_title"] or "",
        post_message=row["post_message"] or "",
        city=row["city"] or "",
        locality=row["locality"] or "",
        summary=row["summary"] or "",
        email_subject=row["email_subject"] or "",
        email_body=row["email_body"] or "",
        push_message=row["push_message"] or "",
        recipients=[Recipient(**item) for item in recipients or []],
        reason=row["reason"] or "",
        created_at=row["created_at"],
    )


class PostgresHistoryStore:
    def __init__(self, engine: Engine):
        self._engine = engine
        with self._engine.begin() as conn:
            for statement in _MIGRATION.read_text(encoding="utf-8").split(";"):
                if statement.strip():
                    conn.execute(text(statement))

    def claim(self, record: NotificationHistory) -> bool:
        with self._engine.begin() as conn:
            row = conn.execute(
                text(
                    f"""
                    INSERT INTO zpc_ai.post_notification_history ({_COLUMNS})
                    VALUES (:post_id, :user_id, :post_title, :post_message, :category, :city, :locality,
                            :summary, :email_subject, :email_body, :push_message, :recipient_count,
                            :emails_sent, :recipient_emails, CAST(:recipients AS jsonb), :status, :reason,
                            COALESCE(:created_at, NOW()))
                    ON CONFLICT (post_id) DO UPDATE SET
                        status = EXCLUDED.status,
                        reason = EXCLUDED.reason,
                        created_at = EXCLUDED.created_at
                    WHERE zpc_ai.post_notification_history.status IN ('NO_MATCH', 'FAILED')
                       OR (
                            zpc_ai.post_notification_history.status = 'PROCESSING'
                            AND zpc_ai.post_notification_history.created_at < NOW() - INTERVAL '10 minutes'
                       )
                    RETURNING post_id
                    """
                ),
                self._params(record),
            ).first()
        return row is not None

    def save(self, record: NotificationHistory) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    f"""
                    INSERT INTO zpc_ai.post_notification_history ({_COLUMNS})
                    VALUES (:post_id, :user_id, :post_title, :post_message, :category, :city, :locality,
                            :summary, :email_subject, :email_body, :push_message, :recipient_count,
                            :emails_sent, :recipient_emails, CAST(:recipients AS jsonb), :status, :reason,
                            COALESCE(:created_at, NOW()))
                    ON CONFLICT (post_id) DO UPDATE SET
                        category = EXCLUDED.category,
                        city = EXCLUDED.city,
                        locality = EXCLUDED.locality,
                        summary = EXCLUDED.summary,
                        email_subject = EXCLUDED.email_subject,
                        email_body = EXCLUDED.email_body,
                        push_message = EXCLUDED.push_message,
                        recipient_count = EXCLUDED.recipient_count,
                        emails_sent = EXCLUDED.emails_sent,
                        recipient_emails = EXCLUDED.recipient_emails,
                        recipients = EXCLUDED.recipients,
                        status = EXCLUDED.status,
                        reason = EXCLUDED.reason
                    """
                ),
                self._params(record),
            )

    def ping(self) -> bool:
        with self._engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True

    def get_by_post(self, post_id: str) -> Optional[NotificationHistory]:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(f"SELECT {_COLUMNS} FROM zpc_ai.post_notification_history WHERE post_id = :post_id"),
                {"post_id": post_id},
            ).mappings().first()
        return _row_to_record(dict(row)) if row else None

    def list_recent(self, limit: int = 50) -> List[NotificationHistory]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    f"SELECT {_COLUMNS} FROM zpc_ai.post_notification_history "
                    "ORDER BY created_at DESC LIMIT :limit"
                ),
                {"limit": max(1, min(limit, 500))},
            ).mappings().all()
        return [_row_to_record(dict(row)) for row in rows]

    def leads_on(self, day: date) -> Dict[str, int]:
        start = datetime.combine(day, time.min, tzinfo=timezone.utc)
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT item->>'user_id' AS user_id, COUNT(*) AS total
                    FROM zpc_ai.post_notification_history h,
                         jsonb_array_elements(h.recipients) AS item
                    WHERE h.created_at >= :start AND h.created_at < :end
                    GROUP BY 1
                    """
                ),
                {"start": start, "end": start + timedelta(days=1)},
            ).fetchall()
        return {row[0]: int(row[1]) for row in rows}

    @staticmethod
    def _params(record: NotificationHistory) -> Dict[str, Any]:
        return {
            "post_id": record.post_id,
            "user_id": record.user_id,
            "post_title": record.post_title,
            "post_message": record.post_message,
            "category": record.category.value,
            "city": record.city,
            "locality": record.locality,
            "summary": record.summary,
            "email_subject": record.email_subject,
            "email_body": record.email_body,
            "push_message": record.push_message,
            "recipient_count": record.recipient_count,
            "emails_sent": record.emails_sent,
            "recipient_emails": record.recipient_emails,
            "recipients": json.dumps([item.to_dict() for item in record.recipients], ensure_ascii=False),
            "status": record.status.value,
            "reason": record.reason,
            "created_at": record.created_at,
        }
