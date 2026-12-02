"""Outgoing mail: SMTP when it is configured, otherwise files in a local outbox.

The outbox is for development and demos: each message is one ``.txt`` file, so the reset link
can be opened without a mail account. No endpoint exposes it.
"""

from __future__ import annotations

import smtplib
import time
import uuid
from email.message import EmailMessage

from .config import Settings


def send_mail(settings: Settings, to: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.mail_from, to, subject
    message.set_content(body)
    if settings.smtp_host:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_starttls:
                server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            server.send_message(message)
        return
    settings.mail_outbox.mkdir(parents=True, exist_ok=True)
    name = f"{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}.txt"
    (settings.mail_outbox / name).write_text(
        f"To: {to}\nSubject: {subject}\n\n{body}", encoding="utf-8"
    )
