from __future__ import annotations

import asyncio

from app.adapters.geo.gazetteer import GazetteerGeocoder
from app.adapters.kafka.mapper import post_from_event
from app.domain.enums import NotificationStatus
from app.domain.models import PostSnapshot
from app.usecases.post_notification.llm_analyzer import reading_from_llm
from app.usecases.post_notification.privacy import scrub_contact_details
from tests.conftest import post


def run(coro):
    return asyncio.run(coro)


def test_geocode_accepts_locality_and_city_together():
    geo = GazetteerGeocoder()
    result = geo.geocode("Kondapur, Hyderabad", "Hyderabad")
    assert result.resolved is not None
    assert result.resolved.locality == "Kondapur"
    assert result.resolved.city == "Hyderabad"


def test_geocode_accepts_bangalore_alias():
    geo = GazetteerGeocoder()
    result = geo.geocode("Whitefield", "Bangalore")
    assert result.resolved is not None
    assert result.resolved.city == "Bengaluru"


def test_kafka_mapper_does_not_invent_public_published():
    snapshot = post_from_event(
        {
            "eventType": "POST_CREATED",
            "payload": {
                "id": "p1",
                "createdBy": "u1",
                "title": "Need a flat",
                "content": "Kondapur 3bhk",
            },
        }
    )
    assert snapshot is not None
    assert snapshot.visibility == ""
    assert snapshot.status == ""


def test_private_db_post_is_not_notified_even_if_event_says_public(service, directory, notifier):
    directory.post_record = lambda post_id: PostSnapshot(
        post_id=post_id,
        author_id="member-1",
        title="Need a flat",
        content="Kondapur m 3bhk chahiye",
        visibility="PRIVATE",
        status="PUBLISHED",
    )
    assert run(service.handle_post(post(visibility="PUBLIC"))) is None
    assert not notifier.emails


def test_missing_visibility_is_skipped(service, store, notifier):
    assert run(service.handle_post(post(visibility=""))) is None
    assert not store.records
    assert not notifier.emails


def test_llm_place_label_still_notifies(service, store):
    geo = GazetteerGeocoder()
    located = geo.geocode("Kondapur, Hyderabad", "Hyderabad")
    record = run(service.handle_post(post(location_label="Kondapur, Hyderabad")))
    assert located.resolved is not None
    assert record.status == NotificationStatus.NOTIFIED
    assert record.locality == "Kondapur"
    assert store.get_by_post("post-1").status == NotificationStatus.NOTIFIED


def test_phone_scrub_keeps_longer_digit_runs_intact():
    assert "9876543210" not in scrub_contact_details("Call 9876543210 today")
    assert "id 1987654321099" in scrub_contact_details("id 1987654321099")


def test_invalid_llm_category_falls_back_to_rules():
    from app.domain.enums import PostCategory
    from app.domain.models import PostReading

    rules = PostReading(category=PostCategory.BUY, summary="Looking to buy a property.", source="heuristic")
    result = reading_from_llm({"category": "MAYBE"}, rules)
    assert result.category == PostCategory.BUY
    assert result.source == "heuristic"
