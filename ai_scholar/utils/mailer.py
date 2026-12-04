import logging
import os
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)


def is_configured() -> bool:
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM"))


def send_email(to: str, subject: str, body: str) -> bool:
    """Send a plain-text email through the SMTP server set in SMTP_* env vars.

    Returns False (and logs why) when mail is not configured or sending fails.
    """
    if not is_configured():
        logger.warning("SMTP_HOST/SMTP_FROM not set; email to %s was not sent", to)
        return False

    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    host = os.environ["SMTP_HOST"]
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    try:
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls()
            if user and password:
                server.login(user, password)
            server.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        logger.exception("Could not send email to %s", to)
        return False
