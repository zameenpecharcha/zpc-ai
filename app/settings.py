"""Environment-backed settings. Secrets never live in source."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(_ROOT / ".env", override=False)


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    value = os.getenv(name, default)
    if value is None:
        return None
    return value.strip().strip('"').strip("'")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name)
    if raw is None:
        return default
    return raw.lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    env: str = "local"
    port: int = 8095
    store: str = "postgres"
    db_user: Optional[str] = None
    db_password: Optional[str] = None
    db_host: Optional[str] = None
    db_port: str = "5432"
    db_name: Optional[str] = None
    db_sslmode: str = "require"
    matching_enabled: bool = True
    max_recipients: int = 50
    match_radius_km: float = 25.0
    daily_lead_limit: int = 15
    verified_email_only: bool = True
    kafka_enabled: bool = False
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_security_protocol: str = "PLAINTEXT"
    kafka_sasl_mechanism: str = "PLAIN"
    kafka_sasl_username: Optional[str] = None
    kafka_sasl_password: Optional[str] = None
    kafka_ssl_cafile: Optional[str] = None
    kafka_post_events_topic: str = "post-events"
    kafka_user_events_topic: str = "user-events"
    kafka_group_id: str = "zpc-ai-requirement-matching"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: Optional[str] = None
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 30.0
    ola_maps_api_key: Optional[str] = None
    ola_maps_base_url: str = "https://api.olamaps.io"
    admin_token: str = "change-me"
    internal_service_token: str = "change-me"
    mail_enabled: bool = False
    smtp_server: Optional[str] = None
    smtp_port: int = 587
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    from_email: Optional[str] = None

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_base_url and self.llm_model)

    @property
    def smtp_configured(self) -> bool:
        return bool(self.mail_enabled and self.smtp_server and self.smtp_user and self.smtp_password and self.from_email)


def load_settings() -> Settings:
    return Settings(
        env=_env("ZPC_AI_ENV") or "production",
        port=_env_int("PORT", 8095),
        store=(_env("ZPC_AI_STORE") or "postgres").lower(),
        db_user=_env("DB_USER") or _env("POSTGRES_USER"),
        db_password=_env("DB_PASSWORD") or _env("POSTGRES_PASSWORD"),
        db_host=_env("DB_HOST") or _env("POSTGRES_HOST"),
        db_port=_env("DB_PORT") or _env("POSTGRES_PORT") or "5432",
        db_name=_env("DB_NAME") or _env("POSTGRES_DB") or "zpc",
        db_sslmode=_env("DB_SSLMODE") or _env("POSTGRES_SSLMODE") or "require",
        matching_enabled=_env_bool("MATCHING_ENABLED", True),
        max_recipients=max(1, _env_int("MATCHING_MAX_RECIPIENTS", 50)),
        match_radius_km=max(1.0, _env_float("MATCHING_RADIUS_KM", 25.0)),
        daily_lead_limit=max(1, _env_int("MATCHING_DAILY_LEAD_LIMIT", 15)),
        verified_email_only=_env_bool("NOTIFY_VERIFIED_EMAIL_ONLY", True),
        kafka_enabled=_env_bool("KAFKA_ENABLED", False),
        kafka_bootstrap_servers=_env("KAFKA_BOOTSTRAP_SERVERS") or "localhost:9092",
        kafka_security_protocol=_env("KAFKA_SECURITY_PROTOCOL") or "SASL_SSL",
        kafka_sasl_mechanism=_env("KAFKA_SASL_MECHANISM") or "PLAIN",
        kafka_sasl_username=_env("KAFKA_SASL_USERNAME"),
        kafka_sasl_password=_env("KAFKA_SASL_PASSWORD"),
        kafka_ssl_cafile=_env("KAFKA_SSL_CAFILE"),
        kafka_post_events_topic=_env("KAFKA_POST_EVENTS_TOPIC") or "post-events",
        kafka_user_events_topic=_env("KAFKA_USER_EVENTS_TOPIC") or "user-events",
        kafka_group_id=_env("KAFKA_GROUP_ID") or "zpc-ai-requirement-matching",
        llm_base_url=(_env("ZPC_AI_LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/"),
        llm_api_key=_env("ZPC_AI_LLM_API_KEY") or _env("OPENAI_API_KEY"),
        llm_model=_env("ZPC_AI_LLM_MODEL") or "gpt-4o-mini",
        llm_timeout_seconds=max(5.0, _env_float("ZPC_AI_LLM_TIMEOUT_SECONDS", 30.0)),
        ola_maps_api_key=_env("OLA_MAPS_API_KEY"),
        ola_maps_base_url=(_env("OLA_MAPS_BASE_URL") or "https://api.olamaps.io").rstrip("/"),
        admin_token=_env("ZPC_AI_ADMIN_TOKEN") or "change-me",
        internal_service_token=_env("INTERNAL_SERVICE_TOKEN") or "change-me",
        mail_enabled=_env_bool("MAIL_ENABLED", False),
        smtp_server=_env("SMTP_SERVER"),
        smtp_port=_env_int("SMTP_PORT", 587),
        smtp_user=_env("SMTP_USER"),
        smtp_password=_env("SMTP_PASSWORD"),
        from_email=_env("FROM_EMAIL") or _env("SMTP_USER"),
    )
