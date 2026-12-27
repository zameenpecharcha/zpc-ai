"""Consume post-events after the post is already saved. Failures stay inside zpc-ai."""
from __future__ import annotations

import asyncio
import json
import logging
import threading
from typing import Optional

from app.adapters.kafka.client import kafka_client_kwargs
from app.adapters.kafka.mapper import post_from_event
from app.settings import Settings
from app.usecases.post_notification.service import PostNotificationService

logger = logging.getLogger("zpc.ai.kafka")


def decode_event(raw) -> Optional[dict]:
    if raw is None:
        return None
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8")
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Skipping Kafka message that is not JSON")
            return None
        return data if isinstance(data, dict) else None
    return None


class PostEventConsumer:
    def __init__(self, settings: Settings, service: PostNotificationService):
        self._settings = settings
        self._service = service
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._consumer = None
        self._started = False

    @property
    def alive(self) -> bool:
        if not self._settings.kafka_enabled:
            return True
        return bool(self._thread and self._thread.is_alive() and self._started)

    def start(self) -> None:
        if not self._settings.kafka_enabled:
            logger.info("Kafka consumer disabled")
            return
        self._thread = threading.Thread(target=self._run, name="zpc-ai-post-consumer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        consumer = self._consumer
        if consumer is not None:
            try:
                consumer.close()
            except Exception:
                logger.exception("Kafka consumer failed to close")

    def _run(self) -> None:
        try:
            from kafka import KafkaConsumer
        except ImportError:
            logger.error("kafka-python is not installed; consumer not started")
            return
        client_kwargs = kafka_client_kwargs(self._settings)
        if not client_kwargs:
            logger.error("Kafka consumer failed to start: missing bootstrap/SASL config")
            return
        try:
            consumer = KafkaConsumer(
                self._settings.kafka_post_events_topic,
                **client_kwargs,
                group_id=self._settings.kafka_group_id,
                enable_auto_commit=False,
                auto_offset_reset="earliest",
                value_deserializer=lambda raw: raw,
                client_id="zpc-ai-post-consumer",
            )
            self._consumer = consumer
            self._started = True
        except Exception:
            logger.exception("Kafka consumer failed to start")
            return
        logger.info("Listening for post events on %s", self._settings.kafka_post_events_topic)
        while not self._stop.is_set():
            try:
                records = consumer.poll(timeout_ms=1000)
            except Exception:
                if self._stop.is_set():
                    return
                logger.exception("Kafka poll failed")
                continue
            if not self._consume_records(consumer, records):
                continue
        self._started = False

    def _consume_records(self, consumer, records) -> bool:
        from kafka import OffsetAndMetadata, TopicPartition

        for topic_partition, batch in records.items():
            for message in batch:
                event = decode_event(message.value)
                if event is None:
                    self._commit(consumer, topic_partition, message.offset, OffsetAndMetadata, TopicPartition)
                    continue
                if self._handle(event):
                    self._commit(consumer, topic_partition, message.offset, OffsetAndMetadata, TopicPartition)
                    continue
                try:
                    consumer.seek(topic_partition, message.offset)
                except Exception:
                    logger.exception("Kafka seek failed after a notification error")
                return False
        return True

    @staticmethod
    def _commit(consumer, topic_partition, offset, offset_and_metadata, topic_partition_cls) -> None:
        try:
            partition = topic_partition
            if not isinstance(topic_partition, topic_partition_cls):
                partition = topic_partition_cls(topic_partition.topic, topic_partition.partition)
            consumer.commit({partition: offset_and_metadata(offset + 1, "")})
        except Exception:
            logger.exception("Kafka commit failed")

    def _handle(self, event: dict) -> bool:
        event_type = str((event or {}).get("eventType") or "").upper()
        if not self._service.handles_event(event_type):
            return True
        post = post_from_event(event or {})
        if not post:
            logger.warning("Skipping post event with missing id or author")
            return True
        logger.info("Kafka %s received post_id=%s author=%s", event_type, post.post_id, post.author_id)
        try:
            asyncio.run(self._service.handle_post(post))
            return True
        except Exception:
            logger.exception("Notification failed for post %s; the post itself is unaffected", post.post_id)
            return False
