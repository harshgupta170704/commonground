"""Test send. The recipient is ALWAYS the user's own address (SELF_EMAIL); the founder's address only appears in the
body as "would have gone to". There is no code path that sends to a founder, by design, for this assignment.

Configure with environment variables (never commit them): SMTP_HOST, SMTP_PORT (465), SMTP_USER, SMTP_PASS, SELF_EMAIL.
"""
from __future__ import annotations

import os
import smtplib
import ssl
import time
from email.message import EmailMessage

_sent: list[float] = []


def configured() -> bool:
    return all(os.environ.get(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS", "SELF_EMAIL"))


def self_address() -> str | None:
    return os.environ.get("SELF_EMAIL")


def masked_self() -> str | None:
    """The owner's address with the local part hidden (h•••@gmail.com), safe to show on a public demo."""
    a = self_address()
    if not a or "@" not in a:
        return None
    local, dom = a.split("@", 1)
    return f"{local[:1]}•••@{dom}"


def send_test(subject: str, body: str, intended_to: str | None) -> dict:
    if not configured():
        return {"ok": False, "error": "Test send is not configured on this server. Set SMTP_* and SELF_EMAIL (see README), "
                                      "or use 'Open in mail app' to send the draft to yourself."}
    now = time.time()
    while _sent and now - _sent[0] > 3600:
        _sent.pop(0)
    if len(_sent) >= 20:
        return {"ok": False, "error": "Hourly test-send limit reached (20)."}
    to = os.environ["SELF_EMAIL"]
    msg = EmailMessage()
    msg["From"] = os.environ["SMTP_USER"]
    msg["To"] = to
    msg["Subject"] = f"[TEST] {subject}"
    msg.set_content(f"[Test send from CommonGround. In real use this would go to: {intended_to or 'n/a'}]\n\n{body}")
    with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "465")), context=ssl.create_default_context(),
                          timeout=30) as s:
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        s.send_message(msg)
    _sent.append(now)
    return {"ok": True, "delivered_to": masked_self(), "message_id": msg.get("Message-ID")}
