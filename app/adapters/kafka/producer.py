from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from app.settings import Settings

logger = logging.getLogger("zpc.ai.kafka")


class KafkaPushNotifier:
    """Publishes a push/in-app notification event to user-events. Email is not handled here."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._producer = None

    def _get_producer(self):
        if self._producer is not None:
            return self._producer
        try:
            from kafka import KafkaProducer
        except ImportError:
            logger.warning("kafka-python is not installed")
            return None
        try:
            self._producer = KafkaProducer(
                bootstrap_servers=[
                    item.strip() for item in self._settings.kafka_bootstrap_servers.split(",") if item.strip()
                ],
                value_serializer=lambda value: json.dumps(value).encode("utf-8"),
                key_serializer=lambda key: key.encode("utf-8") if key else None,
                security_protocol=self._settings.kafka_security_protocol,
                client_id="zpc-ai",
            )
        except Exception:
            logger.exception("Kafka producer failed to start")
            self._producer = None
        return self._producer

    def send_email(self, *, to_email: str, subject: str, text: str, html: Optional[str] = None) -> bool:
        return False

    def send_push(self, *, user_id: str, title: str, message: str, post_id: str, category: str) -> bool:
        producer = self._get_producer()
        if not producer:
            return False
        event = {
            "eventId": str(uuid.uuid4()),
            "eventType": "POST_LEAD",
            "eventVersion": "1.0",
            "occurredAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": "zpc-ai",
            "payload": {
                "targetUserId": user_id,
                "title": title,
                "message": message,
                "postId": post_id,
                "category": category,
                "notificationType": "POST_LEAD",
            },
        }
        try:
            producer.send(self._settings.kafka_user_events_topic, key=user_id, value=event).get(timeout=10)
            return True
        except Exception:
            logger.exception("Push event publish failed for %s", user_id)
            return False
