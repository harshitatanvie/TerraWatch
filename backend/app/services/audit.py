from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models import AuditLog, User


def log_audit(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: str = "",
    summary: str = "",
    details: Optional[dict[str, Any]] = None,
    actor: Optional[User] = None,
    actor_email: str = "system",
    actor_role: str = "SYSTEM",
    ip_address: str = "",
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else actor_email,
        actor_role=actor.role.name if (actor and actor.role) else actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        summary=summary,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    db.flush()
    return entry
