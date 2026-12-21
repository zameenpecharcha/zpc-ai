"""Consume post-events after the post is already saved. Failures stay inside zpc-ai."""
from __future__ import annotations

import asyncio
import json
import logging
import threading
from typing import Optional

from app.adapters.kafka.mapper import post_from_event
from app.settings import Settings
from app.usecases.post_notification.service import PostNotificationService

logger = logging.getLogger("zpc.ai.kafka")


class PostEventConsumer:
    def __init__(self, settings: Settings, service: PostNotificationService):
        self._settings = settings
        self._service = service
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    def start(self) -> None:
        if not self._settings.kafka_enabled:
            logger.info("Kafka consumer disabled")
            return
        self._thread = threading.Thread(target=self._run, name="zpc-ai-post-consumer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        try:
            from kafka import KafkaConsumer
        except ImportError:
            logger.error("kafka-python is not installed; consumer not started")
            return
        try:
            consumer = KafkaConsumer(
                self._settings.kafka_post_events_topic,
                bootstrap_servers=[
                    item.strip() for item in self._settings.kafka_bootstrap_servers.split(",") if item.strip()
                ],
                group_id=self._settings.kafka_group_id,
                security_protocol=self._settings.kafka_security_protocol,
                enable_auto_commit=True,
                auto_offset_reset="latest",
                value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
            )
        except Exception:
            logger.exception("Kafka consumer failed to start")
            return
        logger.info("Listening for post events on %s", self._settings.kafka_post_events_topic)
        while not self._stop.is_set():
            records = consumer.poll(timeout_ms=1000)
            for batch in records.values():
                for message in batch:
                    self._handle(message.value)

    def _handle(self, event: dict) -> None:
        event_type = str((event or {}).get("eventType") or "").upper()
        if not self._service.handles_event(event_type):
            return
        post = post_from_event(event or {})
        if not post:
            logger.warning("Skipping post event with missing id or author")
            return
        try:
            asyncio.run(self._service.handle_post(post))
        except Exception:
            logger.exception("Notification failed for post %s; the post itself is unaffected", post.post_id)
