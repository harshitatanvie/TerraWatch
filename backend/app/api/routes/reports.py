from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles
from app.core.config import get_settings
from app.core.security import safe_resolve_child
from app.database.session import get_db
from app.models import (
    ChangeDetectionResult,
    EncroachmentCase,
    LandParcel,
    Report,
    User,
)
from app.reports.generator import (
    generate_csv_report,
    generate_geojson_report,
    generate_pdf_report,
)
from app.schemas.schemas import ReportGenerateRequest
from app.services.audit import log_audit

router = APIRouter(prefix="/reports", tags=["Reports"])


def _report_to_dict(r: Report) -> dict:
    return {
        "id": r.id,
        "report_code": r.report_code,
        "title": r.title,
        "report_type": r.report_type,
        "export_format": r.export_format,
        "file_size_bytes": r.file_size_bytes,
        "filters_used": r.filters_used,
        "is_demo": r.is_demo,
        "download_url": f"/api/reports/{r.id}/download",
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("ADMIN", "LAND_OFFICER")),
):
    settings = get_settings()
    stamp = int(datetime.now(timezone.utc).timestamp() * 1000)
    ext = payload.export_format.lower()
    idx = db.query(Report).count() + 1
    code = f"RPT-{idx:04d}"
    while db.query(Report).filter(Report.report_code == code).first():
        idx += 1
        code = f"RPT-{idx:04d}"

    output_path = safe_resolve_child(settings.storage_path / "reports", f"{code}_{stamp}.{ext}")
    title = payload.title or f"TerraWatch {payload.report_type.title()} Report ({code})"
    summary_items: list[tuple[str, str]] = []
    headers: list[str] = []
    rows: list[list[str]] = []
    features: list[dict] = []
    notes: list[str] = []
    is_demo = False

    if payload.report_type == "CASE" and payload.case_id:
        case = (
            db.query(EncroachmentCase)
            .options(
                joinedload(EncroachmentCase.parcel),
                joinedload(EncroachmentCase.building),
                joinedload(EncroachmentCase.risk_assessment),
            )
            .filter((EncroachmentCase.id == payload.case_id) | (EncroachmentCase.case_code == payload.case_id))
            .first()
        )
        if not case:
            raise HTTPException(status_code=404, detail="Case not found.")
        is_demo = case.is_demo
        title = payload.title or f"Case Assessment Report — {case.case_code}"
        summary_items = [
            ("Case ID", case.case_code),
            ("Status", case.status),
            ("Parcel", f"{case.parcel.parcel_code} ({case.parcel.name})" if case.parcel else "N/A"),
            ("Building", case.building.building_code if case.building else "N/A"),
            ("Overlap Area", f"{case.overlap_area_sqm:.2f} m² ({case.overlap_percentage:.1f}%)"),
            ("Building Area", f"{case.building_area_sqm:.2f} m²"),
            ("Risk Score", f"{case.risk_score:.1f} / 100 ({case.risk_category})"),
            ("Detection Date", case.detection_date),
            ("Verification Ref", case.verification_reference or "Pending"),
            ("Coordinates", f"{case.centroid_lat:.6f}, {case.centroid_lon:.6f}"),
        ]
        headers = ["Factor", "Raw Score", "Weight", "Contribution", "Detail"]
        if case.risk_assessment:
            for k, f in case.risk_assessment.factors.items():
                rows.append([k, str(f["raw_score"]), str(f["weight"]), str(f["contribution"]), str(f["detail"])])
            notes.append(case.risk_assessment.explanation)
        if case.officer_remarks:
            notes.append(f"Officer Remarks: {case.officer_remarks}")
        if case.decision_reason:
            notes.append(f"Decision Reason: {case.decision_reason}")
        if case.overlap_geom_geojson:
            features.append(
                {
                    "type": "Feature",
                    "geometry": case.overlap_geom_geojson,
                    "properties": {
                        "case_code": case.case_code,
                        "parcel_code": case.parcel.parcel_code if case.parcel else None,
                        "overlap_area_sqm": case.overlap_area_sqm,
                        "risk_score": case.risk_score,
                        "status": case.status,
                    },
                }
            )
    elif payload.report_type == "PARCEL":
        q = db.query(LandParcel)
        if payload.parcel_id:
            q = q.filter((LandParcel.id == payload.parcel_id) | (LandParcel.parcel_code == payload.parcel_id))
        if payload.district:
            q = q.filter(LandParcel.district == payload.district)
        parcels = q.all()
        is_demo = any(p.is_demo for p in parcels)
        summary_items = [
            ("Parcels Included", str(len(parcels))),
            ("Total Area", f"{sum(p.area_sqm for p in parcels):,.1f} m²"),
            ("District Filter", payload.district or "All Districts"),
            ("Verified Count", str(sum(1 for p in parcels if p.verification_status == "VERIFIED"))),
        ]
        headers = ["Parcel Code", "Name", "Category", "District", "Area (m²)", "CRS", "Status"]
        for p in parcels:
            rows.append([p.parcel_code, p.name, p.ownership_category, p.district, f"{p.area_sqm:,.1f}", p.projected_crs, p.verification_status])
            features.append(
                {
                    "type": "Feature",
                    "geometry": p.geom_geojson,
                    "properties": {
                        "parcel_code": p.parcel_code,
                        "name": p.name,
                        "ownership_category": p.ownership_category,
                        "area_sqm": p.area_sqm,
                        "district": p.district,
                        "verification_status": p.verification_status,
                        "is_demo": p.is_demo,
                    },
                }
            )
    elif payload.report_type == "TEMPORAL":
        q = db.query(ChangeDetectionResult)
        if payload.comparison_id:
            q = q.filter(ChangeDetectionResult.id == payload.comparison_id)
        comps = q.order_by(ChangeDetectionResult.created_at.desc()).all()
        is_demo = any(c.is_demo for c in comps)
        summary_items = [
            ("Comparisons", str(len(comps))),
            ("Total New Buildings", str(sum(c.new_buildings_count for c in comps))),
            ("Total Removed", str(sum(c.removed_buildings_count for c in comps))),
            ("Net Area Change", f"{sum(c.net_area_change_sqm for c in comps):,.1f} m²"),
        ]
        headers = ["Code", "Historical", "Recent", "New", "Removed", "Modified", "Net m²", "Uncertainty"]
        for c in comps:
            rows.append([
                c.comparison_code,
                c.historical_date,
                c.recent_date,
                str(c.new_buildings_count),
                str(c.removed_buildings_count),
                str(c.modified_buildings_count),
                f"{c.net_area_change_sqm:.1f}",
                "FLAGGED" if c.uncertainty_flag else "OK",
            ])
            if c.uncertainty_reasons:
                notes.append(f"{c.comparison_code}: {'; '.join(c.uncertainty_reasons)}")
    else:
        # DISTRICT, MONTHLY, or general CASE summary
        q = db.query(EncroachmentCase).options(joinedload(EncroachmentCase.parcel), joinedload(EncroachmentCase.building))
        if payload.district:
            q = q.join(LandParcel).filter(LandParcel.district == payload.district)
        cases = q.order_by(EncroachmentCase.risk_score.desc()).all()
        is_demo = any(c.is_demo for c in cases)
        summary_items = [
            ("Total Cases", str(len(cases))),
            ("Critical Cases", str(sum(1 for c in cases if c.risk_category == "CRITICAL"))),
            ("Affected Area", f"{sum(c.overlap_area_sqm for c in cases):,.1f} m²"),
            ("District Filter", payload.district or "All Districts"),
        ]
        headers = ["Case", "Parcel", "District", "Building", "Overlap m²", "%", "Risk", "Category", "Status"]
        for c in cases:
            rows.append([
                c.case_code,
                c.parcel.parcel_code if c.parcel else "-",
                c.parcel.district if c.parcel else "-",
                c.building.building_code if c.building else "-",
                f"{c.overlap_area_sqm:.1f}",
                f"{c.overlap_percentage:.1f}%",
                f"{c.risk_score:.1f}",
                c.risk_category,
                c.status,
            ])
            if c.overlap_geom_geojson:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": c.overlap_geom_geojson,
                        "properties": {
                            "case_code": c.case_code,
                            "parcel_code": c.parcel.parcel_code if c.parcel else None,
                            "overlap_area_sqm": c.overlap_area_sqm,
                            "risk_score": c.risk_score,
                            "risk_category": c.risk_category,
                            "status": c.status,
                            "is_demo": c.is_demo,
                        },
                    }
                )
        notes.append("All metrics are computed directly from persisted database records using projected UTM CRS area calculations.")

    if payload.export_format == "PDF":
        generate_pdf_report(
            output_path=output_path,
            title=title,
            report_type=payload.report_type,
            summary_items=summary_items,
            table_headers=headers,
            table_rows=rows,
            notes=notes,
            is_demo=is_demo,
        )
    elif payload.export_format == "CSV":
        generate_csv_report(output_path=output_path, headers=headers, rows=rows)
    else:
        generate_geojson_report(
            output_path=output_path,
            features=features,
            metadata={"report_type": payload.report_type, "title": title, "is_demo": is_demo},
        )

    size_bytes = output_path.stat().st_size if output_path.exists() else 0
    report = Report(
        report_code=code,
        title=title,
        report_type=payload.report_type,
        export_format=payload.export_format,
        stored_path=str(output_path),
        file_size_bytes=size_bytes,
        filters_used=payload.model_dump(exclude_none=True),
        generated_by_id=current_user.id,
        is_demo=is_demo,
    )
    db.add(report)
    db.flush()
    log_audit(
        db,
        action="REPORT_GENERATED",
        resource_type="REPORT",
        resource_id=report.id,
        summary=f"Generated {payload.export_format} {payload.report_type} report ({code}).",
        actor=current_user,
    )
    db.commit()
    db.refresh(report)
    return _report_to_dict(report)


@router.get("")
def list_reports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(Report)
    total = q.count()
    items = q.order_by(Report.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [_report_to_dict(r) for r in items]}


@router.get("/{report_id}/download")
def download_report(
    report_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    report = db.get(Report, report_id)
    if not report or not Path(report.stored_path).exists():
        raise HTTPException(status_code=404, detail="Report file not found.")
    media_map = {
        "PDF": "application/pdf",
        "CSV": "text/csv",
        "GEOJSON": "application/geo+json",
    }
    filename = f"{report.report_code}.{report.export_format.lower()}"
    return FileResponse(
        report.stored_path,
        filename=filename,
        media_type=media_map.get(report.export_format, "application/octet-stream"),
    )
