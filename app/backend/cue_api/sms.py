"""Text messages: Twilio when it is configured, otherwise files in the local outbox."""

from __future__ import annotations

import httpx

from .config import Settings
from .mailer import to_outbox


def send_sms(settings: Settings, to: str, text: str) -> None:
    sid = settings.twilio_account_sid
    if not sid:
        to_outbox(settings, f"SMS to: {to}\n\n{text}")
        return
    httpx.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        auth=(sid, settings.twilio_auth_token.get_secret_value()),
        data={"To": to, "From": settings.twilio_from, "Body": text},
        timeout=15,
    ).raise_for_status()
