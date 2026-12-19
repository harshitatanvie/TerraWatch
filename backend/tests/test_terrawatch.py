import io
import json
from shapely.geometry import Polygon

from app.ai.detector import BuildingDetectorAdapter, apply_nms
from app.detection.change_engine import compare_building_footprints
from app.detection.encroachment_engine import (
    BuildingFeature,
    ParcelFeature,
    analyze_spatial_intersections,
)
from app.geospatial.geometry import choose_utm_crs, validate_and_normalize_geometry
from app.risk.scorer import calculate_risk_score


# ---------- Unit Tests: Geospatial & Spatial Engine ----------
def test_utm_zone_selection_and_projected_area():
    poly = Polygon([(77.584, 12.972), (77.586, 12.972), (77.586, 12.974), (77.584, 12.974), (77.584, 12.972)])
    crs = choose_utm_crs(77.585, 12.973)
    assert crs == "EPSG:32643"
    _, meta = validate_and_normalize_geometry(poly)
    assert 40000 < meta["area_sqm"] < 55000  # ~217m x 221m ≈ 48,000 m²
    assert meta["projected_crs"] == "EPSG:32643"


def test_self_intersection_auto_repair():
    # Bowtie polygon (invalid ring)
    bowtie = Polygon([(77.58, 12.97), (77.582, 12.972), (77.582, 12.97), (77.58, 12.972), (77.58, 12.97)])
    assert not bowtie.is_valid
    geom, meta = validate_and_normalize_geometry(bowtie, auto_repair=True)
    assert geom.is_valid
    assert meta["had_self_intersection"] is True
    assert meta["area_sqm"] > 0


def test_spatial_intersection_contained_partial_and_outside():
    parcel_poly = Polygon([(77.584, 12.972), (77.586, 12.972), (77.586, 12.974), (77.584, 12.974), (77.584, 12.972)])
    p = ParcelFeature("p1", "GOV-001", "GOVERNMENT_LAND", "VERIFIED", parcel_poly.wkt)

    contained = Polygon([(77.5845, 12.9725), (77.5848, 12.9725), (77.5848, 12.9728), (77.5845, 12.9728), (77.5845, 12.9725)])
    partial = Polygon([(77.5858, 12.9725), (77.5862, 12.9725), (77.5862, 12.9728), (77.5858, 12.9728), (77.5858, 12.9725)])
    outside = Polygon([(77.590, 12.980), (77.5903, 12.980), (77.5903, 12.9803), (77.590, 12.9803), (77.590, 12.980)])

    buildings = [
        BuildingFeature("b1", "BLD-1", 0.9, "NEW", "2026-10-01", contained.wkt),
        BuildingFeature("b2", "BLD-2", 0.85, "NEW", "2026-10-01", partial.wkt),
        BuildingFeature("b3", "BLD-3", 0.95, "EXISTING", "2025-01-01", outside.wkt),
    ]
    res = analyze_spatial_intersections([p], buildings, boundary_tolerance_m=1.0)
    by_code = {r.building_code: r for r in res}
    assert set(by_code.keys()) == {"BLD-1", "BLD-2"}
    assert by_code["BLD-1"].intersection_type == "FULLY_CONTAINED"
    assert by_code["BLD-1"].overlap_percentage >= 99.0
    assert by_code["BLD-2"].intersection_type == "PARTIAL_OVERLAP"
    assert 35.0 < by_code["BLD-2"].overlap_percentage < 65.0


def test_explainable_risk_scoring_bounds_and_provisional():
    high = calculate_risk_score(
        overlap_percentage=95.0,
        overlap_area_sqm=400.0,
        detection_confidence=0.95,
        change_status="NEW",
        ownership_category="PROTECTED_ZONE",
        parcel_verified=True,
        has_georeferenced_imagery=True,
        has_temporal_comparison=True,
    )
    assert high.risk_category == "CRITICAL"
    assert 80 <= high.total_score <= 100
    assert high.is_provisional is False
    assert "spatial_overlap" in high.factors

    low = calculate_risk_score(
        overlap_percentage=0.0,
        overlap_area_sqm=0.0,
        detection_confidence=0.5,
        change_status="EXISTING",
        ownership_category="PUBLIC_LAND",
        parcel_verified=False,
        has_georeferenced_imagery=False,
        has_temporal_comparison=False,
        intersection_type="PROXIMITY_ALERT",
    )
    assert low.is_provisional is True
    assert low.total_score < 60


def test_detector_adapter_demo_mode_and_nms():
    adapter = BuildingDetectorAdapter(model_path="")
    status = adapter.status()
    assert status["mode"] == "DEMO_MODE"
    assert status["checkpoint_available"] is False

    dets = [
        {"bbox_xyxy": [10, 10, 50, 50], "confidence": 0.9, "label": "building"},
        {"bbox_xyxy": [12, 12, 52, 52], "confidence": 0.7, "label": "building"},
        {"bbox_xyxy": [100, 100, 140, 140], "confidence": 0.8, "label": "building"},
    ]
    kept = apply_nms(dets, iou_threshold=0.45)
    assert len(kept) == 2


def test_temporal_footprint_comparison():
    hist = [{"id": "1", "building_code": "H1", "area_sqm": 100, "confidence": 0.9, "geom_wkt": Polygon([(77.58, 12.97), (77.5801, 12.97), (77.5801, 12.9701), (77.58, 12.9701)]).wkt}]
    rec = [
        {"id": "2", "building_code": "R1", "area_sqm": 100, "confidence": 0.9, "geom_wkt": Polygon([(77.58, 12.97), (77.5801, 12.97), (77.5801, 12.9701), (77.58, 12.9701)]).wkt},
        {"id": "3", "building_code": "R2", "area_sqm": 150, "confidence": 0.88, "geom_wkt": Polygon([(77.582, 12.972), (77.5822, 12.972), (77.5822, 12.9722), (77.582, 12.9722)]).wkt},
    ]
    diff = compare_building_footprints(hist, rec)
    assert diff["unchanged_buildings_count"] == 1
    assert diff["new_buildings_count"] == 1
    assert diff["removed_buildings_count"] == 0


# ---------- Integration Tests: FastAPI Endpoints & RBAC ----------
def test_health_endpoints(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health/db").status_code == 200


def test_auth_refresh_and_rbac(client, viewer_headers, admin_headers):
    login = client.post("/api/auth/login", json={"email": "viewer@test.local", "password": "ViewerPass123"})
    assert login.status_code == 200
    refresh_tok = login.json()["refresh_token"]

    # Refresh rotates token
    ref = client.post("/api/auth/refresh", json={"refresh_token": refresh_tok})
    assert ref.status_code == 200
    assert ref.json()["refresh_token"] != refresh_tok

    # Old refresh token must be rejected
    replay = client.post("/api/auth/refresh", json={"refresh_token": refresh_tok})
    assert replay.status_code == 401

    # Viewer cannot access audit logs or register users
    assert client.get("/api/audit-logs", headers=viewer_headers).status_code == 403
    assert client.post("/api/auth/register", headers=viewer_headers, json={
        "email": "x@y.com", "full_name": "X Y", "password": "Password123", "role": "VIEWER"
    }).status_code == 403

    # Admin can access audit logs
    assert client.get("/api/audit-logs", headers=admin_headers).status_code == 200


def test_full_end_to_end_workflow(client, admin_headers, officer_headers, viewer_headers):
    # 1. Invalid GeoJSON rejected
    bad = client.post(
        "/api/parcels/upload",
        headers=admin_headers,
        files={"file": ("bad.geojson", b"{not json", "application/json")},
    )
    assert bad.status_code == 400

    # 2. Upload valid parcel GeoJSON
    parcel_gj = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {"parcel_code": "T-GOV-001", "name": "Test Govt Plot", "ownership_category": "GOVERNMENT_LAND", "district": "Test District"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[77.584, 12.972], [77.586, 12.972], [77.586, 12.974], [77.584, 12.974], [77.584, 12.972]]],
            },
        }],
    }
    up = client.post(
        "/api/parcels/upload",
        headers=admin_headers,
        files={"file": ("parcel.geojson", json.dumps(parcel_gj).encode(), "application/geo+json")},
    )
    assert up.status_code == 201, up.text
    assert up.json()["created_count"] == 1
    parcel_id = up.json()["parcels"][0]["id"]

    # Duplicate upload skipped
    dup = client.post(
        "/api/parcels/upload",
        headers=admin_headers,
        files={"file": ("parcel.geojson", json.dumps(parcel_gj).encode(), "application/geo+json")},
    )
    assert dup.status_code == 201
    assert dup.json()["skipped_duplicates_count"] == 1

    # Viewer cannot upload parcel
    assert client.post(
        "/api/parcels/upload",
        headers=viewer_headers,
        files={"file": ("parcel.geojson", json.dumps(parcel_gj).encode(), "application/geo+json")},
    ).status_code == 403

    # 3. Upload building footprint overlapping parcel
    bld_gj = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {"building_code": "T-BLD-001", "confidence": 0.92, "change_status": "NEW"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[77.5845, 12.9725], [77.5848, 12.9725], [77.5848, 12.9728], [77.5845, 12.9728], [77.5845, 12.9725]]],
            },
        }],
    }
    b_up = client.post(
        "/api/detection/upload-footprints",
        headers=officer_headers,
        files={"file": ("bld.geojson", json.dumps(bld_gj).encode(), "application/geo+json")},
    )
    assert b_up.status_code == 201, b_up.text

    # 4. Run spatial encroachment analysis
    an = client.post("/api/encroachment/analyze", headers=officer_headers, json={"parcel_ids": [parcel_id], "boundary_tolerance_m": 1.0})
    assert an.status_code == 200, an.text
    assert an.json()["intersections_found"] == 1
    assert an.json()["cases_created"] == 1

    # 5. Review case & enforce mandatory reason for dismissal
    cases = client.get("/api/encroachment/cases", headers=officer_headers).json()["items"]
    assert len(cases) == 1
    case_id = cases[0]["id"]

    fail_dismiss = client.put(f"/api/encroachment/cases/{case_id}/status", headers=officer_headers, json={"status": "DISMISSED"})
    assert fail_dismiss.status_code == 400

    ok_update = client.put(
        f"/api/encroachment/cases/{case_id}/status",
        headers=officer_headers,
        json={"status": "VERIFIED", "verification_reference": "TEST-REF-1", "officer_remarks": "Verified in test"},
    )
    assert ok_update.status_code == 200
    assert ok_update.json()["status"] == "VERIFIED"

    # 6. Analytics & Reports (PDF, CSV, GeoJSON)
    ov = client.get("/api/analytics/overview", headers=viewer_headers)
    assert ov.status_code == 200
    assert ov.json()["total_monitored_parcels"] == 1
    assert ov.json()["potential_encroachment_cases"] == 1

    for fmt in ("PDF", "CSV", "GEOJSON"):
        rpt = client.post("/api/reports/generate", headers=officer_headers, json={"report_type": "CASE", "export_format": fmt, "case_id": case_id})
        assert rpt.status_code == 201, rpt.text
        dl = client.get(rpt.json()["download_url"], headers=viewer_headers)
        assert dl.status_code == 200
        assert len(dl.content) > 50
