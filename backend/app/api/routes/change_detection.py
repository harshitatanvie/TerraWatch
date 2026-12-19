from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.detection.change_engine import (
    compare_building_footprints,
    compute_image_difference_evidence,
)
from app.models import (
    ChangeDetectionResult,
    DetectedBuilding,
    LandParcel,
    SatelliteImage,
    User,
)
from app.schemas.schemas import ChangeDetectionRequest
from app.services.audit import log_audit
from shapely import wkt as shapely_wkt

router = APIRouter(prefix="/change-detection", tags=["Temporal Change Detection"])


def _result_to_dict(c: ChangeDetectionResult) -> dict:
    return {
        "id": c.id,
        "comparison_code": c.comparison_code,
        "parcel_id": c.parcel_id,
        "historical_image_id": c.historical_image_id,
        "recent_image_id": c.recent_image_id,
        "historical_date": c.historical_date,
        "recent_date": c.recent_date,
        "status": c.status,
        "method": c.method,
        "new_buildings_count": c.new_buildings_count,
        "removed_buildings_count": c.removed_buildings_count,
        "modified_buildings_count": c.modified_buildings_count,
        "unchanged_buildings_count": c.unchanged_buildings_count,
        "net_area_change_sqm": c.net_area_change_sqm,
        "pixel_diff_pct": c.pixel_diff_pct,
        "uncertainty_flag": c.uncertainty_flag,
        "uncertainty_reasons": c.uncertainty_reasons,
        "details": c.details,
        "is_demo": c.is_demo,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


@router.get("")
def list_comparisons(
    parcel_id: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(ChangeDetectionResult)
    if parcel_id:
        q = q.filter(ChangeDetectionResult.parcel_id == parcel_id)
    total = q.count()
    items = q.order_by(ChangeDetectionResult.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [_result_to_dict(i) for i in items]}


@router.post("/run", status_code=status.HTTP_201_CREATED)
def run_change_detection(
    payload: ChangeDetectionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    parcel = db.get(LandParcel, payload.parcel_id) if payload.parcel_id else None
    hist_img = db.get(SatelliteImage, payload.historical_image_id) if payload.historical_image_id else None
    recent_img = db.get(SatelliteImage, payload.recent_image_id) if payload.recent_image_id else None

    if hist_img and hist_img.preview_only:
        raise HTTPException(
            status_code=400,
            detail="Historical image is preview-only (missing georeferencing). Cannot perform geographical comparison.",
        )
    if recent_img and recent_img.preview_only:
        raise HTTPException(
            status_code=400,
            detail="Recent image is preview-only (missing georeferencing). Cannot perform geographical comparison.",
        )

    hist_date = hist_img.acquisition_date if hist_img else payload.historical_date
    recent_date = recent_img.acquisition_date if recent_img else payload.recent_date

    # Select buildings in scope (optionally buffered around parcel)
    all_buildings = db.query(DetectedBuilding).filter(DetectedBuilding.confidence >= payload.min_confidence).all()
    if parcel:
        p_geom = shapely_wkt.loads(parcel.geom_wkt).buffer(0.002)
        scoped = [b for b in all_buildings if shapely_wkt.loads(b.geom_wkt).intersects(p_geom)]
    else:
        scoped = all_buildings

    # Partition into historical vs recent snapshot based on detected_date midpoint / status
    mid_date = recent_date
    hist_buildings = [
        {"id": b.id, "building_code": b.building_code, "area_sqm": b.area_sqm, "confidence": b.confidence, "geom_wkt": b.geom_wkt}
        for b in scoped
        if b.detected_date <= hist_date or b.change_status in ("EXISTING", "REMOVED")
    ]
    recent_buildings = [
        {"id": b.id, "building_code": b.building_code, "area_sqm": b.area_sqm, "confidence": b.confidence, "geom_wkt": b.geom_wkt}
        for b in scoped
        if (b.detected_date <= mid_date and b.change_status != "REMOVED")
    ]

    fp_diff = compare_building_footprints(hist_buildings, recent_buildings)

    hist_path = Path(hist_img.preview_path) if (hist_img and hist_img.preview_path) else None
    recent_path = Path(recent_img.preview_path) if (recent_img and recent_img.preview_path) else None
    img_diff = compute_image_difference_evidence(hist_path, recent_path)

    idx = db.query(ChangeDetectionResult).count() + 1
    code = f"CHG-{idx:04d}"
    while db.query(ChangeDetectionResult).filter(ChangeDetectionResult.comparison_code == code).first():
        idx += 1
        code = f"CHG-{idx:04d}"

    result = ChangeDetectionResult(
        comparison_code=code,
        parcel_id=parcel.id if parcel else None,
        historical_image_id=hist_img.id if hist_img else None,
        recent_image_id=recent_img.id if recent_img else None,
        historical_date=hist_date,
        recent_date=recent_date,
        status="COMPLETED",
        method="FOOTPRINT_GEOMETRY_AND_OPENCV_DIFF",
        new_buildings_count=fp_diff["new_buildings_count"],
        removed_buildings_count=fp_diff["removed_buildings_count"],
        modified_buildings_count=fp_diff["modified_buildings_count"],
        unchanged_buildings_count=fp_diff["unchanged_buildings_count"],
        net_area_change_sqm=fp_diff["net_area_change_sqm"],
        pixel_diff_pct=img_diff["pixel_diff_pct"],
        uncertainty_flag=img_diff["uncertainty_flag"],
        uncertainty_reasons=img_diff["uncertainty_reasons"],
        details={
            **fp_diff,
            "brightness_delta": img_diff["brightness_delta"],
            "historical_footprint_count": len(hist_buildings),
            "recent_footprint_count": len(recent_buildings),
        },
        created_by_id=current_user.id,
        is_demo=bool(any(b.is_demo for b in scoped)),
    )
    db.add(result)
    db.flush()
    log_audit(
        db,
        action="CHANGE_DETECTION_RUN",
        resource_type="CHANGE_DETECTION",
        resource_id=result.id,
        summary=(
            f"Temporal comparison {code} ({hist_date} → {recent_date}): "
            f"+{result.new_buildings_count} new, -{result.removed_buildings_count} removed, "
            f"{result.modified_buildings_count} modified."
        ),
        actor=current_user,
    )
    db.commit()
    db.refresh(result)
    return _result_to_dict(result)


@router.get("/{comparison_id}")
def get_comparison(comparison_id: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    item = db.get(ChangeDetectionResult, comparison_id)
    if not item:
        raise HTTPException(status_code=404, detail="Change detection comparison not found.")
    return _result_to_dict(item)
