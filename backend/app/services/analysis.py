"""Shared service to run spatial encroachment analysis, score risk, and persist cases."""

from typing import List, Optional

from sqlalchemy.orm import Session

from app.detection.encroachment_engine import (
    BuildingFeature,
    ParcelFeature,
    analyze_spatial_intersections,
)
from app.models import (
    CaseHistory,
    ChangeDetectionResult,
    DetectedBuilding,
    EncroachmentCase,
    LandParcel,
    RestrictedZone,
    RiskAssessment,
    SatelliteImage,
    SystemSetting,
    User,
)
from app.risk.scorer import DEFAULT_WEIGHTS, calculate_risk_score
from app.services.audit import log_audit
from app.services.notifications import create_notification


def get_configured_risk_weights(db: Session) -> dict:
    setting = db.get(SystemSetting, "risk_weights")
    if setting and isinstance(setting.value, dict):
        return setting.value
    return dict(DEFAULT_WEIGHTS)


def run_encroachment_analysis_and_persist(
    db: Session,
    parcel_ids: Optional[List[str]] = None,
    boundary_tolerance_m: float = 1.0,
    proximity_threshold_m: float = 10.0,
    include_proximity_alerts: bool = False,
    actor: Optional[User] = None,
    is_demo: bool = False,
) -> dict:
    p_query = db.query(LandParcel)
    if parcel_ids:
        p_query = p_query.filter(LandParcel.id.in_(parcel_ids))
    parcels = p_query.all()
    buildings = db.query(DetectedBuilding).all()
    restricted_zones = db.query(RestrictedZone).all()

    if not parcels or not buildings:
        return {
            "parcels_checked": len(parcels),
            "buildings_checked": len(buildings),
            "intersections_found": 0,
            "cases_created": 0,
            "cases_updated": 0,
            "case_codes": [],
        }

    p_map = {p.id: p for p in parcels}
    b_map = {b.id: b for b in buildings}
    weights = get_configured_risk_weights(db)

    p_features = [
        ParcelFeature(
            parcel_id=p.id,
            parcel_code=p.parcel_code,
            ownership_category=p.ownership_category,
            verification_status=p.verification_status,
            geom_wkt=p.geom_wkt,
        )
        for p in parcels
    ]
    b_features = [
        BuildingFeature(
            building_id=b.id,
            building_code=b.building_code,
            confidence=b.confidence,
            change_status=b.change_status,
            detected_date=b.detected_date,
            geom_wkt=b.geom_wkt,
            source=b.source,
        )
        for b in buildings
    ]
    rz_wkts = [rz.geom_wkt for rz in restricted_zones]

    intersections = analyze_spatial_intersections(
        parcels=p_features,
        buildings=b_features,
        restricted_zone_wkts=rz_wkts,
        boundary_tolerance_m=boundary_tolerance_m,
        proximity_threshold_m=proximity_threshold_m,
        include_proximity_alerts=include_proximity_alerts,
    )

    # Pre-check which parcels have georeferenced imagery and temporal comparisons
    georef_parcel_ids = {
        row[0]
        for row in db.query(SatelliteImage.parcel_id)
        .filter(SatelliteImage.is_georeferenced.is_(True), SatelliteImage.parcel_id.isnot(None))
        .all()
    }
    temporal_parcel_ids = {
        row[0]
        for row in db.query(ChangeDetectionResult.parcel_id)
        .filter(ChangeDetectionResult.parcel_id.isnot(None))
        .all()
    }

    existing_count = db.query(EncroachmentCase).count()
    cases_created = 0
    cases_updated = 0
    case_codes: List[str] = []

    for res in intersections:
        parcel = p_map[res.parcel_id]
        building = b_map[res.building_id]
        has_geo_img = parcel.id in georef_parcel_ids or building.image_id is not None
        has_temporal = parcel.id in temporal_parcel_ids or building.change_status in ("NEW", "MODIFIED")

        risk = calculate_risk_score(
            overlap_percentage=res.overlap_percentage,
            overlap_area_sqm=res.overlap_area_sqm,
            detection_confidence=building.confidence,
            change_status=building.change_status,
            ownership_category=parcel.ownership_category,
            parcel_verified=(parcel.verification_status == "VERIFIED"),
            has_georeferenced_imagery=has_geo_img,
            has_temporal_comparison=has_temporal,
            intersection_type=res.intersection_type,
            restricted_zone_overlap=res.restricted_zone_overlap,
            weights=weights,
        )

        existing = (
            db.query(EncroachmentCase)
            .filter(
                EncroachmentCase.parcel_id == parcel.id,
                EncroachmentCase.building_id == building.id,
            )
            .first()
        )

        # Link latest images if associated with parcel
        imgs = (
            db.query(SatelliteImage)
            .filter(SatelliteImage.parcel_id == parcel.id)
            .order_by(SatelliteImage.acquisition_date.asc())
            .all()
        )
        hist_img_id = imgs[0].id if len(imgs) >= 2 else None
        recent_img_id = imgs[-1].id if len(imgs) >= 1 else building.image_id

        if existing:
            existing.intersection_type = res.intersection_type
            existing.overlap_area_sqm = res.overlap_area_sqm
            existing.building_area_sqm = res.building_area_sqm
            existing.overlap_percentage = res.overlap_percentage
            existing.boundary_distance_m = res.boundary_distance_m
            existing.boundary_tolerance_m = res.boundary_tolerance_m
            existing.overlap_geom_geojson = res.overlap_geom_geojson
            existing.centroid_lat = res.centroid_lat
            existing.centroid_lon = res.centroid_lon
            existing.detection_confidence = building.confidence
            existing.risk_score = risk.total_score
            existing.risk_category = risk.risk_category
            existing.historical_image_id = existing.historical_image_id or hist_img_id
            existing.recent_image_id = existing.recent_image_id or recent_img_id
            if existing.risk_assessment:
                existing.risk_assessment.total_score = risk.total_score
                existing.risk_assessment.risk_category = risk.risk_category
                existing.risk_assessment.is_provisional = risk.is_provisional
                existing.risk_assessment.data_quality_label = risk.data_quality_label
                existing.risk_assessment.weights = risk.weights
                existing.risk_assessment.factors = risk.factors
                existing.risk_assessment.explanation = risk.explanation
            else:
                db.add(
                    RiskAssessment(
                        case_id=existing.id,
                        total_score=risk.total_score,
                        risk_category=risk.risk_category,
                        is_provisional=risk.is_provisional,
                        data_quality_label=risk.data_quality_label,
                        weights=risk.weights,
                        factors=risk.factors,
                        explanation=risk.explanation,
                    )
                )
            cases_updated += 1
            case_codes.append(existing.case_code)
        else:
            existing_count += 1
            code = f"CASE-{existing_count:04d}"
            while db.query(EncroachmentCase).filter(EncroachmentCase.case_code == code).first():
                existing_count += 1
                code = f"CASE-{existing_count:04d}"

            case = EncroachmentCase(
                case_code=code,
                parcel_id=parcel.id,
                building_id=building.id,
                historical_image_id=hist_img_id,
                recent_image_id=recent_img_id,
                intersection_type=res.intersection_type,
                overlap_area_sqm=res.overlap_area_sqm,
                building_area_sqm=res.building_area_sqm,
                overlap_percentage=res.overlap_percentage,
                boundary_distance_m=res.boundary_distance_m,
                boundary_tolerance_m=res.boundary_tolerance_m,
                overlap_geom_geojson=res.overlap_geom_geojson,
                centroid_lat=res.centroid_lat,
                centroid_lon=res.centroid_lon,
                detection_confidence=building.confidence,
                risk_score=risk.total_score,
                risk_category=risk.risk_category,
                status="NEW",
                detection_date=building.detected_date,
                is_demo=(is_demo or parcel.is_demo or building.is_demo),
            )
            db.add(case)
            db.flush()

            db.add(
                RiskAssessment(
                    case_id=case.id,
                    total_score=risk.total_score,
                    risk_category=risk.risk_category,
                    is_provisional=risk.is_provisional,
                    data_quality_label=risk.data_quality_label,
                    weights=risk.weights,
                    factors=risk.factors,
                    explanation=risk.explanation,
                )
            )
            db.add(
                CaseHistory(
                    case_id=case.id,
                    actor_id=actor.id if actor else None,
                    actor_name=actor.full_name if actor else "Spatial Analysis Engine",
                    action="CASE_CREATED",
                    from_status=None,
                    to_status="NEW",
                    remarks=(
                        f"Auto-generated from {res.intersection_type} ({res.overlap_area_sqm:.1f} m², "
                        f"{res.overlap_percentage:.1f}% overlap). Risk {risk.total_score:.1f} ({risk.risk_category})."
                    ),
                )
            )
            if risk.risk_category in ("HIGH", "CRITICAL"):
                create_notification(
                    db,
                    title=f"{risk.risk_category} Risk Alert: {code}",
                    message=(
                        f"Potential encroachment detected on {parcel.parcel_code} ({res.overlap_area_sqm:.1f} m², "
                        f"risk score {risk.total_score:.1f}/100). Human verification required."
                    ),
                    severity="CRITICAL" if risk.risk_category == "CRITICAL" else "WARNING",
                    entity_type="CASE",
                    entity_id=case.id,
                )
            cases_created += 1
            case_codes.append(code)

    log_audit(
        db,
        action="ENCROACHMENT_ANALYSIS_RUN",
        resource_type="ENCROACHMENT_ANALYSIS",
        summary=(
            f"Checked {len(parcels)} parcels × {len(buildings)} buildings: "
            f"{len(intersections)} intersections, {cases_created} new cases, {cases_updated} updated."
        ),
        details={
            "boundary_tolerance_m": boundary_tolerance_m,
            "proximity_threshold_m": proximity_threshold_m,
            "include_proximity_alerts": include_proximity_alerts,
        },
        actor=actor,
    )
    db.commit()

    return {
        "parcels_checked": len(parcels),
        "buildings_checked": len(buildings),
        "intersections_found": len(intersections),
        "cases_created": cases_created,
        "cases_updated": cases_updated,
        "case_codes": case_codes,
    }
