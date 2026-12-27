"""Post → AI category → nearby agents and builders → one mail draft → one history row."""
from __future__ import annotations

import logging
from datetime import timedelta, timezone
from typing import Optional, Protocol, Tuple

from app.adapters.smtp import mask_email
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
            logger.info("Post %s ignored: matching is disabled", post.post_id)
            return None
        post = self._from_store(post)
        logger.info(
            "Processing post %s author=%s title=%s",
            post.post_id,
            post.author_id,
            (post.title or "")[:80],
        )
        existing = self.store.get_by_post(post.post_id)
        if existing and existing.status == NotificationStatus.NOTIFIED:
            logger.info(
                "Post %s already notified: recipients=%s emails_sent=%s. Mail is not sent again.",
                post.post_id,
                existing.recipient_count,
                existing.emails_sent,
            )
            return existing
        if existing and existing.status == NotificationStatus.PROCESSING and self._processing_is_fresh(existing):
            logger.info(
                "Post %s already processing: recipients=%s emails_sent=%s. Waiting for the first run to finish.",
                post.post_id,
                existing.recipient_count,
                existing.emails_sent,
            )
            return existing
        skip = self._skip_reason(post)
        if skip:
            logger.info("Post %s skipped: %s", post.post_id, skip)
            return None

        reading = await self.analyzer.analyze(post)
        if reading.category is None:
            logger.info("Post %s ignored: not a SELL/BUY/RENT/INVEST post", post.post_id)
            return None

        city, locality, pin = self._locate(reading, post)
        place = locality if not city or city.lower() in locality.lower() else f"{locality}, {city}"
        logger.info(
            "Post %s classified as %s in %s source=%s",
            post.post_id,
            reading.category.value,
            place or city or "(unknown place)",
            reading.source,
        )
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
            claimed_existing = self.store.get_by_post(post.post_id)
            logger.info("Post %s is already being processed", post.post_id)
            return claimed_existing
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
            logger.exception("Post %s notification failed", post.post_id)
            raise

    def _notify(self, record, reading, post, city, locality, pin, place, draft) -> NotificationHistory:
        if not city and pin is None:
            record.status = NotificationStatus.NO_MATCH
            record.reason = "no city or locality found in the post"
            self.store.save(record)
            logger.info("Post %s no match: %s", post.post_id, record.reason)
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
            logger.info("Post %s no match: %s", post.post_id, record.reason)
            return record

        logger.info(
            "Post %s matched %s agents/builders near %s",
            post.post_id,
            len(matches),
            place or city,
        )
        for pro, distance in matches:
            can_mail = bool(
                pro.email
                and (pro.email_verified or not self.settings.verified_email_only)
                and not pro.email.endswith("@mobile.zpc.local")
                and not pro.email.endswith("@users.zpc.local")
            )
            logger.info(
                "Match post=%s role=%s user=%s city=%s km=%s email=%s verified=%s mail=%s",
                post.post_id,
                pro.role.value,
                pro.user_id,
                pro.city or "-",
                distance if distance is not None else "-",
                mask_email(pro.email) if pro.email else "(none)",
                pro.email_verified,
                "yes" if can_mail else "no",
            )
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
            elif not pro.email:
                logger.info("Mail skipped for %s %s: no email on the account", pro.role.value, pro.user_id)
            elif self.settings.verified_email_only and not pro.email_verified:
                logger.info("Mail skipped for %s %s: email is not verified", pro.role.value, pro.user_id)
            else:
                recipient.email_sent = self._safe(
                    lambda email=pro.email: self.notifier.send_email(
                        to_email=email, subject=draft.subject, text=draft.text, html=draft.html
                    )
                )
                if recipient.email_sent:
                    logger.info("Mail delivered for %s %s", pro.role.value, pro.user_id)
                else:
                    logger.error("Mail failed for %s %s. See the SMTP error above.", pro.role.value, pro.user_id)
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
                if recipient.push_sent:
                    logger.info("In-app notify sent for %s %s", pro.role.value, pro.user_id)
                else:
                    logger.error("In-app notify failed for %s %s", pro.role.value, pro.user_id)
            record.recipients.append(recipient)
            self.store.save(record)
        record.status = NotificationStatus.NOTIFIED
        self.store.save(record)
        push_sent = sum(1 for item in record.recipients if item.push_sent)
        logger.info(
            "Post %s finished status=%s recipients=%s emails_sent=%s push_sent=%s",
            post.post_id,
            record.status.value,
            record.recipient_count,
            record.emails_sent,
            push_sent,
        )
        if record.recipient_count and record.emails_sent == 0:
            logger.error(
                "Post %s matched %s people but sent 0 emails. Check MAIL_ENABLED, SMTP login, and verified recipient emails.",
                post.post_id,
                record.recipient_count,
            )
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

    def _processing_is_fresh(self, record: NotificationHistory) -> bool:
        created = record.created_at
        if created is None:
            return True
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        now = self.clock.now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        return (now - created) < timedelta(minutes=10)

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
