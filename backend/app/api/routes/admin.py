from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles, user_to_dict
from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import get_db
from app.models import AuditLog, BackgroundJob, Notification, Role, SystemSetting, User
from app.risk.scorer import DEFAULT_WEIGHTS
from app.schemas.schemas import SettingsUpdateRequest, UserUpdateAdminRequest
from app.services.audit import log_audit

router = APIRouter(tags=["Admin, Notifications, Audit & Health"])


# ---------- Health ----------
@router.get("/health")
def health_check():
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "demo_mode": settings.DEMO_MODE,
    }


@router.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        settings = get_settings()
        return {
            "status": "ok",
            "dialect": "postgresql+postgis" if settings.is_postgres else "sqlite+shapely",
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unreachable: {exc}") from exc


# ---------- Notifications ----------
@router.get("/notifications")
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Notification).filter(
        or_(Notification.user_id == current_user.id, Notification.user_id.is_(None))
    )
    if unread_only:
        q = q.filter(Notification.is_read.is_(False))
    unread_count = (
        db.query(Notification)
        .filter(
            or_(Notification.user_id == current_user.id, Notification.user_id.is_(None)),
            Notification.is_read.is_(False),
        )
        .count()
    )
    items = q.order_by(Notification.created_at.desc()).limit(limit).all()
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "severity": n.severity,
                "entity_type": n.entity_type,
                "entity_id": n.entity_id,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in items
        ],
    }


@router.put("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    n = db.get(Notification, notification_id)
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if n.user_id and n.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to modify this notification.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


@router.put("/notifications/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    db.query(Notification).filter(
        or_(Notification.user_id == current_user.id, Notification.user_id.is_(None)),
        Notification.is_read.is_(False),
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read."}


# ---------- Audit Logs ----------
@router.get("/audit-logs")
def list_audit_logs(
    action: Optional[str] = None,
    resource_type: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action == action.upper())
    if resource_type:
        q = q.filter(AuditLog.resource_type == resource_type.upper())
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                AuditLog.actor_email.ilike(like),
                AuditLog.action.ilike(like),
                AuditLog.summary.ilike(like),
            )
        )
    total = q.count()
    items = q.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": a.id,
                "actor_email": a.actor_email,
                "actor_role": a.actor_role,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id,
                "summary": a.summary,
                "details": a.details,
                "ip_address": a.ip_address,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in items
        ],
    }


# ---------- Users ----------
@router.get("/users")
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    users = db.query(User).order_by(User.created_at.asc()).all()
    return {"total": len(users), "items": [user_to_dict(u) for u in users]}


@router.put("/users/{user_id}")
def update_user(
    user_id: str,
    payload: UserUpdateAdminRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.department is not None:
        user.department = payload.department.strip()
    if payload.phone is not None:
        user.phone = payload.phone.strip()
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.role is not None:
        role = db.query(Role).filter(Role.name == payload.role).first()
        if not role:
            role = Role(name=payload.role, description=f"{payload.role} role")
            db.add(role)
            db.flush()
        user.role_id = role.id
    if payload.reset_password:
        user.password_hash = hash_password(payload.reset_password)

    log_audit(
        db,
        action="USER_UPDATED",
        resource_type="USER",
        resource_id=user.id,
        summary=f"Admin updated user {user.email}.",
        actor=admin,
    )
    db.commit()
    db.refresh(user)
    return user_to_dict(user)


# ---------- Settings ----------
@router.get("/settings")
def get_system_settings(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    settings = get_settings()
    stored = {s.key: s.value for s in db.query(SystemSetting).all()}
    return {
        "risk_weights": stored.get("risk_weights", DEFAULT_WEIGHTS),
        "boundary_tolerance_m": stored.get("boundary_tolerance_m", {"value": settings.DEFAULT_BOUNDARY_TOLERANCE_M}).get("value", 1.0),
        "proximity_thresholds_m": stored.get("proximity_thresholds_m", {"values": settings.proximity_thresholds_list}).get("values", [5, 10, 25, 50]),
        "demo_mode": stored.get("demo_mode", {"value": settings.DEMO_MODE}).get("value", settings.DEMO_MODE),
        "email_alerts_enabled": stored.get("email_alerts_enabled", {"value": settings.SMTP_ENABLED}).get("value", settings.SMTP_ENABLED),
        "smtp_configured": bool(settings.SMTP_HOST),
        "yolo_model_configured": bool(settings.YOLO_MODEL_PATH),
    }


@router.put("/settings")
def update_system_settings(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
):
    def _upsert(key: str, value: dict, desc: str):
        rec = db.get(SystemSetting, key)
        if rec:
            rec.value = value
            rec.updated_by_id = admin.id
        else:
            db.add(SystemSetting(key=key, value=value, description=desc, updated_by_id=admin.id))

    if payload.risk_weights is not None:
        _upsert("risk_weights", payload.risk_weights.model_dump(), "Risk scoring factor weights")
    if payload.boundary_tolerance_m is not None:
        _upsert("boundary_tolerance_m", {"value": payload.boundary_tolerance_m}, "Default boundary tolerance in metres")
    if payload.proximity_thresholds_m is not None:
        _upsert("proximity_thresholds_m", {"values": sorted(payload.proximity_thresholds_m)}, "Boundary proximity warning thresholds")
    if payload.demo_mode is not None:
        _upsert("demo_mode", {"value": payload.demo_mode}, "Demo mode indicator toggle")
    if payload.email_alerts_enabled is not None:
        _upsert("email_alerts_enabled", {"value": payload.email_alerts_enabled}, "SMTP alert toggle")

    log_audit(
        db,
        action="SETTINGS_UPDATED",
        resource_type="SYSTEM_SETTING",
        summary="Administrator updated TerraWatch system settings.",
        details=payload.model_dump(exclude_none=True),
        actor=admin,
    )
    db.commit()
    return get_system_settings(db, admin)


# ---------- Background Jobs ----------
@router.get("/jobs/{job_id}")
def get_job_status(job_id: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    job = db.get(BackgroundJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return {
        "id": job.id,
        "job_type": job.job_type,
        "status": job.status,
        "progress_pct": job.progress_pct,
        "message": job.message,
        "result": job.result,
        "error_message": job.error_message,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }
