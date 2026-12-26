"""One mail draft per post, shared by every agent and builder notified about it."""
from __future__ import annotations

from html import escape
from typing import Optional

from app.domain.enums import PostCategory
from app.domain.models import EmailDraft, PostReading, PostSnapshot
from app.usecases.post_notification.privacy import scrub_contact_details

_EXCERPT_CHARS = 600
_LABEL = {
    PostCategory.SELL: "Sell",
    PostCategory.BUY: "Buy",
    PostCategory.RENT: "Rent",
    PostCategory.INVEST: "Invest",
}


def _excerpt(post: PostSnapshot) -> str:
    body = scrub_contact_details(post.content or post.title or "")
    if len(body) <= _EXCERPT_CHARS:
        return body
    return body[:_EXCERPT_CHARS].rsplit(" ", 1)[0] + "…"


def draft_email(reading: PostReading, post: PostSnapshot, place: str) -> EmailDraft:
    assert reading.category is not None
    label = _LABEL[reading.category]
    where = place or "your area"
    title = scrub_contact_details(post.title or "")
    summary = reading.summary or f"{label} post in {where}."
    budget: Optional[str] = reading.budget_label
    excerpt = _excerpt(post)

    subject = f"ZPC: new {label.lower()} post in {where}"
    lines = [
        "Hi,",
        "",
        "A member just posted on ZPC in your area.",
        "",
        f"Type: {label}",
        f"Location: {where}",
        f"Summary: {summary}",
    ]
    if budget:
        lines.append(f"Budget: {budget}")
    if title:
        lines += ["", f"Post title: {title}"]
    lines += [
        "",
        "What they wrote:",
        f"\"{excerpt}\"",
        "",
        "Open the post on ZPC to reply to the member. "
        "Please keep your reply helpful and don't ask for phone numbers in public comments.",
        "",
        "— Zameen Pe Charcha",
    ]
    budget_html = f"<br/><strong>Budget:</strong> {escape(budget)}" if budget else ""
    title_html = f"<p><strong>Post title:</strong> {escape(title)}</p>" if title else ""
    html = f"""\
<html>
  <body style="font-family: Arial, sans-serif; color: #1f2933; line-height: 1.5;">
    <p>Hi,</p>
    <p>A member just posted on ZPC in your area.</p>
    <p><strong>Type:</strong> {escape(label)}<br/>
       <strong>Location:</strong> {escape(where)}<br/>
       <strong>Summary:</strong> {escape(summary)}{budget_html}</p>
    {title_html}
    <p><strong>What they wrote:</strong></p>
    <blockquote style="border-left: 3px solid #d0d7de; margin: 0; padding-left: 12px; color: #444;">
      {escape(excerpt).replace(chr(10), "<br/>")}
    </blockquote>
    <p>Open the post on ZPC to reply to the member. Please keep your reply helpful and
       don't ask for phone numbers in public comments.</p>
    <p>— Zameen Pe Charcha</p>
  </body>
</html>
"""
    push = f"New {label.lower()} post in {where}: {summary}"
    return EmailDraft(subject=subject, text="\n".join(lines), html=html, push_message=push[:240])
