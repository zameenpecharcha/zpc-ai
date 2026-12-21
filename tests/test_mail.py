from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.adapters.smtp import SmtpMailer
from app.settings import Settings


def test_smtp_mailer_sends_through_starttls():
    settings = Settings(
        mail_enabled=True,
        smtp_server="smtp.example.com",
        smtp_port=587,
        smtp_user="noreply@zpc.test",
        smtp_password="secret",
        from_email="noreply@zpc.test",
    )
    mailer = SmtpMailer(settings)
    server = MagicMock()
    smtp_cm = MagicMock()
    smtp_cm.__enter__.return_value = server
    smtp_cm.__exit__.return_value = False
    with patch("app.adapters.smtp.smtplib.SMTP", return_value=smtp_cm) as smtp_cls:
        sent = mailer.send(
            to_email="agent-1@zpc.test",
            subject="ZPC: new buy post in Kondapur, Hyderabad",
            text_body="Location: Kondapur",
            html_body="<p>Location: Kondapur</p>",
        )
    assert sent is True
    smtp_cls.assert_called_once()
    server.starttls.assert_called_once()
    server.login.assert_called_once()
    args = server.sendmail.call_args[0]
    assert args[0] == "noreply@zpc.test"
    assert args[1] == ["agent-1@zpc.test"]


def test_smtp_mailer_skips_when_disabled():
    mailer = SmtpMailer(Settings(mail_enabled=False, smtp_server="smtp.example.com"))
    assert mailer.send(to_email="agent-1@zpc.test", subject="x", text_body="y") is False
