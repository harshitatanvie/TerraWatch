import logging
import smtplib
from email.message import EmailMessage
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Notification

logger = logging.getLogger("terrawatch.notifications")


def create_notification(
    db: Session,
    title: str,
    message: str,
    severity: str = "INFO",
    user_id: Optional[str] = None,
    entity_type: str = "",
    entity_id: str = "",
    send_email_to: Optional[str] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        severity=severity,
        entity_type=entity_type,
        entity_id=str(entity_id),
        is_read=False,
    )
    db.add(notif)
    db.flush()
    if send_email_to:
        send_smtp_alert(send_email_to, f"[TerraWatch {severity}] {title}", message)
    return notif


def send_smtp_alert(recipient: str, subject: str, body: str) -> bool:
    settings = get_settings()
    if not settings.SMTP_ENABLED or not settings.SMTP_HOST:
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.SMTP_FROM_EMAIL
        msg["To"] = recipient
        msg.set_content(body)
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
            if settings.SMTP_USE_TLS:
                smtp.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            smtp.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("SMTP alert delivery failed: %s", exc)
        return False
