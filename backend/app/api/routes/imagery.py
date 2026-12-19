import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.security import safe_resolve_child, sanitize_filename
from app.database.session import get_db
from app.geospatial.imagery import ALLOWED_IMAGERY_EXTENSIONS, inspect_and_preview_image
from app.models import LandParcel, SatelliteImage, User
from app.services.audit import log_audit

router = APIRouter(prefix="/imagery", tags=["Satellite Imagery"])


def _img_to_dict(img: SatelliteImage) -> dict:
    return {
        "id": img.id,
        "image_code": img.image_code,
        "title": img.title,
        "parcel_id": img.parcel_id,
        "filename": img.filename,
        "file_format": img.file_format,
        "file_size_bytes": img.file_size_bytes,
        "acquisition_date": img.acquisition_date,
        "source_provider": img.source_provider,
        "crs": img.crs,
        "is_georeferenced": img.is_georeferenced,
        "preview_only": img.preview_only,
        "bounds": img.bounds,
        "width_px": img.width_px,
        "height_px": img.height_px,
        "band_count": img.band_count,
        "resolution_m": img.resolution_m,
        "cloud_cover_pct": img.cloud_cover_pct,
        "normalization_status": img.normalization_status,
        "notes": img.notes,
        "is_demo": img.is_demo,
        "preview_url": f"/api/imagery/{img.id}/preview" if img.preview_path else None,
        "created_at": img.created_at.isoformat() if img.created_at else None,
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_imagery(
    file: UploadFile = File(...),
    title: str = Form(...),
    acquisition_date: str = Form(...),
    parcel_id: Optional[str] = Form(default=None),
    source_provider: str = Form(default="Uploaded Imagery"),
    cloud_cover_pct: Optional[float] = Form(default=None),
    georef_hint_json: Optional[str] = Form(default=None),
    notes: str = Form(default=""),
    is_demo: bool = Form(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_IMAGERY_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported imagery format '{ext}'. Allowed: GeoTIFF, TIFF, PNG, JPEG.",
        )
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Image exceeds max size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    if parcel_id and not db.get(LandParcel, parcel_id):
        raise HTTPException(status_code=404, detail="Referenced parcel_id not found.")

    georef_hint = None
    if georef_hint_json:
        try:
            georef_hint = json.loads(georef_hint_json)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="Invalid georef_hint_json payload.") from exc

    safe_name = sanitize_filename(file.filename)
    stamp = int(datetime.now(timezone.utc).timestamp() * 1000)
    stored_path = safe_resolve_child(settings.storage_path / "imagery", f"{stamp}_{safe_name}")
    preview_path = safe_resolve_child(settings.storage_path / "imagery", f"{stamp}_preview.png")
    stored_path.write_bytes(content)

    try:
        meta = inspect_and_preview_image(stored_path, preview_path, georef_hint=georef_hint)
    except ValueError as exc:
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    idx = db.query(SatelliteImage).count() + 1
    code = f"IMG-{idx:04d}"
    while db.query(SatelliteImage).filter(SatelliteImage.image_code == code).first():
        idx += 1
        code = f"IMG-{idx:04d}"

    img = SatelliteImage(
        image_code=code,
        title=title.strip(),
        parcel_id=parcel_id or None,
        filename=safe_name,
        stored_path=str(stored_path),
        preview_path=meta["preview_path"],
        file_format=meta["file_format"],
        file_size_bytes=len(content),
        acquisition_date=acquisition_date.strip(),
        source_provider=source_provider.strip(),
        crs=meta["crs"],
        is_georeferenced=meta["is_georeferenced"],
        preview_only=meta["preview_only"],
        bounds=meta["bounds"],
        width_px=meta["width_px"],
        height_px=meta["height_px"],
        band_count=meta["band_count"],
        resolution_m=meta["resolution_m"],
        cloud_cover_pct=cloud_cover_pct,
        normalization_status=meta["normalization_status"],
        uploaded_by_id=current_user.id,
        notes=notes,
        is_demo=is_demo,
    )
    db.add(img)
    db.flush()
    log_audit(
        db,
        action="IMAGERY_UPLOADED",
        resource_type="SATELLITE_IMAGE",
        resource_id=img.id,
        summary=(
            f"Uploaded {img.image_code} ({img.file_format}, "
            f"{'georeferenced' if img.is_georeferenced else 'preview-only'})."
        ),
        actor=current_user,
    )
    db.commit()
    db.refresh(img)
    return _img_to_dict(img)


@router.get("")
def list_imagery(
    parcel_id: Optional[str] = None,
    georeferenced_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(SatelliteImage)
    if parcel_id:
        q = q.filter(SatelliteImage.parcel_id == parcel_id)
    if georeferenced_only:
        q = q.filter(SatelliteImage.is_georeferenced.is_(True))
    total = q.count()
    items = q.order_by(SatelliteImage.acquisition_date.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [_img_to_dict(i) for i in items]}


@router.get("/{image_id}")
def get_image(image_id: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    img = db.get(SatelliteImage, image_id)
    if not img:
        raise HTTPException(status_code=404, detail="Satellite image not found.")
    return _img_to_dict(img)


@router.get("/{image_id}/preview")
def get_image_preview(image_id: str, db: Session = Depends(get_db)):
    img = db.get(SatelliteImage, image_id)
    if not img or not img.preview_path or not Path(img.preview_path).exists():
        raise HTTPException(status_code=404, detail="Preview image not found.")
    return FileResponse(img.preview_path, media_type="image/png")


@router.delete("/{image_id}")
def delete_image(
    image_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    img = db.get(SatelliteImage, image_id)
    if not img:
        raise HTTPException(status_code=404, detail="Satellite image not found.")
    code = img.image_code
    for path_str in (img.stored_path, img.preview_path):
        if path_str:
            Path(path_str).unlink(missing_ok=True)
    db.delete(img)
    log_audit(
        db,
        action="IMAGERY_DELETED",
        resource_type="SATELLITE_IMAGE",
        resource_id=image_id,
        summary=f"Deleted satellite image {code}.",
        actor=current_user,
    )
    db.commit()
    return {"message": f"Image {code} deleted."}
