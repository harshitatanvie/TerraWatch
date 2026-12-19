from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.security import safe_resolve_child, sanitize_filename
from app.database.session import get_db
from app.geospatial.parsers import parse_vector_upload
from app.models import AuditLog, LandOwnershipRecord, LandParcel, RestrictedZone, User
from app.schemas.schemas import ParcelUpdateRequest
from app.services.audit import log_audit

router = APIRouter(prefix="/parcels", tags=["Land Parcels"])


def _parcel_to_dict(p: LandParcel, include_geometry: bool = False) -> dict:
    data = {
        "id": p.id,
        "parcel_code": p.parcel_code,
        "name": p.name,
        "ownership_category": p.ownership_category,
        "state": p.state,
        "district": p.district,
        "locality": p.locality,
        "centroid_lat": p.centroid_lat,
        "centroid_lon": p.centroid_lon,
        "area_sqm": p.area_sqm,
        "perimeter_m": p.perimeter_m,
        "projected_crs": p.projected_crs,
        "source_crs": p.source_crs,
        "bbox": p.bbox,
        "uploaded_filename": p.uploaded_filename,
        "verification_status": p.verification_status,
        "description": p.description,
        "is_demo": p.is_demo,
        "version": p.version,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }
    if include_geometry:
        data["geom_geojson"] = p.geom_geojson
    return data


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_parcel_boundary(
    file: UploadFile = File(...),
    parcel_code: Optional[str] = Form(default=None),
    name: Optional[str] = Form(default=None),
    ownership_category: str = Form(default="GOVERNMENT_LAND"),
    state: str = Form(default="Sample State"),
    district: str = Form(default="Central District"),
    locality: str = Form(default=""),
    verification_status: str = Form(default="UNVERIFIED"),
    description: str = Form(default=""),
    source_crs: str = Form(default="EPSG:4326"),
    is_demo: bool = Form(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    try:
        features = parse_vector_upload(file.filename, content, default_crs=source_crs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "INVALID_VECTOR_FILE", "message": str(exc)}) from exc

    safe_name = sanitize_filename(file.filename)
    save_path = safe_resolve_child(settings.storage_path / "uploads", f"{int(datetime_ts())}_{safe_name}")
    save_path.write_bytes(content)

    created = []
    skipped_duplicates = []
    base_count = db.query(LandParcel).count()

    for idx, feat in enumerate(features):
        props = feat["properties"]
        meta = feat["geometry_meta"]

        # Duplicate geometry check
        dup = db.query(LandParcel).filter(LandParcel.geom_hash == meta["geom_hash"]).first()
        if dup:
            skipped_duplicates.append({"existing_parcel_code": dup.parcel_code, "name": dup.name})
            continue

        base_count += 1
        code = (
            (parcel_code.strip() if (parcel_code and len(features) == 1) else None)
            or str(props.get("parcel_code") or props.get("parcel_id") or "").strip()
            or f"GOV-{base_count:03d}"
        )
        # Ensure unique parcel_code
        while db.query(LandParcel).filter(LandParcel.parcel_code == code).first():
            base_count += 1
            code = f"GOV-{base_count:03d}"

        p_name = (
            (name.strip() if (name and len(features) == 1) else None)
            or str(props.get("name") or props.get("title") or "").strip()
            or f"Uploaded Parcel {code}"
        )
        p_cat = str(props.get("ownership_category") or ownership_category).upper()
        p_state = str(props.get("state") or state)
        p_district = str(props.get("district") or district)
        p_locality = str(props.get("locality") or locality)
        p_desc = str(props.get("description") or description)

        parcel = LandParcel(
            parcel_code=code,
            name=p_name,
            ownership_category=p_cat,
            state=p_state,
            district=p_district,
            locality=p_locality,
            centroid_lat=meta["centroid_lat"],
            centroid_lon=meta["centroid_lon"],
            area_sqm=meta["area_sqm"],
            perimeter_m=meta["perimeter_m"],
            projected_crs=meta["projected_crs"],
            source_crs=meta["source_crs"],
            geom_wkt=meta["geom_wkt"],
            geom_geojson=meta["geom_geojson"],
            geom_hash=meta["geom_hash"],
            bbox=meta["bbox"],
            uploaded_filename=safe_name,
            uploaded_by_id=current_user.id,
            verification_status=verification_status.upper(),
            description=p_desc,
            is_demo=is_demo,
        )
        db.add(parcel)
        db.flush()
        db.add(
            LandOwnershipRecord(
                parcel_id=parcel.id,
                reference_number=f"REC-{code}",
                owner_authority=str(props.get("owner_authority") or "Government Revenue Authority (Pending Verification)"),
                record_type="UPLOADED_BOUNDARY",
                notes="Boundary uploaded via TerraWatch portal; official deed verification pending.",
                is_verified=(verification_status.upper() == "VERIFIED"),
                is_demo=is_demo,
            )
        )
        out = _parcel_to_dict(parcel, include_geometry=True)
        out["validation_notes"] = meta["validation_notes"]
        out["had_self_intersection"] = meta["had_self_intersection"]
        created.append(out)

    log_audit(
        db,
        action="PARCEL_UPLOADED",
        resource_type="LAND_PARCEL",
        summary=f"Uploaded {safe_name}: created {len(created)} parcel(s), skipped {len(skipped_duplicates)} duplicate(s).",
        details={"filename": safe_name, "created_codes": [c["parcel_code"] for c in created]},
        actor=current_user,
    )
    db.commit()

    return {
        "created_count": len(created),
        "skipped_duplicates_count": len(skipped_duplicates),
        "skipped_duplicates": skipped_duplicates,
        "parcels": created,
    }


def datetime_ts() -> float:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).timestamp()


@router.get("")
def list_parcels(
    search: Optional[str] = None,
    district: Optional[str] = None,
    category: Optional[str] = None,
    verification_status: Optional[str] = None,
    include_geometry: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(LandParcel)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                LandParcel.parcel_code.ilike(like),
                LandParcel.name.ilike(like),
                LandParcel.locality.ilike(like),
                LandParcel.district.ilike(like),
            )
        )
    if district:
        q = q.filter(LandParcel.district == district)
    if category:
        q = q.filter(LandParcel.ownership_category == category)
    if verification_status:
        q = q.filter(LandParcel.verification_status == verification_status)

    total = q.count()
    items = (
        q.order_by(LandParcel.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_parcel_to_dict(p, include_geometry=include_geometry) for p in items],
    }


@router.get("/restricted-zones")
def list_restricted_zones(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    zones = db.query(RestrictedZone).all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": z.id,
                "geometry": z.geom_geojson,
                "properties": {
                    "zone_code": z.zone_code,
                    "name": z.name,
                    "zone_type": z.zone_type,
                    "restriction_level": z.restriction_level,
                    "area_sqm": z.area_sqm,
                    "district": z.district,
                    "description": z.description,
                    "is_demo": z.is_demo,
                },
            }
            for z in zones
        ],
    }


@router.get("/geojson/all")
def parcels_geojson(
    district: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(LandParcel)
    if district:
        q = q.filter(LandParcel.district == district)
    if category:
        q = q.filter(LandParcel.ownership_category == category)
    parcels = q.all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": p.id,
                "geometry": p.geom_geojson,
                "properties": _parcel_to_dict(p, include_geometry=False),
            }
            for p in parcels
        ],
    }


@router.get("/{parcel_id}")
def get_parcel(
    parcel_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    parcel = (
        db.query(LandParcel)
        .filter(or_(LandParcel.id == parcel_id, LandParcel.parcel_code == parcel_id))
        .first()
    )
    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found.")
    data = _parcel_to_dict(parcel, include_geometry=True)
    data["ownership_records"] = [
        {
            "id": r.id,
            "reference_number": r.reference_number,
            "owner_authority": r.owner_authority,
            "record_type": r.record_type,
            "effective_date": r.effective_date,
            "notes": r.notes,
            "is_verified": r.is_verified,
        }
        for r in parcel.ownership_records
    ]
    data["cases_count"] = len(parcel.cases)
    history = (
        db.query(AuditLog)
        .filter(AuditLog.resource_type == "LAND_PARCEL", AuditLog.resource_id == parcel.id)
        .order_by(AuditLog.created_at.desc())
        .limit(20)
        .all()
    )
    data["history"] = [
        {
            "id": h.id,
            "action": h.action,
            "actor_email": h.actor_email,
            "summary": h.summary,
            "created_at": h.created_at.isoformat() if h.created_at else None,
        }
        for h in history
    ]
    return data


@router.get("/{parcel_id}/geometry")
def get_parcel_geometry(
    parcel_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    parcel = (
        db.query(LandParcel)
        .filter(or_(LandParcel.id == parcel_id, LandParcel.parcel_code == parcel_id))
        .first()
    )
    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found.")
    return {
        "type": "Feature",
        "id": parcel.id,
        "geometry": parcel.geom_geojson,
        "properties": {
            "parcel_code": parcel.parcel_code,
            "name": parcel.name,
            "ownership_category": parcel.ownership_category,
            "area_sqm": parcel.area_sqm,
            "projected_crs": parcel.projected_crs,
            "verification_status": parcel.verification_status,
            "is_demo": parcel.is_demo,
        },
    }


@router.put("/{parcel_id}")
def update_parcel(
    parcel_id: str,
    payload: ParcelUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    parcel = db.get(LandParcel, parcel_id)
    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found.")
    changes = payload.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(parcel, k, v)
    parcel.version += 1
    log_audit(
        db,
        action="PARCEL_UPDATED",
        resource_type="LAND_PARCEL",
        resource_id=parcel.id,
        summary=f"Updated parcel {parcel.parcel_code} (v{parcel.version}).",
        details=changes,
        actor=current_user,
    )
    db.commit()
    db.refresh(parcel)
    return _parcel_to_dict(parcel, include_geometry=True)


@router.delete("/{parcel_id}")
def delete_parcel(
    parcel_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN")),
):
    parcel = db.get(LandParcel, parcel_id)
    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found.")
    code = parcel.parcel_code
    db.delete(parcel)
    log_audit(
        db,
        action="PARCEL_DELETED",
        resource_type="LAND_PARCEL",
        resource_id=parcel_id,
        summary=f"Deleted parcel {code}.",
        actor=current_user,
    )
    db.commit()
    return {"message": f"Parcel {code} deleted."}
