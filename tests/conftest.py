from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.adapters.geo.gazetteer import GazetteerGeocoder
from app.adapters.notifier import RecordingNotifier
from app.adapters.persistence.memory_store import MemoryDirectory, MemoryHistoryStore
from app.core.clock import FrozenClock
from app.core.geo import GeoPoint
from app.domain.enums import ProfessionalRole
from app.domain.models import PostSnapshot, Professional
from app.settings import Settings
from app.usecases.post_notification.analyzer import HeuristicPostAnalyzer
from app.usecases.post_notification.service import PostNotificationService

KONDAPUR = GeoPoint(17.4615, 78.3678)
GACHIBOWLI = GeoPoint(17.4401, 78.3489)
POWAI = GeoPoint(19.1176, 72.9060)


def pro(user_id: str, role=ProfessionalRole.AGENT, *, city="Hyderabad", point=KONDAPUR, verified=True) -> Professional:
    return Professional(
        user_id=user_id,
        role=role,
        name=user_id.title(),
        email=f"{user_id}@zpc.test",
        email_verified=verified,
        city=city,
        location=point,
    )


@pytest.fixture
def settings() -> Settings:
    return Settings(store="memory", matching_enabled=True, kafka_enabled=False)


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc))


@pytest.fixture
def store() -> MemoryHistoryStore:
    return MemoryHistoryStore()


@pytest.fixture
def directory() -> MemoryDirectory:
    return MemoryDirectory(
        [
            pro("agent-kondapur"),
            pro("agent-gachibowli", point=GACHIBOWLI),
            pro("agent-unverified", verified=False),
            pro("builder-kondapur", ProfessionalRole.BUILDER),
            pro("agent-no-city", city="", point=GACHIBOWLI),
            pro("agent-mumbai", city="Mumbai", point=POWAI),
        ]
    )


@pytest.fixture
def notifier() -> RecordingNotifier:
    return RecordingNotifier()


@pytest.fixture
def service(store, directory, notifier, clock, settings) -> PostNotificationService:
    geocoder = GazetteerGeocoder()
    return PostNotificationService(
        store=store,
        directory=directory,
        analyzer=HeuristicPostAnalyzer(geocoder),
        geocoder=geocoder,
        notifier=notifier,
        clock=clock,
        settings=settings,
    )


def post(**overrides) -> PostSnapshot:
    data = dict(
        post_id="post-1",
        author_id="member-1",
        title="Need a flat",
        content="Kondapur m 3bhk chahiye, ready to move, budget 1.2 cr ke under. Call 9876543210",
        post_type="DISCUSSION",
        location_label="Kondapur, Hyderabad",
    )
    data.update(overrides)
    return PostSnapshot(**data)
