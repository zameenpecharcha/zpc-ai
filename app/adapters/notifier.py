from __future__ import annotations

from typing import List, Optional, Sequence

from app.adapters.smtp import SmtpMailer


class RecordingNotifier:
    """Keeps sent mail and push in memory. Used by tests and when nothing else is configured."""

    def __init__(self) -> None:
        self.emails: List[dict] = []
        self.pushes: List[dict] = []

    def send_email(self, *, to_email: str, subject: str, text: str, html: Optional[str] = None) -> bool:
        self.emails.append({"to": to_email, "subject": subject, "text": text, "html": html})
        return True

    def send_push(self, *, user_id: str, title: str, message: str, post_id: str, category: str) -> bool:
        self.pushes.append(
            {"user_id": user_id, "title": title, "message": message, "post_id": post_id, "category": category}
        )
        return True


class SmtpNotifier:
    def __init__(self, mailer: SmtpMailer):
        self._mailer = mailer

    def send_email(self, *, to_email: str, subject: str, text: str, html: Optional[str] = None) -> bool:
        return self._mailer.send(to_email=to_email, subject=subject, text_body=text, html_body=html)

    def send_push(self, **_: object) -> bool:
        return False


class CompositeNotifier:
    """Sends through every sink. A channel counts as sent if any real sink delivered it."""

    def __init__(self, sinks: Sequence[object]):
        self._sinks = list(sinks)
        self._only_recording = all(isinstance(sink, RecordingNotifier) for sink in self._sinks)

    def _counts(self, sink: object) -> bool:
        return self._only_recording or not isinstance(sink, RecordingNotifier)

    def send_email(self, *, to_email: str, subject: str, text: str, html: Optional[str] = None) -> bool:
        delivered = False
        for sink in self._sinks:
            if sink.send_email(to_email=to_email, subject=subject, text=text, html=html) and self._counts(sink):
                delivered = True
        return delivered

    def send_push(self, *, user_id: str, title: str, message: str, post_id: str, category: str) -> bool:
        delivered = False
        for sink in self._sinks:
            sent = sink.send_push(user_id=user_id, title=title, message=message, post_id=post_id, category=category)
            if sent and self._counts(sink):
                delivered = True
        return delivered
