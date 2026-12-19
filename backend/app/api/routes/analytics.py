from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import (
    DetectedBuilding,
    EncroachmentCase,
    LandParcel,
    RestrictedZone,
    User,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview")
def analytics_overview(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    parcels = db.query(LandParcel).all()
    buildings = db.query(DetectedBuilding).all()
    cases = db.query(EncroachmentCase).all()
    zones = db.query(RestrictedZone).all()

    total_area_sqm = round(sum(p.area_sqm for p in parcels), 2)
    affected_area_sqm = round(sum(c.overlap_area_sqm for c in cases), 2)
    critical_cases = sum(1 for c in cases if c.risk_category == "CRITICAL")
    high_cases = sum(1 for c in cases if c.risk_category == "HIGH")
    under_verification = sum(
        1 for c in cases if c.status in ("UNDER_REVIEW", "VERIFICATION_REQUIRED")
    )
    resolved_cases = sum(1 for c in cases if c.status == "RESOLVED")
    verified_cases = sum(1 for c in cases if c.status == "VERIFIED")
    dismissed_cases = sum(1 for c in cases if c.status == "DISMISSED")
    new_buildings = sum(1 for b in buildings if b.change_status == "NEW")
    is_demo = any(p.is_demo for p in parcels) or any(b.is_demo for b in buildings)

    return {
        "total_monitored_parcels": len(parcels),
        "total_monitored_area_sqm": total_area_sqm,
        "total_restricted_zones": len(zones),
        "total_detected_buildings": len(buildings),
        "newly_detected_buildings": new_buildings,
        "potential_encroachment_cases": len(cases),
        "critical_cases": critical_cases,
        "high_cases": high_cases,
        "cases_under_verification": under_verification,
        "verified_cases": verified_cases,
        "dismissed_cases": dismissed_cases,
        "resolved_cases": resolved_cases,
        "potentially_affected_area_sqm": affected_area_sqm,
        "avg_risk_score": round(sum(c.risk_score for c in cases) / len(cases), 2) if cases else 0.0,
        "contains_demo_data": is_demo,
    }


@router.get("/risk-distribution")
def risk_distribution(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    cases = (
        db.query(EncroachmentCase)
        .options(joinedload(EncroachmentCase.parcel))
        .all()
    )
    risk_counts = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    status_counts: dict[str, int] = defaultdict(int)
    category_counts: dict[str, int] = defaultdict(int)

    for c in cases:
        risk_counts[c.risk_category] = risk_counts.get(c.risk_category, 0) + 1
        status_counts[c.status] += 1
        cat = c.parcel.ownership_category if c.parcel else "UNKNOWN"
        category_counts[cat] += 1

    return {
        "by_risk_category": [{"category": k, "count": v} for k, v in risk_counts.items()],
        "by_status": [{"status": k, "count": v} for k, v in sorted(status_counts.items())],
        "by_land_classification": [{"classification": k, "count": v} for k, v in sorted(category_counts.items())],
    }


@router.get("/trends")
def analytics_trends(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    cases = db.query(EncroachmentCase).all()
    buildings = db.query(DetectedBuilding).all()

    monthly_cases: dict[str, dict] = defaultdict(lambda: {"month": "", "cases": 0, "affected_area_sqm": 0.0})
    for c in cases:
        month = (c.detection_date or "")[:7] or "Unknown"
        monthly_cases[month]["month"] = month
        monthly_cases[month]["cases"] += 1
        monthly_cases[month]["affected_area_sqm"] = round(
            monthly_cases[month]["affected_area_sqm"] + c.overlap_area_sqm, 2
        )

    monthly_buildings: dict[str, dict] = defaultdict(lambda: {"month": "", "total": 0, "new": 0})
    for b in buildings:
        month = (b.detected_date or "")[:7] or "Unknown"
        monthly_buildings[month]["month"] = month
        monthly_buildings[month]["total"] += 1
        if b.change_status == "NEW":
            monthly_buildings[month]["new"] += 1

    return {
        "monthly_case_trends": sorted(monthly_cases.values(), key=lambda x: x["month"]),
        "building_detection_trends": sorted(monthly_buildings.values(), key=lambda x: x["month"]),
    }


@router.get("/geographical")
def analytics_geographical(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    cases = (
        db.query(EncroachmentCase)
        .options(joinedload(EncroachmentCase.parcel))
        .all()
    )
    by_district: dict[str, dict] = defaultdict(
        lambda: {"district": "", "cases": 0, "affected_area_sqm": 0.0, "critical": 0}
    )
    by_parcel: dict[str, dict] = defaultdict(
        lambda: {"parcel_code": "", "name": "", "cases": 0, "affected_area_sqm": 0.0}
    )
    heatmap_points = []

    for c in cases:
        dist = c.parcel.district if c.parcel else "Unknown"
        by_district[dist]["district"] = dist
        by_district[dist]["cases"] += 1
        by_district[dist]["affected_area_sqm"] = round(
            by_district[dist]["affected_area_sqm"] + c.overlap_area_sqm, 2
        )
        if c.risk_category == "CRITICAL":
            by_district[dist]["critical"] += 1

        if c.parcel:
            pc = c.parcel.parcel_code
            by_parcel[pc]["parcel_code"] = pc
            by_parcel[pc]["name"] = c.parcel.name
            by_parcel[pc]["cases"] += 1
            by_parcel[pc]["affected_area_sqm"] = round(
                by_parcel[pc]["affected_area_sqm"] + c.overlap_area_sqm, 2
            )

        heatmap_points.append(
            {
                "lat": c.centroid_lat,
                "lon": c.centroid_lon,
                "intensity": round(c.risk_score / 100.0, 2),
                "case_code": c.case_code,
                "risk_category": c.risk_category,
            }
        )

    return {
        "by_district": sorted(by_district.values(), key=lambda x: x["cases"], reverse=True),
        "by_parcel": sorted(by_parcel.values(), key=lambda x: x["affected_area_sqm"], reverse=True),
        "heatmap_points": heatmap_points,
    }
