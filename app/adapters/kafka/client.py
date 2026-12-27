"""Kafka client settings shared by the post consumer and push producer."""
from __future__ import annotations

import logging
import os
import re
import ssl
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

from app.settings import Settings

logger = logging.getLogger("zpc.ai.kafka")
_ROOT = Path(__file__).resolve().parents[3]


def _parse_jaas_config(jaas_config: str) -> tuple[Optional[str], Optional[str]]:
    username, password = None, None
    if not jaas_config:
        return username, password
    user_match = re.search(r'username="([^"]+)"', jaas_config)
    pass_match = re.search(r'password="([^"]+)"', jaas_config)
    if user_match:
        username = user_match.group(1)
    if pass_match:
        password = pass_match.group(1)
    return username, password


def _prepare_ssl_cafile(ca_file: str) -> Optional[str]:
    if not ca_file or not os.path.isfile(ca_file):
        return None
    try:
        text = open(ca_file, "r", encoding="utf-8", errors="ignore").read()
    except OSError:
        logger.exception("Cannot read Kafka CA file %s", ca_file)
        return None
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    begin, end = "-----BEGIN CERTIFICATE-----", "-----END CERTIFICATE-----"
    if begin not in text or end not in text:
        logger.error("Kafka CA file is not a PEM certificate: %s", ca_file)
        return None
    body = "".join(text.split(begin, 1)[1].split(end, 1)[0].split())
    lines = [body[i : i + 64] for i in range(0, len(body), 64)]
    pem = begin + "\n" + "\n".join(lines) + "\n" + end + "\n"
    fd, tmp_path = tempfile.mkstemp(suffix=".pem", prefix="kafka-ca-")
    os.close(fd)
    with open(tmp_path, "w", encoding="ascii", newline="\n") as handle:
        handle.write(pem)
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cafile=tmp_path)
    except Exception:
        logger.exception("Invalid Kafka CA PEM %s", ca_file)
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        return None
    return tmp_path


def _build_ssl_context(ca_file: str):
    prepared = _prepare_ssl_cafile(ca_file)
    if not prepared:
        return None
    ctx = ssl.create_default_context(cafile=prepared)
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    try:
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    except (AttributeError, ValueError):
        pass
    try:
        ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
    except ssl.SSLError:
        pass
    return ctx


def _ca_file(settings: Settings) -> str:
    configured = (settings.kafka_ssl_cafile or "").strip()
    if configured and not os.path.isabs(configured):
        configured = str(_ROOT / configured)
    candidates = [
        configured,
        str(_ROOT / "config" / "aiven-ca.pem"),
    ]
    return next((path for path in candidates if path and os.path.isfile(path)), candidates[-1])


def kafka_client_kwargs(settings: Settings) -> Optional[Dict[str, Any]]:
    bootstrap = settings.kafka_bootstrap_servers or ""
    for prefix in ("SASL_SSL://", "sasl_ssl://", "SSL://", "ssl://", "PLAINTEXT://"):
        bootstrap = bootstrap.replace(prefix, "")
    servers = [item.strip() for item in bootstrap.split(",") if item.strip()]
    if not servers:
        logger.error("KAFKA_BOOTSTRAP_SERVERS is not set")
        return None

    protocol = (settings.kafka_security_protocol or "SASL_SSL").strip()
    jaas_user, jaas_pass = _parse_jaas_config(os.getenv("KAFKA_SASL_JAAS_CONFIG", "") or "")
    username = (settings.kafka_sasl_username or jaas_user or "avnadmin").strip()
    password = (settings.kafka_sasl_password or jaas_pass or "").strip()
    if protocol.upper() != "PLAINTEXT" and not password:
        logger.error("KAFKA_SASL_PASSWORD is not set")
        return None

    kwargs: Dict[str, Any] = {
        "bootstrap_servers": servers,
        "security_protocol": protocol,
        "api_version": (2, 5, 0),
        "request_timeout_ms": 30000,
        "connections_max_idle_ms": 180000,
    }
    if protocol.upper() != "PLAINTEXT":
        kwargs["sasl_mechanism"] = (settings.kafka_sasl_mechanism or "PLAIN").strip()
        kwargs["sasl_plain_username"] = username
        kwargs["sasl_plain_password"] = password
        ssl_context = _build_ssl_context(_ca_file(settings))
        if ssl_context:
            kwargs["ssl_context"] = ssl_context
        else:
            logger.error("Valid Kafka CA not found. SASL_SSL will fail.")
            return None
    return kwargs
