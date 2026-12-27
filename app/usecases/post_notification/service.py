"""Post → AI category → nearby agents and builders → one mail draft → one history row."""
from __future__ import annotations

import logging
from typing import Optional, Protocol, Tuple

from app.core.clock import Clock
from app.core.geo import GeoPoint
from app.domain.enums import NotificationStatus
from app.domain.models import NotificationHistory, PostReading, PostSnapshot, Recipient
from app.ports.geocoder import Geocoder
from app.ports.notifier import Notifier
from app.ports.repositories import HistoryStore, ProfessionalDirectory
from app.settings import Settings
from app.usecases.post_notification.drafter import draft_email
from app.usecases.post_notification.recipients import select_recipients

logger = logging.getLogger("zpc.ai.post_notification")


class PostAnalyzer(Protocol):
    async def analyze(self, post: PostSnapshot) -> PostReading:
        ...


class PostNotificationService:
    name = "post_notification"

    def __init__(
        self,
        *,
        store: HistoryStore,
        directory: ProfessionalDirectory,
        analyzer: PostAnalyzer,
        geocoder: Geocoder,
        notifier: Notifier,
        clock: Clock,
        settings: Settings,
    ):
        self.store = store
        self.directory = directory
        self.analyzer = analyzer
        self.geocoder = geocoder
        self.notifier = notifier
        self.clock = clock
        self.settings = settings

    def handles_event(self, event_type: str) -> bool:
        return (event_type or "").upper() in {"POST_CREATED", "POST_PUBLISHED", "POST_UPDATED"}

    async def handle_post(self, post: PostSnapshot) -> Optional[NotificationHistory]:
        """Returns the saved history row, or None when the post is skipped or not SELL/BUY/RENT/INVEST."""
        if not self.settings.matching_enabled:
            return None
        post = self._from_store(post)
        existing = self.store.get_by_post(post.post_id)
        if existing and existing.status == NotificationStatus.NOTIFIED:
            return existing
        skip = self._skip_reason(post)
        if skip:
            logger.info("post %s skipped: %s", post.post_id, skip)
            return None

        reading = await self.analyzer.analyze(post)
        if reading.category is None:
            return None

        city, locality, pin = self._locate(reading, post)
        place = locality if not city or city.lower() in locality.lower() else f"{locality}, {city}"
        draft = draft_email(reading, post, place or city)
        record = NotificationHistory(
            post_id=post.post_id,
            user_id=post.author_id,
            category=reading.category,
            status=NotificationStatus.PROCESSING,
            post_title=post.title,
            post_message=post.content,
            city=city,
            locality=locality,
            summary=reading.summary,
            email_subject=draft.subject,
            email_body=draft.text,
            push_message=draft.push_message,
            created_at=self.clock.now(),
        )
        if not self.store.claim(record):
            return self.store.get_by_post(post.post_id)
        claimed = self.store.get_by_post(post.post_id)
        if claimed and claimed.recipients:
            record.recipients = list(claimed.recipients)
        elif existing and existing.recipients:
            record.recipients = list(existing.recipients)
        try:
            return self._notify(record, reading, post, city, locality, pin, place, draft)
        except Exception:
            record.status = NotificationStatus.FAILED
            record.reason = "notification failed"
            self.store.save(record)
            raise

    def _notify(self, record, reading, post, city, locality, pin, place, draft) -> NotificationHistory:
        if not city and pin is None:
            record.status = NotificationStatus.NO_MATCH
            record.reason = "no city or locality found in the post"
            self.store.save(record)
            return record

        matches = select_recipients(
            self.directory.list_professionals(),
            author_id=post.author_id,
            city=city,
            pin=pin,
            radius_km=self.settings.match_radius_km,
            max_recipients=self.settings.max_recipients,
            leads_today=self.store.leads_on(self.clock.now().date()),
            daily_limit=self.settings.daily_lead_limit,
        )
        previous = {item.user_id: item for item in record.recipients}
        kept = [item for item in record.recipients if item.email_sent or item.push_sent]
        done = {item.user_id for item in kept}
        if not matches and not kept:
            record.status = NotificationStatus.NO_MATCH
            record.reason = f"no agents or builders found near {place or city}"
            self.store.save(record)
            return record

        title = f"New {reading.category.value.lower()} post in {place or city}"
        record.recipients = list(kept)
        for pro, distance in matches:
            if pro.user_id in done:
                continue
            prior = previous.get(pro.user_id)
            recipient = Recipient(
                user_id=pro.user_id,
                role=pro.role.value,
                name=pro.name,
                email=pro.email,
                distance_km=distance,
            )
            if prior and prior.email_sent:
                recipient.email_sent = True
            elif pro.email and (pro.email_verified or not self.settings.verified_email_only):
                recipient.email_sent = self._safe(
                    lambda email=pro.email: self.notifier.send_email(
                        to_email=email, subject=draft.subject, text=draft.text, html=draft.html
                    )
                )
            if prior and prior.push_sent:
                recipient.push_sent = True
            else:
                recipient.push_sent = self._safe(
                    lambda user_id=pro.user_id: self.notifier.send_push(
                        user_id=user_id,
                        title=title,
                        message=draft.push_message,
                        post_id=post.post_id,
                        category=reading.category.value,
                    )
                )
            record.recipients.append(recipient)
            self.store.save(record)
        record.status = NotificationStatus.NOTIFIED
        self.store.save(record)
        return record

    def _from_store(self, post: PostSnapshot) -> PostSnapshot:
        stored = self.directory.post_record(post.post_id)
        if not stored:
            return post
        return PostSnapshot(
            post_id=post.post_id,
            author_id=stored.author_id or post.author_id,
            title=post.title or stored.title,
            content=post.content or stored.content,
            post_type=stored.post_type or post.post_type,
            visibility=stored.visibility,
            status=stored.status,
            is_anonymous=stored.is_anonymous,
            is_auto_generated=stored.is_auto_generated or post.is_auto_generated,
            location_label=post.location_label,
            author_role=stored.author_role or post.author_role,
        )

    def _skip_reason(self, post: PostSnapshot) -> Optional[str]:
        status = (post.status or "").upper()
        if status in {"DELETED", "ARCHIVED"}:
            return "deleted"
        if status not in {"PUBLISHED", "ACTIVE"}:
            return "not published"
        if (post.visibility or "").upper() != "PUBLIC":
            return "not public"
        if post.is_anonymous:
            return "anonymous"
        if post.is_auto_generated or self.directory.is_auto_generated(post.post_id):
            return "auto-generated"
        role = (self.directory.author_role(post.author_id) or post.author_role or "").upper()
        if not role:
            return "unknown author"
        if role != "USER":
            return "author is not a member"
        return None

    def _locate(self, reading: PostReading, post: PostSnapshot) -> Tuple[str, str, Optional[GeoPoint]]:
        city = reading.city or ""
        for place in (reading.place_name, post.location_label):
            if not place:
                continue
            try:
                result = self.geocoder.geocode(place, reading.city)
            except Exception:
                logger.exception("geocode failed for post %s", post.post_id)
                continue
            if result.resolved:
                return result.resolved.city, result.resolved.locality, result.resolved.point
        return city, reading.place_name or city, None

    @staticmethod
    def _safe(send) -> bool:
        try:
            return bool(send())
        except Exception:
            logger.exception("notification send failed")
            return False
