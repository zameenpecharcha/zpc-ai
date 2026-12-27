from __future__ import annotations

import asyncio

import pytest

from app.domain.enums import NotificationStatus, PostCategory
from app.usecases.post_notification.analyzer import category_of
from app.usecases.post_notification.privacy import contains_contact_details
from tests.conftest import post


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    "title,content,expected",
    [
        ("Selling my flat", "Selling my 2BHK in Kondapur, ready to move.", PostCategory.SELL),
        ("Need a flat", "Kondapur m 3bhk chahiye, budget 1.2 cr.", PostCategory.BUY),
        ("27M, first home", "Planning to buy my first home near Gachibowli.", PostCategory.BUY),
        ("Rent", "Looking for a 2BHK on rent in Powai under 40k.", PostCategory.RENT),
        ("Invest", "Want to invest in a plot near Shamshabad.", PostCategory.INVEST),
        ("Traffic", "Gachibowli traffic is terrible today.", None),
        ("Poll", "Which is better for families?", None),
    ],
)
def test_category(title, content, expected):
    assert category_of(post(title=title, content=content)) == expected


def test_buy_post_notifies_nearby_agents_and_builders_in_one_row(service, store, notifier):
    record = run(service.handle_post(post()))

    assert record.status == NotificationStatus.NOTIFIED
    assert record.category == PostCategory.BUY
    assert record.city == "Hyderabad"
    assert record.user_id == "member-1"
    assert record.post_message.startswith("Kondapur m 3bhk")
    ids = {item.user_id for item in record.recipients}
    assert ids == {"agent-kondapur", "agent-gachibowli", "agent-unverified", "builder-kondapur", "agent-no-city"}
    assert "agent-mumbai" not in ids
    assert set(record.recipient_emails) == {f"{uid}@zpc.test" for uid in ids}
    assert record.recipient_count == 5
    assert store.get_by_post("post-1") is record


def test_mail_goes_only_to_verified_emails_but_everyone_is_listed(service, notifier):
    record = run(service.handle_post(post()))

    sent_to = {item["to"] for item in notifier.emails}
    assert "agent-unverified@zpc.test" not in sent_to
    assert record.emails_sent == 4
    unverified = next(item for item in record.recipients if item.user_id == "agent-unverified")
    assert unverified.email_sent is False and unverified.push_sent is True


def test_draft_mail_is_stored_and_hides_phone_number(service, notifier):
    record = run(service.handle_post(post()))

    assert "Kondapur" in record.email_subject
    assert "Type: Buy" in record.email_body
    assert "3 BHK" in record.email_body
    assert "9876543210" not in record.email_body
    assert not contains_contact_details(record.email_body)
    assert notifier.emails[0]["text"] == record.email_body


def test_post_is_processed_once(service, notifier):
    run(service.handle_post(post()))
    first = len(notifier.emails)
    run(service.handle_post(post()))
    assert len(notifier.emails) == first


def test_processing_post_is_not_started_twice(service, store, notifier):
    first = run(service.handle_post(post()))
    first.status = NotificationStatus.PROCESSING
    store.save(first)
    second = run(service.handle_post(post()))
    assert second.status == NotificationStatus.PROCESSING
    assert second.recipient_count == first.recipient_count
    assert len(notifier.emails) == first.emails_sent


def test_retry_does_not_resend_mail_already_delivered(service, store, notifier):
    record = run(service.handle_post(post()))
    first = len(notifier.emails)
    record.status = NotificationStatus.FAILED
    store.save(record)
    retried = run(service.handle_post(post()))
    assert retried.status == NotificationStatus.NOTIFIED
    assert len(notifier.emails) == first


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "Traffic", "content": "Gachibowli traffic is terrible today."},
        {"is_auto_generated": True},
        {"visibility": "PRIVATE"},
        {"is_anonymous": True},
        {"author_id": "agent-kondapur"},
    ],
)
def test_skipped_posts_send_nothing_and_store_nothing(service, store, notifier, overrides):
    assert run(service.handle_post(post(**overrides))) is None
    assert not notifier.emails and not store.records


def test_auto_generated_flag_in_database_is_respected(service, directory, notifier):
    directory.auto_post_ids.add("post-1")
    assert run(service.handle_post(post())) is None
    assert not notifier.emails


def test_author_is_never_notified(service, directory):
    directory.roles["member-1"] = "USER"
    record = run(service.handle_post(post(author_id="member-1")))
    assert "member-1" not in {item.user_id for item in record.recipients}


def test_agent_or_builder_posts_do_not_trigger(service, store, notifier):
    assert run(service.handle_post(post(author_id="agent-kondapur"))) is None
    assert run(service.handle_post(post(post_id="post-2", author_id="builder-kondapur"))) is None
    assert not store.records
    assert not notifier.emails


def test_no_match_is_recorded_with_reason(service, store, notifier):
    record = run(
        service.handle_post(post(content="Selling my flat in Nagpur.", title="Sale", location_label="Nagpur"))
    )
    assert record.status == NotificationStatus.NO_MATCH
    assert record.reason
    assert not notifier.emails
    assert store.get_by_post("post-1") is record


def test_daily_limit_stops_more_mail_to_same_agent(service, settings, notifier):
    from dataclasses import replace

    service.settings = replace(settings, daily_lead_limit=1)
    run(service.handle_post(post(post_id="p1")))
    second = run(service.handle_post(post(post_id="p2")))
    assert second.status == NotificationStatus.NO_MATCH


def test_max_recipients_caps_the_list(service, settings):
    from dataclasses import replace

    service.settings = replace(settings, max_recipients=2)
    record = run(service.handle_post(post()))
    assert record.recipient_count == 2
    assert record.recipients[0].distance_km is not None
