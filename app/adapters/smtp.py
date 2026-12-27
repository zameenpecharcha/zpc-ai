"""SMTP mailer. Uses the same SMTP_* variables as auth_service."""
from __future__ import annotations

import logging
import smtplib
import socket
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from app.settings import Settings

logger = logging.getLogger("zpc.ai.smtp")


def mask_email(email: str) -> str:
    value = (email or "").strip()
    if "@" not in value:
        return "(invalid-email)"
    local, domain = value.split("@", 1)
    if not local:
        return f"***@{domain}"
    return f"{local[0]}***@{domain}"


def smtp_failure_reason(exc: Exception, host: str, port: int) -> str:
    text = str(exc) or exc.__class__.__name__
    lowered = text.lower()
    if isinstance(exc, smtplib.SMTPAuthenticationError) or "username and password not accepted" in lowered:
        code = getattr(exc, "smtp_code", "") or "535"
        return (
            f"Gmail rejected SMTP login ({code}). "
            "SMTP_USER or SMTP_PASSWORD is wrong. Create a new Google app password and set SMTP_PASSWORD to that value."
        )
    if isinstance(exc, smtplib.SMTPConnectError):
        return f"Could not connect to {host}:{port}. The SMTP server refused the connection."
    if isinstance(exc, (TimeoutError, socket.timeout)) or "timed out" in lowered:
        return (
            f"Connection to {host}:{port} timed out after 30 seconds. "
            "The mail server did not answer. Check SMTP_SERVER/SMTP_PORT and whether outbound SMTP is allowed."
        )
    if isinstance(exc, ConnectionRefusedError) or "connection refused" in lowered:
        return f"Connection to {host}:{port} was refused."
    if isinstance(exc, smtplib.SMTPServerDisconnected) or "connection unexpectedly closed" in lowered:
        return (
            f"{host} closed the connection during login or send. "
            "This often follows a rejected app password or a blocked SMTP port."
        )
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "The mail server refused the recipient address."
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return "The mail server refused FROM_EMAIL. Use the same address as SMTP_USER."
    if isinstance(exc, smtplib.SMTPException):
        return f"SMTP error: {text}"
    return f"{exc.__class__.__name__}: {text}"


class SmtpMailer:
    def __init__(self, settings: Settings):
        self._settings = settings

    def missing_fields(self) -> list[str]:
        missing = []
        if not self._settings.mail_enabled:
            missing.append("MAIL_ENABLED")
        if not self._settings.smtp_server:
            missing.append("SMTP_SERVER")
        if not self._settings.smtp_user:
            missing.append("SMTP_USER")
        if not self._settings.smtp_password:
            missing.append("SMTP_PASSWORD")
        if not self._settings.from_email:
            missing.append("FROM_EMAIL")
        return missing

    def is_configured(self) -> bool:
        return not self.missing_fields()

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
    ) -> bool:
        dest = (to_email or "").strip()
        masked = mask_email(dest)
        if not dest or "@" not in dest:
            logger.warning("Mail skipped: recipient email missing")
            return False
        if dest.endswith("@mobile.zpc.local") or dest.endswith("@users.zpc.local"):
            logger.info("Mail skipped: stub email %s", masked)
            return False
        if not self.is_configured():
            logger.warning(
                "Mail not sent to %s: SMTP is not configured. Missing %s",
                masked,
                ", ".join(self.missing_fields()) or "SMTP settings",
            )
            return False

        message = MIMEMultipart("alternative")
        message["Subject"] = subject
        message["From"] = self._settings.from_email or ""
        message["To"] = dest
        message.attach(MIMEText(text_body, "plain", "utf-8"))
        if html_body:
            message.attach(MIMEText(html_body, "html", "utf-8"))

        password = "".join((self._settings.smtp_password or "").split())
        host = self._settings.smtp_server or ""
        port = self._settings.smtp_port
        logger.info("Sending lead email to %s via %s:%s", masked, host, port)
        try:
            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=30) as server:
                    server.login(self._settings.smtp_user, password)
                    server.sendmail(self._settings.from_email, [dest], message.as_string())
            else:
                with smtplib.SMTP(host, port, timeout=30) as server:
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                    server.login(self._settings.smtp_user, password)
                    server.sendmail(self._settings.from_email, [dest], message.as_string())
            logger.info("Lead email sent to %s", masked)
            return True
        except Exception as exc:
            reason = smtp_failure_reason(exc, host, port)
            logger.error("Lead email failed to %s via %s:%s. Reason: %s", masked, host, port, reason)
            return False
