from __future__ import annotations

from dataclasses import dataclass

from app.adapters.directory import UserTableDirectory
from app.adapters.geo.gazetteer import GazetteerGeocoder
from app.adapters.kafka.producer import KafkaPushNotifier
from app.adapters.notifier import CompositeNotifier, RecordingNotifier, SmtpNotifier
from app.adapters.persistence.db import get_db_engine
from app.adapters.persistence.memory_store import MemoryDirectory, MemoryHistoryStore
from app.adapters.persistence.postgres_store import PostgresHistoryStore
from app.adapters.smtp import SmtpMailer
from app.ai.llm_client import OpenAiCompatibleClient
from app.ai.registry import registry
from app.core.clock import SystemClock
from app.settings import Settings, load_settings
from app.usecases.post_notification.analyzer import HeuristicPostAnalyzer
from app.usecases.post_notification.llm_analyzer import LlmPostAnalyzer
from app.usecases.post_notification.service import PostNotificationService


@dataclass
class Container:
    settings: Settings
    store: object
    service: PostNotificationService
    recorder: RecordingNotifier


def build_container(settings: Settings | None = None, store=None, directory=None) -> Container:
    settings = settings or load_settings()
    if store is None or directory is None:
        if settings.store == "memory":
            store = store or MemoryHistoryStore()
            directory = directory or MemoryDirectory()
        else:
            engine = get_db_engine(settings)
            store = store or PostgresHistoryStore(engine)
            directory = directory or UserTableDirectory(engine)
    geocoder = GazetteerGeocoder()
    heuristic = HeuristicPostAnalyzer(geocoder)
    llm = OpenAiCompatibleClient(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )
    analyzer = LlmPostAnalyzer(llm, heuristic) if settings.llm_configured else heuristic
    recorder = RecordingNotifier()
    local_env = (settings.env or "").lower() in {"local", "dev", "development", "test"}
    sinks: list = [recorder] if settings.store == "memory" or local_env else []
    if settings.smtp_configured:
        sinks.append(SmtpNotifier(SmtpMailer(settings)))
    if settings.kafka_enabled:
        sinks.append(KafkaPushNotifier(settings))
    service = PostNotificationService(
        store=store,
        directory=directory,
        analyzer=analyzer,
        geocoder=geocoder,
        notifier=CompositeNotifier(sinks),
        clock=SystemClock(),
        settings=settings,
    )
    registry.register(service)
    return Container(settings=settings, store=store, service=service, recorder=recorder)
