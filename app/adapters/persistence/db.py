"""PostgreSQL engine for the shared ZPC Neon database."""
from __future__ import annotations

import socket
from typing import Optional
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.settings import Settings

_engine: Optional[Engine] = None


def _ipv4_hostaddr(hostname: str) -> Optional[str]:
    if not hostname:
        return None
    try:
        socket.inet_pton(socket.AF_INET, hostname)
        return hostname
    except OSError:
        pass
    try:
        infos = socket.getaddrinfo(hostname, None, socket.AF_INET, socket.SOCK_STREAM)
        if infos:
            return infos[0][4][0]
    except OSError:
        return None
    return None


def get_db_engine(settings: Settings) -> Engine:
    global _engine
    if _engine is not None:
        return _engine
    if not all([settings.db_user, settings.db_password, settings.db_host, settings.db_name]):
        raise RuntimeError("Missing DB config. Set DB_USER, DB_PASSWORD, DB_HOST, DB_NAME")
    database_url = (
        "postgresql+psycopg2://"
        f"{quote_plus(settings.db_user)}:{quote_plus(settings.db_password)}"
        f"@{settings.db_host}:{settings.db_port}/{settings.db_name}"
    )
    connect_args = {}
    if settings.db_sslmode:
        connect_args["sslmode"] = settings.db_sslmode
    hostaddr = _ipv4_hostaddr(settings.db_host)
    if hostaddr:
        connect_args["hostaddr"] = hostaddr
    _engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=240,
    )
    with _engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        conn.commit()
    return _engine
