"""SMTP mailer. Uses the same SMTP_* variables as auth_service."""
from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from app.settings import Settings

logger = logging.getLogger("zpc.ai.smtp")


class SmtpMailer:
    def __init__(self, settings: Settings):
        self._settings = settings

    def is_configured(self) -> bool:
        return bool(
            self._settings.mail_enabled
            and self._settings.smtp_server
            and self._settings.smtp_user
            and self._settings.smtp_password
            and self._settings.from_email
        )

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
    ) -> bool:
        dest = (to_email or "").strip()
        if not dest or "@" not in dest:
            logger.warning("Skip mail: recipient email missing")
            return False
        if dest.endswith("@mobile.zpc.local") or dest.endswith("@users.zpc.local"):
            logger.info("Skip mail: stub email for recipient")
            return False
        if not self.is_configured():
            logger.warning("SMTP is not configured; mail not sent")
            return False

        message = MIMEMultipart("alternative")
        message["Subject"] = subject
        message["From"] = self._settings.from_email or ""
        message["To"] = dest
        message.attach(MIMEText(text_body, "plain", "utf-8"))
        if html_body:
            message.attach(MIMEText(html_body, "html", "utf-8"))

        password = "".join((self._settings.smtp_password or "").split())
        port = self._settings.smtp_port
        try:
            if port == 465:
                with smtplib.SMTP_SSL(self._settings.smtp_server, port, timeout=30) as server:
                    server.login(self._settings.smtp_user, password)
                    server.sendmail(self._settings.from_email, [dest], message.as_string())
            else:
                with smtplib.SMTP(self._settings.smtp_server, port, timeout=30) as server:
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                    server.login(self._settings.smtp_user, password)
                    server.sendmail(self._settings.from_email, [dest], message.as_string())
            logger.info("Lead email sent")
            return True
        except Exception:
            logger.exception("Lead email send failed")
            return False
