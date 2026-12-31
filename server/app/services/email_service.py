"""Non-blocking SMTP email delivery service for HALO verification OTPs and security notices.

Notes for beginners:
- Python's built-in ``smtplib`` is synchronous, so we run it inside
  ``asyncio.to_thread()`` to avoid blocking FastAPI's async event loop.
- If ``SMTP_HOST`` is left blank while ``SMTP_USER``/``SMTP_PASSWORD`` are set
  (common Gmail App Password setup), it automatically uses ``smtp.gmail.com``.
- OTP codes, passwords, and SMTP secrets are NEVER written to logs.
"""

from __future__ import annotations

import asyncio
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("halo.email")


def _resolved_smtp_config() -> tuple[str, int, str, str, str] | None:
    user = (settings.smtp_user or "").strip()
    password = (settings.smtp_password or "").strip()
    host = (settings.smtp_host or "").strip()
    if not host and user:
        host = "smtp.gmail.com"
    from_email = (settings.smtp_from_email or "").strip() or user
    if not host or not user or not password or not from_email:
        return None
    return host, settings.smtp_port, user, password, from_email


def _send_email_sync(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> bool:
    cfg = _resolved_smtp_config()
    if cfg is None:
        logger.warning(
            "SMTP credentials not configured; email delivery skipped.",
            extra={"action": "email.unconfigured"},
        )
        return False

    host, port, user, password, from_email = cfg
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"HALO Healthcare <{from_email}>"
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    context = ssl.create_default_context()
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=context, timeout=15) as server:
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(user, password)
                server.send_message(msg)
        logger.info("Email dispatched successfully", extra={"action": "email.sent"})
        return True
    except Exception as exc:
        logger.error(
            "SMTP email delivery failed",
            extra={"action": "email.failed", "error_type": type(exc).__name__},
        )
        return False


async def send_verification_otp_email(*, to_email: str, full_name: str, otp_code: str) -> bool:
    """Send a 6-digit email verification OTP asynchronously."""
    minutes = settings.otp_expire_minutes
    subject = "Verify your HALO account"
    text_body = (
        f"Hello {full_name},\n\n"
        f"Your HALO email verification code is: {otp_code}\n\n"
        f"This code expires in {minutes} minutes. "
        "If you did not create a HALO account, you can safely ignore this email."
    )
    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 520px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px;">
      <h2 style="color: #0f766e; margin-top: 0;">HALO Email Verification</h2>
      <p>Hello <strong>{full_name}</strong>,</p>
      <p>Use the 6-digit code below to verify your email address and activate your HALO account:</p>
      <div style="font-size: 32px; font-weight: bold; letter-spacing: 8px; text-align: center; padding: 16px; background: #f0fdfa; color: #0f766e; border-radius: 8px; margin: 20px 0;">
        {otp_code}
      </div>
      <p style="color: #475569; font-size: 13px;">This code expires in <strong>{minutes} minutes</strong>. Never share this code with anyone.</p>
      <p style="color: #64748b; font-size: 12px; margin-bottom: 0;">If you did not request this, you can safely ignore this email.</p>
    </div>
    """
    return await asyncio.to_thread(
        _send_email_sync,
        to_email=to_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
    )
