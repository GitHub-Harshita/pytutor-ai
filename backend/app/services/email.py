"""Outgoing email over SMTP (standard library only).

Works with any SMTP account: Gmail with an app password, AWS SES SMTP credentials, Brevo...
Configure SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASSWORD / SMTP_FROM in the environment.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger("app.email")


def configured() -> bool:
    return bool(get_settings().smtp_host)


def send(to: str, subject: str, text: str, html: str | None = None) -> bool:
    """Send one email. Returns False (and logs) on failure; never raises."""
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = s.smtp_from or s.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    try:
        ctx = ssl.create_default_context()
        if s.smtp_port == 465:
            server: smtplib.SMTP = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=15, context=ctx)
        else:
            server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15)
        with server:
            if s.smtp_port != 465:
                server.starttls(context=ctx)
            if s.smtp_user:
                server.login(s.smtp_user, s.smtp_password)
            server.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as e:
        log.error("email failed", extra={"fields": {"error": f"{type(e).__name__}: {e}"}})
        return False


def send_reset_code(to: str, name: str, code: str, minutes: int) -> bool:
    text = (
        f"Hi {name},\n\n"
        f"Your PyTutor AI password reset code is: {code}\n\n"
        f"It works for {minutes} minutes. Enter it on the reset screen to choose a new password.\n"
        "If you didn't ask for this, you can ignore this email; your password stays the same.\n\n"
        "Ms. Aanya, PyTutor AI"
    )
    html = (
        '<div style="font-family:Arial,sans-serif;max-width:460px;margin:auto;color:#1b2550">'
        f"<p>Hi {name},</p><p>Your PyTutor AI password reset code is:</p>"
        '<p style="font-size:32px;font-weight:bold;letter-spacing:8px;background:#f1f3fb;'
        f'padding:14px 20px;border-radius:10px;text-align:center">{code}</p>'
        f"<p>It works for {minutes} minutes. Enter it on the reset screen to choose a new password.</p>"
        '<p style="color:#667">If you didn\'t ask for this, you can ignore this email; your password stays the same.</p>'
        "<p>Ms. Aanya, PyTutor AI</p></div>"
    )
    return send(to, "Your PyTutor AI password reset code", text, html)
