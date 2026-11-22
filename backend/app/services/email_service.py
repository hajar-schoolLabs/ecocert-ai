"""Sends emails through SMTP (settings SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, FROM_EMAIL).

When SMTP is not configured (local development), the email is written to the
backend logs instead, so links can still be tested with "docker compose logs backend".
"""
import smtplib
from email.message import EmailMessage

from loguru import logger

from app.core.config import settings


def smtp_configured() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_USER and settings.FROM_EMAIL)


def send_email(to: str, subject: str, body: str) -> bool:
    """Send a plain-text email. Returns False if it could not be sent; never raises."""
    if not smtp_configured():
        if settings.APP_ENV == "development":
            # Development only: the body can hold a secret link, never log it elsewhere
            logger.info(f"[email not sent: SMTP not configured] To: {to} | {subject}\n{body}")
        else:
            logger.error(f"SMTP is not configured: the email '{subject}' was not sent")
        return False

    message = EmailMessage()
    message["From"] = settings.FROM_EMAIL
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(message)
    except (smtplib.SMTPException, OSError) as error:
        logger.error(f"Could not send the email '{subject}': {error!r}")
        return False
    return True
