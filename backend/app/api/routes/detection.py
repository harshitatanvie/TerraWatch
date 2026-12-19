from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.ai.detector import BuildingDetectorAdapter
from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.database.session import get_db
from app.geospatial.geometry import validate_and_normalize_geometry
from app.geospatial.parsers import parse_vector_upload
from app.models import DetectedBuilding, DetectionRun, SatelliteImage, User
from app.schemas.schemas import DetectionRunRequest
from app.services.audit import log_audit
from shapely.geometry import shape

router = APIRouter(prefix="/detection", tags=["AI Building Detection"])


def _building_to_dict(b: DetectedBuilding, include_geom: bool = True) -> dict:
    d = {
        "id": b.id,
        "building_code": b.building_code,
        "detection_run_id": b.detection_run_id,
        "image_id": b.image_id,
        "label": b.label,
        "confidence": b.confidence,
        "source": b.source,
        "change_status": b.change_status,
        "detected_date": b.detected_date,
        "centroid_lat": b.centroid_lat,
        "centroid_lon": b.centroid_lon,
        "area_sqm": b.area_sqm,
        "projected_crs": b.projected_crs,
        "bbox_pixel": b.bbox_pixel,
        "is_demo": b.is_demo,
        "created_at": b.created_at.isoformat() if b.created_at else None,
    }
    if include_geom:
        d["geom_geojson"] = b.geom_geojson
    return d


def _run_to_dict(r: DetectionRun) -> dict:
    return {
        "id": r.id,
        "run_code": r.run_code,
        "image_id": r.image_id,
        "parcel_id": r.parcel_id,
        "mode": r.mode,
        "model_name": r.model_name,
        "model_checkpoint": r.model_checkpoint,
        "status": r.status,
        "confidence_threshold": r.confidence_threshold,
        "iou_threshold": r.iou_threshold,
        "tile_size": r.tile_size,
        "tile_overlap": r.tile_overlap,
        "tiles_processed": r.tiles_processed,
        "buildings_detected": r.buildings_detected,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "error_message": r.error_message,
        "summary": r.summary,
        "is_demo": r.is_demo,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.get("/model-status")
def get_model_status(_: User = Depends(get_current_user)):
    adapter = BuildingDetectorAdapter()
    return adapter.status()


@router.post("/upload-footprints", status_code=status.HTTP_201_CREATED)
async def upload_building_footprints(
    file: UploadFile = File(...),
    detected_date: str = Form(default="2026-12-01"),
    change_status: str = Form(default="NEW"),
    confidence: float = Form(default=0.90),
    is_demo: bool = Form(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds max limit.")

    try:
        features = parse_vector_upload(file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    run_idx = db.query(DetectionRun).count() + 1
    run_code = f"DET-{run_idx:04d}"
    while db.query(DetectionRun).filter(DetectionRun.run_code == run_code).first():
        run_idx += 1
        run_code = f"DET-{run_idx:04d}"

    now = datetime.now(timezone.utc)
    run = DetectionRun(
        run_code=run_code,
        mode="UPLOADED_FOOTPRINTS",
        model_name=f"Vector Upload ({file.filename})",
        status="COMPLETED",
        confidence_threshold=confidence,
        buildings_detected=len(features),
        started_at=now,
        completed_at=now,
        summary={"filename": file.filename, "source": "UPLOADED_GEOJSON"},
        triggered_by_id=current_user.id,
        is_demo=is_demo,
    )
    db.add(run)
    db.flush()

    b_idx = db.query(DetectedBuilding).count()
    created = []
    for feat in features:
        props = feat["properties"]
        meta = feat["geometry_meta"]
        b_idx += 1
        b_code = str(props.get("building_code") or props.get("building_id") or "").strip() or f"BLD-{b_idx:04d}"
        while db.query(DetectedBuilding).filter(DetectedBuilding.building_code == b_code).first():
            b_idx += 1
            b_code = f"BLD-{b_idx:04d}"

        conf_val = float(props.get("confidence", confidence))
        conf_val = max(0.05, min(1.0, conf_val))
        c_status = str(props.get("change_status") or change_status).upper()
        if c_status not in ("EXISTING", "NEW", "MODIFIED", "REMOVED"):
            c_status = "NEW"

        b = DetectedBuilding(
            building_code=b_code,
            detection_run_id=run.id,
            label=str(props.get("label") or props.get("structure_type") or "Uploaded Structure"),
            confidence=round(conf_val, 3),
            source="UPLOADED_GEOJSON",
            change_status=c_status,
            detected_date=str(props.get("detected_date") or detected_date),
            centroid_lat=meta["centroid_lat"],
            centroid_lon=meta["centroid_lon"],
            area_sqm=meta["area_sqm"],
            projected_crs=meta["projected_crs"],
            geom_wkt=meta["geom_wkt"],
            geom_geojson=meta["geom_geojson"],
            is_demo=is_demo,
        )
        db.add(b)
        db.flush()
        created.append(_building_to_dict(b))

    log_audit(
        db,
        action="BUILDINGS_UPLOADED",
        resource_type="DETECTION_RUN",
        resource_id=run.id,
        summary=f"Uploaded {len(created)} building footprint(s) from {file.filename}.",
        actor=current_user,
    )
    db.commit()
    return {"run": _run_to_dict(run), "buildings_created": len(created), "buildings": created}


@router.post("/run", status_code=status.HTTP_201_CREATED)
def run_detection(
    payload: DetectionRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    adapter = BuildingDetectorAdapter()
    settings = get_settings()
    now = datetime.now(timezone.utc)
    img = db.get(SatelliteImage, payload.image_id) if payload.image_id else None
    if payload.image_id and not img:
        raise HTTPException(status_code=404, detail="Satellite image not found.")

    run_idx = db.query(DetectionRun).count() + 1
    run_code = f"DET-{run_idx:04d}"
    while db.query(DetectionRun).filter(DetectionRun.run_code == run_code).first():
        run_idx += 1
        run_code = f"DET-{run_idx:04d}"

    use_demo = payload.use_demo_mode
    if use_demo is None:
        use_demo = not adapter.checkpoint_exists

    # Path A: Real YOLO checkpoint inference
    if not use_demo and adapter.checkpoint_exists:
        if not img or not img.is_georeferenced or not img.bounds:
            raise HTTPException(
                status_code=400,
                detail="Georeferenced satellite image is required for geographic AI building inference.",
            )
        img_path = Path(img.preview_path) if img.preview_path and Path(img.preview_path).exists() else Path(img.stored_path)
        run = DetectionRun(
            run_code=run_code,
            image_id=img.id,
            parcel_id=payload.parcel_id or img.parcel_id,
            mode="MODEL_INFERENCE",
            model_name=Path(adapter.model_path).stem,
            model_checkpoint=adapter.model_path,
            status="RUNNING",
            confidence_threshold=payload.confidence_threshold,
            iou_threshold=payload.iou_threshold,
            tile_size=payload.tile_size,
            tile_overlap=payload.tile_overlap,
            started_at=now,
            triggered_by_id=current_user.id,
            is_demo=False,
        )
        db.add(run)
        db.commit()
        try:
            result = adapter.detect_on_image(
                image_path=img_path,
                bounds_wgs84=img.bounds,
                confidence_threshold=payload.confidence_threshold,
                iou_threshold=payload.iou_threshold,
                tile_size=payload.tile_size,
                tile_overlap=payload.tile_overlap,
            )
            b_idx = db.query(DetectedBuilding).count()
            for det in result["detections"]:
                b_idx += 1
                _, meta = validate_and_normalize_geometry(shape(det["geojson"]))
                db.add(
                    DetectedBuilding(
                        building_code=f"BLD-{b_idx:04d}",
                        detection_run_id=run.id,
                        image_id=img.id,
                        label=det["label"],
                        confidence=det["confidence"],
                        source="MODEL_INFERENCE",
                        change_status="NEW",
                        detected_date=payload.detected_date or img.acquisition_date,
                        centroid_lat=meta["centroid_lat"],
                        centroid_lon=meta["centroid_lon"],
                        area_sqm=meta["area_sqm"],
                        projected_crs=meta["projected_crs"],
                        geom_wkt=meta["geom_wkt"],
                        geom_geojson=meta["geom_geojson"],
                        bbox_pixel=det["bbox_pixel"],
                        is_demo=False,
                    )
                )
            run.status = "COMPLETED"
            run.tiles_processed = result["tiles_processed"]
            run.buildings_detected = result["merged_count"]
            run.completed_at = datetime.now(timezone.utc)
            run.summary = {
                "raw_detections": result["raw_count"],
                "after_nms": result["merged_count"],
                "notice": "Inference completed with configured YOLO building-footprint checkpoint.",
            }
            db.commit()
            db.refresh(run)
            return _run_to_dict(run)
        except Exception as exc:
            run.status = "FAILED"
            run.error_message = str(exc)
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
            raise HTTPException(status_code=500, detail=f"AI detection failed: {exc}") from exc

    # Path B: Explicit DEMO MODE (never fabricates model accuracy or claims real AI inference)
    existing_demo_buildings = db.query(DetectedBuilding).filter(DetectedBuilding.is_demo.is_(True)).count()
    run = DetectionRun(
        run_code=run_code,
        image_id=img.id if img else None,
        parcel_id=payload.parcel_id or (img.parcel_id if img else None),
        mode="DEMO_MODE",
        model_name="DEMO MODE (No YOLO Building Checkpoint Configured)",
        model_checkpoint=settings.YOLO_MODEL_PATH or "",
        status="COMPLETED",
        confidence_threshold=payload.confidence_threshold,
        iou_threshold=payload.iou_threshold,
        tile_size=payload.tile_size,
        tile_overlap=payload.tile_overlap,
        tiles_processed=4 if img else 0,
        buildings_detected=existing_demo_buildings,
        started_at=now,
        completed_at=datetime.now(timezone.utc),
        summary={
            "demo_mode": True,
            "referenced_existing_demo_footprints": existing_demo_buildings,
            "notice": (
                "No trained satellite building-footprint YOLO checkpoint is configured. "
                "This run references existing fictional DEMO footprints and is NOT a real AI prediction."
            ),
        },
        triggered_by_id=current_user.id,
        is_demo=True,
    )
    db.add(run)
    db.flush()
    log_audit(
        db,
        action="DETECTION_RUN_DEMO",
        resource_type="DETECTION_RUN",
        resource_id=run.id,
        summary=f"Executed DEMO MODE detection run {run_code} (no real YOLO weights configured).",
        actor=current_user,
    )
    db.commit()
    db.refresh(run)
    return _run_to_dict(run)


@router.get("/runs")
def list_detection_runs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(DetectionRun)
    total = q.count()
    items = q.order_by(DetectionRun.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [_run_to_dict(r) for r in items]}


@router.get("/runs/{run_id}")
def get_detection_run(run_id: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    run = db.get(DetectionRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Detection run not found.")
    data = _run_to_dict(run)
    data["buildings"] = [_building_to_dict(b) for b in run.buildings]
    return data


@router.get("/buildings")
def list_buildings(
    change_status: Optional[str] = None,
    source: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(DetectedBuilding)
    if change_status:
        q = q.filter(DetectedBuilding.change_status == change_status.upper())
    if source:
        q = q.filter(DetectedBuilding.source == source.upper())
    total = q.count()
    items = q.order_by(DetectedBuilding.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [_building_to_dict(b) for b in items]}


@router.get("/buildings/geojson")
def buildings_geojson(
    change_status: Optional[str] = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(DetectedBuilding)
    if change_status:
        q = q.filter(DetectedBuilding.change_status == change_status.upper())
    buildings = q.all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": b.id,
                "geometry": b.geom_geojson,
                "properties": _building_to_dict(b, include_geom=False),
            }
            for b in buildings
        ],
    }
