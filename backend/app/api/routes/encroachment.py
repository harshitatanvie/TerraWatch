from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.security import safe_resolve_child, sanitize_filename
from app.database.session import SessionLocal, get_db
from app.models import (
    CaseEvidence,
    CaseHistory,
    EncroachmentCase,
    LandParcel,
    User,
)
from app.schemas.schemas import (
    CaseAssignRequest,
    CaseStatusUpdateRequest,
    EncroachmentAnalyzeRequest,
)
from app.services.analysis import run_encroachment_analysis_and_persist
from app.services.audit import log_audit
from app.services.jobs import create_job, update_job
from app.services.notifications import create_notification

router = APIRouter(prefix="/encroachment", tags=["Encroachment Detection & Cases"])


def _case_to_dict(c: EncroachmentCase, include_details: bool = False) -> dict:
    data = {
        "id": c.id,
        "case_code": c.case_code,
        "parcel_id": c.parcel_id,
        "parcel_code": c.parcel.parcel_code if c.parcel else None,
        "parcel_name": c.parcel.name if c.parcel else None,
        "district": c.parcel.district if c.parcel else None,
        "ownership_category": c.parcel.ownership_category if c.parcel else None,
        "building_id": c.building_id,
        "building_code": c.building.building_code if c.building else None,
        "building_change_status": c.building.change_status if c.building else None,
        "assigned_officer_id": c.assigned_officer_id,
        "assigned_officer_name": c.assigned_officer.full_name if c.assigned_officer else None,
        "intersection_type": c.intersection_type,
        "overlap_area_sqm": c.overlap_area_sqm,
        "building_area_sqm": c.building_area_sqm,
        "overlap_percentage": c.overlap_percentage,
        "boundary_distance_m": c.boundary_distance_m,
        "boundary_tolerance_m": c.boundary_tolerance_m,
        "overlap_geom_geojson": c.overlap_geom_geojson,
        "centroid_lat": c.centroid_lat,
        "centroid_lon": c.centroid_lon,
        "detection_confidence": c.detection_confidence,
        "risk_score": c.risk_score,
        "risk_category": c.risk_category,
        "status": c.status,
        "detection_date": c.detection_date,
        "officer_remarks": c.officer_remarks,
        "decision_reason": c.decision_reason,
        "verification_reference": c.verification_reference,
        "legal_disclaimer": c.legal_disclaimer,
        "is_demo": c.is_demo,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }
    if include_details:
        data["parcel_geom_geojson"] = c.parcel.geom_geojson if c.parcel else None
        data["building_geom_geojson"] = c.building.geom_geojson if c.building else None
        data["historical_image_id"] = c.historical_image_id
        data["recent_image_id"] = c.recent_image_id
        if c.risk_assessment:
            data["risk_assessment"] = {
                "total_score": c.risk_assessment.total_score,
                "risk_category": c.risk_assessment.risk_category,
                "is_provisional": c.risk_assessment.is_provisional,
                "data_quality_label": c.risk_assessment.data_quality_label,
                "weights": c.risk_assessment.weights,
                "factors": c.risk_assessment.factors,
                "explanation": c.risk_assessment.explanation,
                "formula_version": c.risk_assessment.formula_version,
            }
        data["evidence"] = [
            {
                "id": e.id,
                "filename": e.filename,
                "content_type": e.content_type,
                "file_size_bytes": e.file_size_bytes,
                "evidence_type": e.evidence_type,
                "caption": e.caption,
                "download_url": f"/api/encroachment/cases/{c.id}/evidence/{e.id}",
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in sorted(c.evidence_items, key=lambda x: x.created_at or datetime.min, reverse=True)
        ]
        data["history"] = [
            {
                "id": h.id,
                "actor_name": h.actor_name,
                "action": h.action,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "remarks": h.remarks,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in sorted(c.history, key=lambda x: x.created_at or datetime.min, reverse=True)
        ]
    return data


def _bg_run_analysis(job_id: str, payload_dict: dict, actor_id: str):
    db = SessionLocal()
    try:
        update_job(db, job_id, "RUNNING", 25, "Running spatial polygon intersections...")
        actor = db.get(User, actor_id)
        result = run_encroachment_analysis_and_persist(
            db,
            parcel_ids=payload_dict.get("parcel_ids"),
            boundary_tolerance_m=payload_dict.get("boundary_tolerance_m", 1.0),
            proximity_threshold_m=payload_dict.get("proximity_threshold_m", 10.0),
            include_proximity_alerts=payload_dict.get("include_proximity_alerts", False),
            actor=actor,
        )
        update_job(db, job_id, "COMPLETED", 100, "Spatial encroachment analysis complete.", result=result)
    except Exception as exc:
        update_job(db, job_id, "FAILED", 100, "Analysis failed.", error_message=str(exc))
    finally:
        db.close()


@router.post("/analyze")
def analyze_encroachments(
    payload: EncroachmentAnalyzeRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    if payload.async_mode:
        job = create_job(
            db,
            job_type="SPATIAL_ANALYSIS",
            message="Queued spatial encroachment analysis job.",
            created_by_id=current_user.id,
        )
        background_tasks.add_task(_bg_run_analysis, job.id, payload.model_dump(), current_user.id)
        return {"job_id": job.id, "status": job.status, "message": "Analysis queued in background."}

    result = run_encroachment_analysis_and_persist(
        db,
        parcel_ids=payload.parcel_ids,
        boundary_tolerance_m=payload.boundary_tolerance_m,
        proximity_threshold_m=payload.proximity_threshold_m,
        include_proximity_alerts=payload.include_proximity_alerts,
        actor=current_user,
    )
    return result


@router.get("/cases")
def list_cases(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    risk_category: Optional[str] = None,
    district: Optional[str] = None,
    parcel_id: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = Query(default="risk_score", pattern="^(risk_score|overlap_area_sqm|created_at|case_code)$"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = (
        db.query(EncroachmentCase)
        .options(
            joinedload(EncroachmentCase.parcel),
            joinedload(EncroachmentCase.building),
            joinedload(EncroachmentCase.assigned_officer),
        )
        .join(LandParcel, EncroachmentCase.parcel_id == LandParcel.id)
    )
    if status_filter:
        q = q.filter(EncroachmentCase.status == status_filter.upper())
    if risk_category:
        q = q.filter(EncroachmentCase.risk_category == risk_category.upper())
    if district:
        q = q.filter(LandParcel.district == district)
    if parcel_id:
        q = q.filter(EncroachmentCase.parcel_id == parcel_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                EncroachmentCase.case_code.ilike(like),
                LandParcel.parcel_code.ilike(like),
                LandParcel.name.ilike(like),
                LandParcel.district.ilike(like),
            )
        )

    total = q.count()
    sort_col = getattr(EncroachmentCase, sort_by)
    q = q.order_by(sort_col.desc() if sort_dir == "desc" else sort_col.asc())
    items = q.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_case_to_dict(c, include_details=False) for c in items],
    }


@router.get("/cases/geojson")
def cases_geojson(
    risk_category: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(EncroachmentCase).options(
        joinedload(EncroachmentCase.parcel), joinedload(EncroachmentCase.building)
    )
    if risk_category:
        q = q.filter(EncroachmentCase.risk_category == risk_category.upper())
    if status_filter:
        q = q.filter(EncroachmentCase.status == status_filter.upper())
    cases = q.all()
    features = []
    for c in cases:
        geom = c.overlap_geom_geojson or {
            "type": "Point",
            "coordinates": [c.centroid_lon, c.centroid_lat],
        }
        features.append(
            {
                "type": "Feature",
                "id": c.id,
                "geometry": geom,
                "properties": _case_to_dict(c, include_details=False),
            }
        )
    return {"type": "FeatureCollection", "features": features}


@router.get("/cases/{case_id}")
def get_case(case_id: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    case = (
        db.query(EncroachmentCase)
        .options(
            joinedload(EncroachmentCase.parcel),
            joinedload(EncroachmentCase.building),
            joinedload(EncroachmentCase.assigned_officer),
            joinedload(EncroachmentCase.risk_assessment),
            joinedload(EncroachmentCase.evidence_items),
            joinedload(EncroachmentCase.history),
        )
        .filter(or_(EncroachmentCase.id == case_id, EncroachmentCase.case_code == case_id))
        .first()
    )
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    return _case_to_dict(case, include_details=True)


@router.put("/cases/{case_id}/status")
def update_case_status(
    case_id: str,
    payload: CaseStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    case = db.get(EncroachmentCase, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    if payload.status in ("DISMISSED", "RESOLVED") and not (payload.decision_reason and payload.decision_reason.strip()):
        raise HTTPException(
            status_code=400,
            detail=f"A documented reason is required when marking a case as {payload.status}.",
        )

    prev = case.status
    case.status = payload.status
    if payload.officer_remarks is not None:
        case.officer_remarks = payload.officer_remarks.strip()
    if payload.decision_reason is not None:
        case.decision_reason = payload.decision_reason.strip()
    if payload.verification_reference is not None:
        case.verification_reference = payload.verification_reference.strip()

    db.add(
        CaseHistory(
            case_id=case.id,
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            action="STATUS_UPDATED",
            from_status=prev,
            to_status=payload.status,
            remarks=payload.decision_reason or payload.officer_remarks or f"Status changed to {payload.status}.",
        )
    )
    log_audit(
        db,
        action="CASE_STATUS_UPDATED",
        resource_type="ENCROACHMENT_CASE",
        resource_id=case.id,
        summary=f"Case {case.case_code} status changed {prev} → {payload.status}.",
        details={"reason": payload.decision_reason, "verification_reference": payload.verification_reference},
        actor=current_user,
    )
    if case.assigned_officer_id and case.assigned_officer_id != current_user.id:
        create_notification(
            db,
            title=f"Case {case.case_code} Updated",
            message=f"Status changed from {prev} to {payload.status} by {current_user.full_name}.",
            severity="INFO",
            user_id=case.assigned_officer_id,
            entity_type="CASE",
            entity_id=case.id,
        )
    db.commit()
    return get_case(case.id, db, current_user)


@router.post("/cases/{case_id}/assign")
def assign_case_officer(
    case_id: str,
    payload: CaseAssignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    case = db.get(EncroachmentCase, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    officer = db.get(User, payload.officer_id)
    if not officer or not officer.is_active:
        raise HTTPException(status_code=404, detail="Assigned officer not found or inactive.")

    case.assigned_officer_id = officer.id
    if case.status == "NEW":
        case.status = "UNDER_REVIEW"
    db.add(
        CaseHistory(
            case_id=case.id,
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            action="OFFICER_ASSIGNED",
            from_status=None,
            to_status=case.status,
            remarks=f"Assigned to {officer.full_name}. {payload.remarks or ''}".strip(),
        )
    )
    log_audit(
        db,
        action="CASE_ASSIGNED",
        resource_type="ENCROACHMENT_CASE",
        resource_id=case.id,
        summary=f"Assigned case {case.case_code} to {officer.full_name}.",
        actor=current_user,
    )
    create_notification(
        db,
        title=f"New Case Assigned: {case.case_code}",
        message=f"You have been assigned to review {case.case_code} (risk {case.risk_score:.1f}/100).",
        severity="WARNING" if case.risk_category in ("HIGH", "CRITICAL") else "INFO",
        user_id=officer.id,
        entity_type="CASE",
        entity_id=case.id,
        send_email_to=officer.email,
    )
    db.commit()
    return get_case(case.id, db, current_user)


@router.post("/cases/{case_id}/evidence", status_code=status.HTTP_201_CREATED)
async def upload_case_evidence(
    case_id: str,
    file: UploadFile = File(...),
    evidence_type: str = Form(default="FIELD_PHOTO"),
    caption: str = Form(default=""),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    case = db.get(EncroachmentCase, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    settings = get_settings()
    allowed_ext = {".png", ".jpg", ".jpeg", ".pdf", ".tif", ".tiff", ".csv", ".txt", ".geojson", ".json"}
    ext = Path(file.filename or "").suffix.lower()
    if ext not in allowed_ext:
        raise HTTPException(status_code=400, detail=f"Evidence file extension '{ext}' is not allowed.")

    content = await file.read()
    if not content or len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=400, detail="Invalid evidence file size.")

    safe_name = sanitize_filename(file.filename or "evidence.bin")
    stamp = int(datetime.now(timezone.utc).timestamp() * 1000)
    stored_path = safe_resolve_child(settings.storage_path / "evidence", f"{case.case_code}_{stamp}_{safe_name}")
    stored_path.write_bytes(content)

    ev = CaseEvidence(
        case_id=case.id,
        filename=safe_name,
        stored_path=str(stored_path),
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(content),
        evidence_type=evidence_type,
        caption=caption.strip(),
        uploaded_by_id=current_user.id,
    )
    db.add(ev)
    db.add(
        CaseHistory(
            case_id=case.id,
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            action="EVIDENCE_UPLOADED",
            remarks=f"Uploaded {evidence_type}: {safe_name}",
        )
    )
    log_audit(
        db,
        action="CASE_EVIDENCE_UPLOADED",
        resource_type="ENCROACHMENT_CASE",
        resource_id=case.id,
        summary=f"Uploaded evidence '{safe_name}' to {case.case_code}.",
        actor=current_user,
    )
    db.commit()
    db.refresh(ev)
    return {
        "id": ev.id,
        "filename": ev.filename,
        "evidence_type": ev.evidence_type,
        "caption": ev.caption,
        "file_size_bytes": ev.file_size_bytes,
        "download_url": f"/api/encroachment/cases/{case.id}/evidence/{ev.id}",
    }


@router.get("/cases/{case_id}/evidence/{evidence_id}")
def download_case_evidence(
    case_id: str,
    evidence_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    ev = (
        db.query(CaseEvidence)
        .filter(CaseEvidence.id == evidence_id, CaseEvidence.case_id == case_id)
        .first()
    )
    if not ev or not Path(ev.stored_path).exists():
        raise HTTPException(status_code=404, detail="Evidence file not found.")
    return FileResponse(ev.stored_path, filename=ev.filename, media_type=ev.content_type)
