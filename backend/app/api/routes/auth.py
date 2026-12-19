from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles, user_to_dict
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.database.session import get_db
from app.models import RefreshToken, Role, User
from app.schemas.schemas import (
    LoginRequest,
    PasswordChangeRequest,
    ProfileUpdateRequest,
    RefreshRequest,
    RegisterRequest,
)
from app.services.audit import log_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(
            db,
            action="LOGIN_FAILED",
            resource_type="AUTH",
            summary=f"Failed login attempt for {payload.email}",
            actor_email=payload.email,
            actor_role="UNKNOWN",
            ip_address=request.client.host if request.client else "",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ACCOUNT_DISABLED", "message": "Account has been deactivated."},
        )

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    user.last_login_at = datetime.now(timezone.utc)
    role_name = user.role.name if user.role else "VIEWER"
    access_token = create_access_token(user.id, role_name, user.email)
    refresh_token, expires_at = create_refresh_token(user.id)

    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=expires_at,
        )
    )
    log_audit(
        db,
        action="LOGIN_SUCCESS",
        resource_type="AUTH",
        resource_id=user.id,
        summary=f"User {user.email} ({role_name}) signed in.",
        actor=user,
        ip_address=request.client.host if request.client else "",
    )
    db.commit()

    settings = get_settings()
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": user_to_dict(user),
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_EXISTS", "message": f"User with email '{email}' already exists."},
        )

    role = db.query(Role).filter(Role.name == payload.role).first()
    if not role:
        role = Role(name=payload.role, description=f"{payload.role} role")
        db.add(role)
        db.flush()

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        department=payload.department.strip(),
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    log_audit(
        db,
        action="USER_REGISTERED",
        resource_type="USER",
        resource_id=user.id,
        summary=f"Admin created user {user.email} with role {role.name}.",
        actor=admin,
        ip_address=request.client.host if request.client else "",
    )
    db.commit()
    db.refresh(user)
    return user_to_dict(user)


@router.post("/refresh")
def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_refresh_token(payload.refresh_token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_REFRESH_TOKEN", "message": str(exc)},
        ) from exc

    tok_hash = hash_token(payload.refresh_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == tok_hash).first()
    if not stored or stored.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "REFRESH_REVOKED", "message": "Refresh token has been revoked or rotated."},
        )

    exp = stored.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "REFRESH_EXPIRED", "message": "Refresh token has expired."},
        )

    user = db.get(User, decoded.get("sub"))
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_INACTIVE", "message": "User is no longer active."},
        )

    # Rotate refresh token
    stored.revoked_at = datetime.now(timezone.utc)
    role_name = user.role.name if user.role else "VIEWER"
    new_access = create_access_token(user.id, role_name, user.email)
    new_refresh, new_expires = create_refresh_token(user.id)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(new_refresh),
            expires_at=new_expires,
        )
    )
    db.commit()

    settings = get_settings()
    return {
        "access_token": new_access,
        "refresh_token": new_refresh,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": user_to_dict(user),
    }


@router.post("/logout")
def logout(
    payload: RefreshRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    if payload and payload.refresh_token:
        tok_hash = hash_token(payload.refresh_token)
        stored = db.query(RefreshToken).filter(RefreshToken.token_hash == tok_hash).first()
        if stored:
            stored.revoked_at = now
    else:
        db.query(RefreshToken).filter(
            RefreshToken.user_id == current_user.id, RefreshToken.revoked_at.is_(None)
        ).update({"revoked_at": now})
    log_audit(
        db,
        action="LOGOUT",
        resource_type="AUTH",
        resource_id=current_user.id,
        summary=f"User {current_user.email} logged out.",
        actor=current_user,
    )
    db.commit()
    return {"message": "Successfully logged out."}


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return user_to_dict(current_user)


@router.put("/me")
def update_me(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.department is not None:
        current_user.department = payload.department.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone.strip()
    log_audit(
        db,
        action="PROFILE_UPDATED",
        resource_type="USER",
        resource_id=current_user.id,
        summary=f"User {current_user.email} updated profile.",
        actor=current_user,
    )
    db.commit()
    db.refresh(current_user)
    return user_to_dict(current_user)


@router.post("/change-password")
def change_password(
    payload: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "WRONG_PASSWORD", "message": "Current password is incorrect."},
        )
    current_user.password_hash = hash_password(payload.new_password)
    # Revoke active refresh tokens on password change
    db.query(RefreshToken).filter(
        RefreshToken.user_id == current_user.id, RefreshToken.revoked_at.is_(None)
    ).update({"revoked_at": datetime.now(timezone.utc)})
    log_audit(
        db,
        action="PASSWORD_CHANGED",
        resource_type="AUTH",
        resource_id=current_user.id,
        summary=f"User {current_user.email} changed password.",
        actor=current_user,
    )
    db.commit()
    return {"message": "Password changed successfully. Please sign in again on other devices."}
