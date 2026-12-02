"""Outgoing mail: SMTP when it is configured, otherwise files in a local outbox.

The outbox is for development and demos: each message is one ``.txt`` file, so the link can be
opened without a mail account. No endpoint exposes it.
"""

from __future__ import annotations

import html
import logging
import re
import smtplib
import time
import uuid
from email.message import EmailMessage

from .config import Settings

log = logging.getLogger("cue.mail")

_PAGE = """<!doctype html><html lang="en"><body style="margin:0;background:#f7f5f7">
<div style="max-width:520px;margin:32px auto;background:#fff;border:1px solid #e6e1e8;
border-radius:12px;padding:28px;font:16px/1.55 Arial,sans-serif;color:#15111a">
<p style="font-weight:bold;margin:0 0 18px">Cue</p>{body}</div></body></html>"""


def _html(body: str) -> str:
    parts = []
    for block in body.strip().split("\n\n"):
        if re.fullmatch(r"https?://\S+", block.strip()):
            url = html.escape(block.strip(), quote=True)
            parts.append(
                f'<p><a href="{url}" style="display:inline-block;background:#15111a;color:#fff;'
                f'text-decoration:none;padding:11px 18px;border-radius:8px">Continue</a></p>'
                f'<p style="font-size:12px;color:#6b6470;word-break:break-all">{url}</p>'
            )
        elif re.fullmatch(r"\d{6}", block.strip()):
            parts.append(f'<p style="font-size:30px;letter-spacing:6px">{block.strip()}</p>')
        else:
            parts.append(f"<p>{html.escape(block)}</p>")
    return _PAGE.format(body="".join(parts))


def to_outbox(settings: Settings, text: str) -> None:
    settings.mail_outbox.mkdir(parents=True, exist_ok=True)
    name = f"{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}.txt"
    (settings.mail_outbox / name).write_text(text, encoding="utf-8")


def send_mail(settings: Settings, to: str, subject: str, body: str) -> None:
    if not settings.smtp_host:
        to_outbox(settings, f"To: {to}\nSubject: {subject}\n\n{body}")
        return
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.mail_from, to, subject
    message.set_content(body)
    message.add_alternative(_html(body), subtype="html")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_starttls:
            server.starttls()
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        server.send_message(message)


def deliver(send, *args) -> None:
    """Run a sender in the background; a failure is logged without the recipient or content."""
    try:
        send(*args)
    except Exception as exc:
        log.error("message not delivered: %s", type(exc).__name__)
