from __future__ import annotations

from types import SimpleNamespace

from kafka import TopicPartition

from app.adapters.kafka.client import kafka_client_kwargs
from app.adapters.kafka.consumer import PostEventConsumer, decode_event
from app.settings import Settings


class FakeConsumer:
    def __init__(self) -> None:
        self.commits = []
        self.seeks = []

    def commit(self, offsets) -> None:
        self.commits.append(offsets)

    def seek(self, topic_partition, offset) -> None:
        self.seeks.append((topic_partition, offset))


class FakeService:
    def __init__(self, fail_ids=()):
        self.fail_ids = set(fail_ids)
        self.handled = []

    def handles_event(self, event_type: str) -> bool:
        return event_type == "POST_CREATED"

    async def handle_post(self, post) -> None:
        if post.post_id in self.fail_ids:
            raise RuntimeError("notify failed")
        self.handled.append(post.post_id)


def _message(offset: int, post_id: str):
    return SimpleNamespace(
        offset=offset,
        topic="post-events",
        partition=0,
        value={
            "eventType": "POST_CREATED",
            "payload": {"id": post_id, "createdBy": "member-1", "title": "Need a flat", "content": "Kondapur 3bhk"},
        },
    )


def test_plaintext_kafka_kwargs():
    kwargs = kafka_client_kwargs(
        Settings(kafka_bootstrap_servers="localhost:9092", kafka_security_protocol="PLAINTEXT")
    )
    assert kwargs is not None
    assert kwargs["security_protocol"] == "PLAINTEXT"
    assert "sasl_plain_password" not in kwargs


def test_sasl_kafka_requires_password():
    assert (
        kafka_client_kwargs(Settings(kafka_security_protocol="SASL_SSL", kafka_sasl_password=None)) is None
    )


def test_decode_event_accepts_json_bytes():
    event = decode_event(b'{"eventType":"POST_CREATED"}')
    assert event == {"eventType": "POST_CREATED"}


def test_failed_post_is_not_skipped_by_a_later_commit():
    consumer = PostEventConsumer(Settings(store="memory"), FakeService(fail_ids={"post-1"}))
    fake = FakeConsumer()
    partition = TopicPartition("post-events", 0)
    ok = consumer._consume_records(
        fake,
        {partition: [_message(10, "post-1"), _message(11, "post-2")]},
    )
    assert ok is False
    assert fake.seeks == [(partition, 10)]
    assert fake.commits == []
    assert consumer._service.handled == []
