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
_LEAD = {
    PostCategory.SELL: "seller lead",
    PostCategory.BUY: "buyer lead",
    PostCategory.RENT: "rental lead",
    PostCategory.INVEST: "investment lead",
}


def _excerpt(post: PostSnapshot) -> str:
    body = scrub_contact_details(post.content or post.title or "")
    if len(body) <= _EXCERPT_CHARS:
        return body
    return body[:_EXCERPT_CHARS].rsplit(" ", 1)[0] + "…"


def draft_email(reading: PostReading, post: PostSnapshot, place: str) -> EmailDraft:
    assert reading.category is not None
    label = _LABEL[reading.category]
    lead = _LEAD[reading.category]
    where = place or "your area"
    title = scrub_contact_details(post.title or "")
    summary = reading.summary or f"{label} post in {where}."
    budget: Optional[str] = reading.budget_label
    bhk = f"{reading.bhk} BHK" if reading.bhk else ""
    excerpt = _excerpt(post)

    subject_bits = [f"ZPC {lead}", where]
    if bhk:
        subject_bits.append(bhk)
    subject = " | ".join(subject_bits)

    lines = [
        "Hello,",
        "",
        f"A ZPC member just posted a new {lead} near your working area.",
        "This is a live requirement you can respond to on Zameen Pe Charcha.",
        "",
        "Lead details",
        f"Type: {label}",
        f"Location: {where}",
        f"Summary: {summary}",
    ]
    if bhk:
        lines.append(f"Home: {bhk}")
    if budget:
        lines.append(f"Budget: {budget}")
    if title:
        lines += ["", f"Post title: {title}"]
    lines += [
        "",
        "What the member wrote:",
        f"\"{excerpt}\"",
        "",
        "What to do next",
        "1. Open Zameen Pe Charcha.",
        "2. Check your notifications or feed for this post.",
        "3. Reply with a useful option, price range, or site-visit offer.",
        "",
        "Please keep the reply helpful. Do not ask for a phone number in public comments.",
        "You received this mail because your agent or builder profile matches this location.",
        "",
        "— Zameen Pe Charcha",
    ]

    detail_rows = [
        ("Type", label),
        ("Location", where),
        ("Summary", summary),
    ]
    if bhk:
        detail_rows.append(("Home", bhk))
    if budget:
        detail_rows.append(("Budget", budget))
    details_html = "".join(
        f"<tr><td style='padding:6px 12px 6px 0;color:#52606d;white-space:nowrap;'>{escape(name)}</td>"
        f"<td style='padding:6px 0;color:#1f2933;'><strong>{escape(value)}</strong></td></tr>"
        for name, value in detail_rows
    )
    title_html = (
        f"<p style='margin:16px 0 8px;'><strong>Post title:</strong> {escape(title)}</p>" if title else ""
    )
    html = f"""\
<html>
  <body style="margin:0;padding:0;background:#f4f6f8;font-family:Arial,sans-serif;color:#1f2933;">
    <div style="max-width:640px;margin:24px auto;background:#ffffff;border:1px solid #e4e7eb;border-radius:8px;overflow:hidden;">
      <div style="background:#0f3d2e;color:#ffffff;padding:18px 24px;">
        <div style="font-size:13px;letter-spacing:.04em;text-transform:uppercase;">Zameen Pe Charcha</div>
        <div style="font-size:22px;font-weight:bold;margin-top:6px;">New {escape(lead)} in {escape(where)}</div>
      </div>
      <div style="padding:24px;line-height:1.55;">
        <p style="margin-top:0;">Hello,</p>
        <p>A ZPC member just posted a new {escape(lead)} near your working area. This is a live requirement you can respond to on Zameen Pe Charcha.</p>
        <table style="border-collapse:collapse;margin:16px 0;">{details_html}</table>
        {title_html}
        <p style="margin:16px 0 8px;"><strong>What the member wrote</strong></p>
        <blockquote style="border-left:3px solid #0f3d2e;margin:0;padding:8px 0 8px 12px;color:#3e4c59;">
          {escape(excerpt).replace(chr(10), "<br/>")}
        </blockquote>
        <p style="margin:20px 0 8px;"><strong>What to do next</strong></p>
        <ol style="margin:0 0 16px 18px;padding:0;">
          <li>Open Zameen Pe Charcha.</li>
          <li>Check your notifications or feed for this post.</li>
          <li>Reply with a useful option, price range, or site-visit offer.</li>
        </ol>
        <p>Please keep the reply helpful. Do not ask for a phone number in public comments.</p>
        <p style="color:#52606d;font-size:13px;">You received this mail because your agent or builder profile matches this location.</p>
        <p style="margin-bottom:0;">— Zameen Pe Charcha</p>
      </div>
    </div>
  </body>
</html>
"""
    push = f"New {label.lower()} post in {where}: {summary}"
    return EmailDraft(subject=subject, text="\n".join(lines), html=html, push_message=push[:240])
