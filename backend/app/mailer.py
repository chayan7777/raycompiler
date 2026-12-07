"""Email delivery helper for forgotten password recovery."""

from email.message import EmailMessage
import smtplib
from typing import Optional

from .config import BASE_DIR, Settings, settings


def send_password_email(
    to_email: str,
    username: str,
    name: str,
    password: str,
    cfg: Settings = settings,
) -> tuple[str, Optional[str]]:
    """Send account password to registered email via SMTP, or log locally if unconfigured.

    Returns (delivery_mode, preview_password) where delivery_mode is 'smtp' or 'local_preview'.
    """
    sender = cfg.smtp_from or cfg.smtp_user or "no-reply@raycompiler.local"
    subject = "Ray Compiler — Your Account Password"
    body = (
        f"Hello {name or username},\n\n"
        f"We received a Forgot Password request for your Ray Compiler account (@{username}).\n\n"
        f"Your new password / passkey is:\n"
        f"    {password}\n\n"
        "Use this password along with your username to sign in, then update it anytime from User Profile.\n\n"
        "— Ray Compiler\n"
    )

    if cfg.smtp_host and cfg.smtp_user and cfg.smtp_password:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = to_email
        msg.set_content(body)

        if cfg.smtp_port == 465:
            with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=15) as server:
                server.login(cfg.smtp_user, cfg.smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.login(cfg.smtp_user, cfg.smtp_password)
                server.send_message(msg)
        return "smtp", None

    # Local fallback spool when SMTP credentials are not configured in backend/.env.
    spool_path = BASE_DIR / ".mail_outbox.log"
    try:
        with spool_path.open("a", encoding="utf-8") as fh:
            fh.write(f"=== To: {to_email} | Subject: {subject} ===\n{body}\n")
    except OSError:
        pass
    return "local_preview", password
