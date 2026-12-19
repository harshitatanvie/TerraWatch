"""Generate explicitly fictional TerraWatch DEMO MODE spatial datasets and synthetic GeoTIFF imagery.

Runs REAL GeoPandas/Shapely spatial intersections and risk scoring — never hardcodes overlap results.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from PIL.TiffImagePlugin import ImageFileDirectory_v2
from shapely.geometry import Polygon

try:
    import rasterio
    from rasterio.transform import from_bounds

    HAS_RASTERIO = True
except Exception:
    rasterio = None
    from_bounds = None
    HAS_RASTERIO = False

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for _p in (ROOT_DIR, BACKEND_DIR):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.base import Base
from app.database.session import SessionLocal, engine
from app.detection.change_engine import (
    compare_building_footprints,
    compute_image_difference_evidence,
)
from app.geospatial.geometry import validate_and_normalize_geometry
from app.geospatial.imagery import inspect_and_preview_image
from app.models import (
    ChangeDetectionResult,
    DetectedBuilding,
    DetectionRun,
    EncroachmentCase,
    LandOwnershipRecord,
    LandParcel,
    Report,
    RestrictedZone,
    Role,
    SatelliteImage,
    SystemSetting,
    User,
)
from app.reports.generator import (
    generate_csv_report,
    generate_geojson_report,
    generate_pdf_report,
)
from app.risk.scorer import DEFAULT_WEIGHTS
from app.services.analysis import run_encroachment_analysis_and_persist
from app.services.audit import log_audit
from app.services.notifications import create_notification


def _rect_poly(lon: float, lat: float, w_deg: float, h_deg: float) -> Polygon:
    return Polygon(
        [
            (lon, lat),
            (lon + w_deg, lat),
            (lon + w_deg, lat + h_deg),
            (lon, lat + h_deg),
            (lon, lat),
        ]
    )


def _create_synthetic_geotiff(
    out_path: Path,
    bounds: tuple[float, float, float, float],
    buildings_relative: list[tuple[float, float, float, float, tuple[int, int, int]]],
    seed: int = 42,
    brightness_shift: int = 0,
    width: int = 640,
    height: int = 480,
) -> None:
    """Create a valid EPSG:4326 GeoTIFF depicting terrain, roads, parcel outline, and roofs."""
    rng = np.random.default_rng(seed)
    base = np.zeros((height, width, 3), dtype=np.uint8)
    # Soft vegetation/terrain tone
    base[:, :, 0] = np.clip(68 + brightness_shift + rng.integers(-8, 9, (height, width)), 0, 255)
    base[:, :, 1] = np.clip(98 + brightness_shift + rng.integers(-10, 11, (height, width)), 0, 255)
    base[:, :, 2] = np.clip(64 + brightness_shift + rng.integers(-7, 8, (height, width)), 0, 255)

    img = Image.fromarray(base)
    draw = ImageDraw.Draw(img)

    # Synthetic dirt/road grid
    draw.rectangle([0, int(height * 0.48), width, int(height * 0.53)], fill=(125, 122, 114))
    draw.rectangle([int(width * 0.46), 0, int(width * 0.50), height], fill=(120, 118, 112))

    # Draw synthetic building roofs
    for x1, y1, x2, y2, color in buildings_relative:
        draw.rectangle(
            [int(x1 * width), int(y1 * height), int(x2 * width), int(y2 * height)],
            fill=color,
            outline=(38, 42, 48),
            width=2,
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if HAS_RASTERIO:
        arr = np.transpose(np.array(img), (2, 0, 1))
        transform = from_bounds(*bounds, width, height)
        with rasterio.open(
            out_path,
            "w",
            driver="GTiff",
            height=height,
            width=width,
            count=3,
            dtype=arr.dtype,
            crs="EPSG:4326",
            transform=transform,
        ) as dst:
            dst.write(arr)
    else:
        # Write standard EPSG:4326 GeoTIFF tags directly via Pillow TIFF writer
        minx, miny, maxx, maxy = bounds
        dx = (maxx - minx) / width
        dy = (maxy - miny) / height
        ifd = ImageFileDirectory_v2()
        ifd[33550] = (dx, dy, 0.0)                         # ModelPixelScaleTag
        ifd[33922] = (0.0, 0.0, 0.0, minx, maxy, 0.0)     # ModelTiepointTag
        ifd[34735] = (1, 1, 0, 3, 1024, 0, 1, 2, 1025, 0, 1, 1, 2048, 0, 1, 4326)  # GeoKeyDirectoryTag (EPSG:4326)
        img.save(out_path, format="TIFF", tiffinfo=ifd)


def seed_roles_and_users(db):
    role_defs = {
        "ADMIN": "Full administrative access across parcels, analysis, users, settings, and audits.",
        "LAND_OFFICER": "Upload boundaries and imagery, run analysis, verify cases, and generate reports.",
        "VIEWER": "Read-only access to authorized parcels, interactive map, and approved reports.",
    }
    roles = {}
    for name, desc in role_defs.items():
        r = db.query(Role).filter(Role.name == name).first()
        if not r:
            r = Role(name=name, description=desc)
            db.add(r)
            db.flush()
        roles[name] = r

    demo_users = [
        ("admin@terrawatch.demo", "Aarav Deshmukh (Demo Admin)", "ADMIN", "Central Geospatial Directorate", "Admin@12345"),
        ("officer@terrawatch.demo", "Meera Nair (Demo Officer)", "LAND_OFFICER", "District Field Survey Unit", "Officer@12345"),
        ("officer2@terrawatch.demo", "Rohan Kulkarni (Demo Officer)", "LAND_OFFICER", "Forest Buffer Monitoring Cell", "Officer@12345"),
        ("viewer@terrawatch.demo", "Ananya Rao (Demo Viewer)", "VIEWER", "Public Oversight Desk", "Viewer@12345"),
    ]
    users = {}
    for email, full_name, role_name, dept, pwd in demo_users:
        u = db.query(User).filter(User.email == email).first()
        if not u:
            u = User(
                email=email,
                full_name=full_name,
                department=dept,
                password_hash=hash_password(pwd),
                role_id=roles[role_name].id,
                is_active=True,
                is_demo=True,
            )
            db.add(u)
            db.flush()
        users[email] = u
    return users


def build_demo_dataset_definitions():
    # Six explicitly fictional land parcels centered around synthetic grid near (77.59, 12.97)
    parcels_spec = [
        {
            "parcel_code": "DEMO-GOV-001",
            "name": "North Revenue Plot A (Fictional)",
            "ownership_category": "GOVERNMENT_LAND",
            "state": "Karnataka (Demo)",
            "district": "Bengaluru North (Demo)",
            "locality": "Sector 4 Civic Reserve",
            "verification_status": "VERIFIED",
            "description": "Fictional demonstration parcel representing a fenced civic reserve lot.",
            "poly": _rect_poly(77.5840, 12.9720, 0.0022, 0.0018),
        },
        {
            "parcel_code": "DEMO-GOV-002",
            "name": "East Transit Corridor Parcel (Fictional)",
            "ownership_category": "GOVERNMENT_LAND",
            "state": "Karnataka (Demo)",
            "district": "Bengaluru East (Demo)",
            "locality": "Kaveri Bypass Zone",
            "verification_status": "VERIFIED",
            "description": "Fictional demonstration government land parcel reserved for future transit infrastructure.",
            "poly": _rect_poly(77.5880, 12.9722, 0.0024, 0.0016),
        },
        {
            "parcel_code": "DEMO-PUB-003",
            "name": "Lakefront Civic Park (Fictional)",
            "ownership_category": "PUBLIC_LAND",
            "state": "Karnataka (Demo)",
            "district": "Bengaluru South (Demo)",
            "locality": "Willow Tank Promenade",
            "verification_status": "VERIFIED",
            "description": "Fictional public park parcel adjacent to a wetland buffer zone.",
            "poly": _rect_poly(77.5842, 12.9682, 0.0025, 0.0017),
        },
        {
            "parcel_code": "DEMO-FOR-004",
            "name": "Greenbelt Forest Compartment 7 (Fictional)",
            "ownership_category": "FOREST_AREA",
            "state": "Karnataka (Demo)",
            "district": "Bengaluru North (Demo)",
            "locality": "Northern Canopy Belt",
            "verification_status": "VERIFIED",
            "description": "Fictional protected urban forest compartment for DEMO MODE testing.",
            "poly": _rect_poly(77.5882, 12.9680, 0.0026, 0.0020),
        },
        {
            "parcel_code": "DEMO-PRT-005",
            "name": "Heritage Waterworks Buffer (Fictional)",
            "ownership_category": "PROTECTED_ZONE",
            "state": "Karnataka (Demo)",
            "district": "Bengaluru Central (Demo)",
            "locality": "Old Aqueduct Precinct",
            "verification_status": "PENDING_REVIEW",
            "description": "Fictional heritage conservation parcel awaiting survey confirmation.",
            "poly": _rect_poly(77.5920, 12.9702, 0.0021, 0.0020),
        },
        {
            "parcel_code": "DEMO-PUB-006",
            "name": "West Community Playfield (Fictional)",
            "ownership_category": "PUBLIC_LAND",
            "state": "Karnataka (Demo)",
            "district": "Bengaluru West (Demo)",
            "locality": "Subhash Extension",
            "verification_status": "UNVERIFIED",
            "description": "Fictional unverified public playfield boundary for testing provisional risk scoring.",
            "poly": _rect_poly(77.5806, 12.9698, 0.0021, 0.0018),
        },
    ]

    restricted_spec = [
        {
            "zone_code": "DEMO-RZ-001",
            "name": "Urban Wetland Protection Buffer (Fictional)",
            "zone_type": "WETLAND_BUFFER",
            "restriction_level": 92,
            "district": "Bengaluru South (Demo)",
            "description": "Fictional wetland buffer overlapping the southern park edge.",
            "poly": _rect_poly(77.5850, 12.9676, 0.0018, 0.0014),
        },
        {
            "zone_code": "DEMO-RZ-002",
            "name": "Core Canopy Sanctuary Buffer (Fictional)",
            "zone_type": "FOREST_RESERVE",
            "restriction_level": 96,
            "district": "Bengaluru North (Demo)",
            "description": "Fictional high-restriction forest buffer.",
            "poly": _rect_poly(77.5880, 12.9678, 0.0030, 0.0024),
        },
        {
            "zone_code": "DEMO-RZ-003",
            "name": "Aqueduct Heritage Zone (Fictional)",
            "zone_type": "HERITAGE_BUFFER",
            "restriction_level": 88,
            "district": "Bengaluru Central (Demo)",
            "description": "Fictional restricted heritage perimeter.",
            "poly": _rect_poly(77.5918, 12.9700, 0.0025, 0.0023),
        },
    ]

    # 24 fictional building footprints (fully contained, partial overlaps, proximity, and non-overlapping)
    buildings_spec = [
        # Parcel 1 (77.5840-77.5862, 12.9720-12.9738)
        ("DEMO-BLD-001", _rect_poly(77.5844, 12.9725, 0.00028, 0.00022), 0.94, "NEW", "2026-10-18", "Warehouse Shed (Demo)"),
        ("DEMO-BLD-002", _rect_poly(77.5859, 12.9723, 0.00045, 0.00022), 0.89, "NEW", "2026-08-12", "Partial Commercial Wing (Demo)"),
        ("DEMO-BLD-003", _rect_poly(77.5849, 12.9733, 0.00020, 0.00018), 0.82, "MODIFIED", "2026-05-09", "Expanded Outbuilding (Demo)"),
        ("DEMO-BLD-004", _rect_poly(77.5842, 12.9739, 0.00022, 0.00016), 0.87, "EXISTING", "2025-01-14", "Adjacent Residence (Outside)"),
        # Parcel 2 (77.5880-77.5904, 12.9722-12.9738)
        ("DEMO-BLD-005", _rect_poly(77.5886, 12.9726, 0.00032, 0.00024), 0.91, "NEW", "2026-11-04", "New Concrete Structure (Demo)"),
        ("DEMO-BLD-006", _rect_poly(77.5902, 12.9727, 0.00042, 0.00020), 0.86, "NEW", "2026-09-22", "East Boundary Extension (Demo)"),
        ("DEMO-BLD-007", _rect_poly(77.5894, 12.9731, 0.00018, 0.00016), 0.78, "EXISTING", "2025-01-15", "Utility Cabin (Demo)"),
        ("DEMO-BLD-008", _rect_poly(77.5907, 12.9732, 0.00022, 0.00020), 0.90, "EXISTING", "2025-01-15", "External Building (Clear)"),
        # Parcel 3 (77.5842-77.5867, 12.9682-12.9699)
        ("DEMO-BLD-009", _rect_poly(77.5853, 12.9684, 0.00026, 0.00020), 0.93, "NEW", "2026-07-19", "Lakefront Structure (Demo)"),
        ("DEMO-BLD-010", _rect_poly(77.5864, 12.9688, 0.00048, 0.00024), 0.88, "MODIFIED", "2026-04-11", "Partially Encroaching Shed (Demo)"),
        ("DEMO-BLD-011", _rect_poly(77.5846, 12.9692, 0.00019, 0.00015), 0.76, "EXISTING", "2025-01-15", "Park Kiosk (Demo)"),
        ("DEMO-BLD-012", _rect_poly(77.5837, 12.9686, 0.00025, 0.00020), 0.92, "EXISTING", "2025-01-15", "Nearby Private Home (Clear)"),
        # Parcel 4 (77.5882-77.5908, 12.9680-12.9700)
        ("DEMO-BLD-013", _rect_poly(77.5888, 12.9685, 0.00038, 0.00028), 0.96, "NEW", "2026-11-28", "Unpermitted Block Structure (Demo)"),
        ("DEMO-BLD-014", _rect_poly(77.5897, 12.9691, 0.00030, 0.00022), 0.92, "NEW", "2026-06-30", "Forest Clearing Structure (Demo)"),
        ("DEMO-BLD-015", _rect_poly(77.5906, 12.9683, 0.00040, 0.00021), 0.84, "MODIFIED", "2026-03-14", "Border Shed Expansion (Demo)"),
        ("DEMO-BLD-016", _rect_poly(77.5880, 12.9702, 0.00022, 0.00018), 0.85, "EXISTING", "2025-01-15", "Roadside Structure (Outside)"),
        # Parcel 5 (77.5920-77.5941, 12.9702-12.9722)
        ("DEMO-BLD-017", _rect_poly(77.5925, 12.9708, 0.00029, 0.00025), 0.95, "NEW", "2026-12-03", "Heritage Buffer Construction (Demo)"),
        ("DEMO-BLD-018", _rect_poly(77.5938, 12.9714, 0.00046, 0.00020), 0.81, "NEW", "2026-09-05", "East Wall Encroachment (Demo)"),
        ("DEMO-BLD-019", _rect_poly(77.5923, 12.9724, 0.00024, 0.00019), 0.88, "EXISTING", "2025-01-15", "Outside Shop Row (Clear)"),
        # Parcel 6 (77.5806-77.5827, 12.9698-12.9716)
        ("DEMO-BLD-020", _rect_poly(77.5811, 12.9703, 0.00022, 0.00018), 0.72, "NEW", "2026-08-29", "Temporary Shed (Demo)"),
        ("DEMO-BLD-021", _rect_poly(77.5825, 12.9707, 0.00038, 0.00018), 0.77, "MODIFIED", "2026-02-18", "Corner Extension (Demo)"),
        # Non-overlapping clear buildings & one removed building for change timeline
        ("DEMO-BLD-022", _rect_poly(77.5868, 12.9712, 0.00026, 0.00022), 0.91, "EXISTING", "2025-01-15", "Private Apartment (Clear)"),
        ("DEMO-BLD-023", _rect_poly(77.5872, 12.9700, 0.00022, 0.00020), 0.88, "EXISTING", "2025-01-15", "Private Office (Clear)"),
        ("DEMO-BLD-024", _rect_poly(77.5846, 12.9722, 0.00018, 0.00015), 0.79, "REMOVED", "2025-01-15", "Demolished Old Shed (Demo)"),
    ]
    return parcels_spec, restricted_spec, buildings_spec


def generate_demo_data(reset_existing: bool = False) -> dict:
    settings = get_settings()
    settings.ensure_storage_dirs()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        users = seed_roles_and_users(db)
        admin = users["admin@terrawatch.demo"]
        officer = users["officer@terrawatch.demo"]

        # Seed default settings
        if not db.get(SystemSetting, "risk_weights"):
            db.add(SystemSetting(key="risk_weights", value=DEFAULT_WEIGHTS, description="Default risk scoring weights", updated_by_id=admin.id))
        if not db.get(SystemSetting, "boundary_tolerance_m"):
            db.add(SystemSetting(key="boundary_tolerance_m", value={"value": 1.0}, description="Default boundary tolerance (m)", updated_by_id=admin.id))
        if not db.get(SystemSetting, "proximity_thresholds_m"):
            db.add(SystemSetting(key="proximity_thresholds_m", value={"values": [5, 10, 25, 50]}, description="Proximity alert thresholds (m)", updated_by_id=admin.id))

        if reset_existing:
            for model in (EncroachmentCase, ChangeDetectionResult, DetectedBuilding, DetectionRun, SatelliteImage, RestrictedZone, LandOwnershipRecord, LandParcel, Report):
                db.query(model).filter(model.is_demo.is_(True)).delete()
            db.commit()

        existing_parcels = db.query(LandParcel).filter(LandParcel.is_demo.is_(True)).count()
        if existing_parcels > 0 and not reset_existing:
            db.commit()
            return {"status": "skipped", "message": "Demo dataset already exists.", "parcels": existing_parcels}

        parcels_spec, restricted_spec, buildings_spec = build_demo_dataset_definitions()

        # Save portable GeoJSON sample files in datasets/
        sample_p_dir = ROOT_DIR / "datasets" / "sample_parcels"
        sample_b_dir = ROOT_DIR / "datasets" / "sample_buildings"
        sample_s_dir = ROOT_DIR / "datasets" / "sample_satellite"
        sample_p_dir.mkdir(parents=True, exist_ok=True)
        sample_b_dir.mkdir(parents=True, exist_ok=True)
        sample_s_dir.mkdir(parents=True, exist_ok=True)

        p_features_export = []
        created_parcels = {}
        for spec in parcels_spec:
            _, meta = validate_and_normalize_geometry(spec["poly"])
            p = LandParcel(
                parcel_code=spec["parcel_code"],
                name=spec["name"],
                ownership_category=spec["ownership_category"],
                state=spec["state"],
                district=spec["district"],
                locality=spec["locality"],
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
                uploaded_filename="sample_parcels.geojson",
                uploaded_by_id=admin.id,
                verification_status=spec["verification_status"],
                description=spec["description"],
                is_demo=True,
            )
            db.add(p)
            db.flush()
            db.add(
                LandOwnershipRecord(
                    parcel_id=p.id,
                    reference_number=f"DEMO-DEED-{spec['parcel_code'][-3:]}",
                    owner_authority="Fictional Demonstration Land Authority",
                    record_type="DEMO_REFERENCE",
                    effective_date="2020-01-01",
                    notes="Explicitly fictional record created for TerraWatch DEMO MODE.",
                    is_verified=(spec["verification_status"] == "VERIFIED"),
                    is_demo=True,
                )
            )
            created_parcels[spec["parcel_code"]] = p
            p_features_export.append(
                {
                    "type": "Feature",
                    "geometry": meta["geom_geojson"],
                    "properties": {
                        "parcel_code": spec["parcel_code"],
                        "name": spec["name"],
                        "ownership_category": spec["ownership_category"],
                        "state": spec["state"],
                        "district": spec["district"],
                        "locality": spec["locality"],
                        "is_demo": True,
                    },
                }
            )

        (sample_p_dir / "demo_government_parcels.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "features": p_features_export}, indent=2), encoding="utf-8"
        )

        # Restricted zones
        for rz in restricted_spec:
            _, meta = validate_and_normalize_geometry(rz["poly"])
            db.add(
                RestrictedZone(
                    zone_code=rz["zone_code"],
                    name=rz["name"],
                    zone_type=rz["zone_type"],
                    restriction_level=rz["restriction_level"],
                    state="Karnataka (Demo)",
                    district=rz["district"],
                    area_sqm=meta["area_sqm"],
                    projected_crs=meta["projected_crs"],
                    geom_wkt=meta["geom_wkt"],
                    geom_geojson=meta["geom_geojson"],
                    description=rz["description"],
                    is_demo=True,
                )
            )

        # Synthetic georeferenced GeoTIFF imagery (Jan 2025 vs Dec 2026)
        hist_tif = sample_s_dir / "demo_north_plot_2025_01.tif"
        recent_tif = sample_s_dir / "demo_north_plot_2026_12.tif"
        tif_bounds = (77.5835, 12.9715, 77.5868, 12.9744)
        _create_synthetic_geotiff(
            hist_tif,
            tif_bounds,
            buildings_relative=[
                (0.28, 0.22, 0.36, 0.32, (165, 152, 136)),
                (0.16, 0.62, 0.24, 0.72, (150, 148, 142)),
            ],
            seed=101,
            brightness_shift=0,
        )
        _create_synthetic_geotiff(
            recent_tif,
            tif_bounds,
            buildings_relative=[
                (0.28, 0.22, 0.38, 0.34, (175, 156, 138)),  # modified
                (0.27, 0.56, 0.38, 0.69, (198, 120, 92)),   # new structure
                (0.72, 0.58, 0.87, 0.71, (192, 118, 88)),   # new partial overlap
            ],
            seed=202,
            brightness_shift=8,
        )

        hist_preview = settings.storage_path / "imagery" / "demo_north_2025_preview.png"
        recent_preview = settings.storage_path / "imagery" / "demo_north_2026_preview.png"
        hist_meta = inspect_and_preview_image(hist_tif, hist_preview)
        recent_meta = inspect_and_preview_image(recent_tif, recent_preview)

        img_hist = SatelliteImage(
            image_code="DEMO-IMG-2025",
            title="North Revenue Plot — Historical Baseline (Jan 2025 Synthetic Demo)",
            parcel_id=created_parcels["DEMO-GOV-001"].id,
            filename=hist_tif.name,
            stored_path=str(hist_tif),
            preview_path=hist_meta["preview_path"],
            file_format="TIF",
            file_size_bytes=hist_tif.stat().st_size,
            acquisition_date="2025-01-15",
            source_provider="Synthetic Demo GeoTIFF Generator",
            crs=hist_meta["crs"],
            is_georeferenced=True,
            preview_only=False,
            bounds=hist_meta["bounds"],
            width_px=hist_meta["width_px"],
            height_px=hist_meta["height_px"],
            band_count=hist_meta["band_count"],
            resolution_m=hist_meta["resolution_m"],
            cloud_cover_pct=4.5,
            normalization_status="NORMALIZED_DEMO",
            uploaded_by_id=officer.id,
            notes="Synthetic EPSG:4326 GeoTIFF generated strictly for DEMO MODE verification.",
            is_demo=True,
        )
        img_recent = SatelliteImage(
            image_code="DEMO-IMG-2026",
            title="North Revenue Plot — Recent Capture (Dec 2026 Synthetic Demo)",
            parcel_id=created_parcels["DEMO-GOV-001"].id,
            filename=recent_tif.name,
            stored_path=str(recent_tif),
            preview_path=recent_meta["preview_path"],
            file_format="TIF",
            file_size_bytes=recent_tif.stat().st_size,
            acquisition_date="2026-12-01",
            source_provider="Synthetic Demo GeoTIFF Generator",
            crs=recent_meta["crs"],
            is_georeferenced=True,
            preview_only=False,
            bounds=recent_meta["bounds"],
            width_px=recent_meta["width_px"],
            height_px=recent_meta["height_px"],
            band_count=recent_meta["band_count"],
            resolution_m=recent_meta["resolution_m"],
            cloud_cover_pct=2.1,
            normalization_status="NORMALIZED_DEMO",
            uploaded_by_id=officer.id,
            notes="Synthetic EPSG:4326 GeoTIFF with new test rooftops for temporal change testing.",
            is_demo=True,
        )
        db.add_all([img_hist, img_recent])
        db.flush()

        # Detection run + 24 fictional building footprints
        now = datetime.now(timezone.utc)
        run = DetectionRun(
            run_code="DEMO-DET-0001",
            image_id=img_recent.id,
            parcel_id=created_parcels["DEMO-GOV-001"].id,
            mode="DEMO_MODE",
            model_name="DEMO MODE (Synthetic Fictional Footprints — Not Real AI Inference)",
            status="COMPLETED",
            confidence_threshold=0.35,
            iou_threshold=0.45,
            tile_size=640,
            tile_overlap=128,
            tiles_processed=4,
            buildings_detected=len(buildings_spec),
            started_at=now,
            completed_at=now,
            summary={"demo_mode": True, "note": "Generated by scripts/generate_demo_data.py"},
            triggered_by_id=officer.id,
            is_demo=True,
        )
        db.add(run)
        db.flush()

        b_features_export = []
        all_buildings_dicts = []
        for code, poly, conf, c_status, d_date, label in buildings_spec:
            _, meta = validate_and_normalize_geometry(poly)
            b = DetectedBuilding(
                building_code=code,
                detection_run_id=run.id,
                image_id=img_recent.id if code in ("DEMO-BLD-001", "DEMO-BLD-002", "DEMO-BLD-003") else None,
                label=label,
                confidence=conf,
                source="DEMO_MODE",
                change_status=c_status,
                detected_date=d_date,
                centroid_lat=meta["centroid_lat"],
                centroid_lon=meta["centroid_lon"],
                area_sqm=meta["area_sqm"],
                projected_crs=meta["projected_crs"],
                geom_wkt=meta["geom_wkt"],
                geom_geojson=meta["geom_geojson"],
                is_demo=True,
            )
            db.add(b)
            db.flush()
            all_buildings_dicts.append(
                {
                    "id": b.id,
                    "building_code": b.building_code,
                    "area_sqm": b.area_sqm,
                    "confidence": b.confidence,
                    "geom_wkt": b.geom_wkt,
                    "change_status": c_status,
                    "detected_date": d_date,
                }
            )
            b_features_export.append(
                {
                    "type": "Feature",
                    "geometry": meta["geom_geojson"],
                    "properties": {
                        "building_code": code,
                        "label": label,
                        "confidence": conf,
                        "change_status": c_status,
                        "detected_date": d_date,
                        "is_demo": True,
                    },
                }
            )
        (sample_b_dir / "demo_building_footprints.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "features": b_features_export}, indent=2), encoding="utf-8"
        )

        # REAL temporal change detection on demo footprints + synthetic GeoTIFF pixel diff
        hist_b = [b for b in all_buildings_dicts if b["change_status"] in ("EXISTING", "REMOVED")]
        recent_b = [b for b in all_buildings_dicts if b["change_status"] != "REMOVED"]
        fp_diff = compare_building_footprints(hist_b, recent_b)
        img_diff = compute_image_difference_evidence(hist_preview, recent_preview)
        db.add(
            ChangeDetectionResult(
                comparison_code="DEMO-CHG-0001",
                parcel_id=created_parcels["DEMO-GOV-001"].id,
                historical_image_id=img_hist.id,
                recent_image_id=img_recent.id,
                historical_date="2025-01-15",
                recent_date="2026-12-01",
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
                details={**fp_diff, "brightness_delta": img_diff["brightness_delta"]},
                created_by_id=officer.id,
                is_demo=True,
            )
        )
        db.commit()

        # Run ACTUAL Shapely/GeoPandas spatial intersection + explainable risk scoring!
        analysis_summary = run_encroachment_analysis_and_persist(
            db,
            boundary_tolerance_m=1.0,
            proximity_threshold_m=10.0,
            include_proximity_alerts=True,
            actor=admin,
            is_demo=True,
        )

        # Assign a couple of cases and move statuses to demonstrate realistic lifecycle
        cases = db.query(EncroachmentCase).order_by(EncroachmentCase.risk_score.desc()).all()
        if len(cases) >= 4:
            cases[0].assigned_officer_id = officer.id
            cases[0].status = "VERIFICATION_REQUIRED"
            cases[0].officer_remarks = "Scheduled joint field survey with boundary GPS team (DEMO note)."
            cases[1].assigned_officer_id = officer.id
            cases[1].status = "UNDER_REVIEW"
            cases[1].officer_remarks = "Cross-checking historical lease permissions (DEMO note)."
            cases[2].assigned_officer_id = users["officer2@terrawatch.demo"].id
            cases[2].status = "VERIFIED"
            cases[2].verification_reference = "DEMO-REF-2026-014"
            cases[2].officer_remarks = "Confirmed sample overlap during field walkthrough (DEMO)."
            cases[-1].status = "DISMISSED"
            cases[-1].decision_reason = "Temporary shade structure outside active claim scope (DEMO)."
            db.commit()

        # Generate sample reports (PDF, CSV, GeoJSON)
        rpt_dir = settings.storage_path / "reports"
        rpt_headers = ["Case", "Parcel", "Building", "Overlap m²", "%", "Risk", "Category", "Status"]
        rpt_rows = [
            [
                c.case_code,
                c.parcel.parcel_code if c.parcel else "-",
                c.building.building_code if c.building else "-",
                f"{c.overlap_area_sqm:.1f}",
                f"{c.overlap_percentage:.1f}%",
                f"{c.risk_score:.1f}",
                c.risk_category,
                c.status,
            ]
            for c in cases
        ]
        pdf_path = rpt_dir / "DEMO-RPT-0001.pdf"
        generate_pdf_report(
            pdf_path,
            "TerraWatch Demo Monthly Monitoring Report",
            "MONTHLY",
            [
                ("Monitored Parcels", str(len(parcels_spec))),
                ("Detected Footprints", str(len(buildings_spec))),
                ("Potential Cases", str(len(cases))),
                ("Affected Area", f"{sum(c.overlap_area_sqm for c in cases):,.1f} m²"),
            ],
            rpt_headers,
            rpt_rows,
            notes=["Generated from real projected-CRS Shapely intersections on fictional DEMO data."],
            is_demo=True,
        )
        csv_path = rpt_dir / "DEMO-RPT-0002.csv"
        generate_csv_report(csv_path, rpt_headers, rpt_rows)
        geojson_path = rpt_dir / "DEMO-RPT-0003.geojson"
        generate_geojson_report(
            geojson_path,
            [
                {
                    "type": "Feature",
                    "geometry": c.overlap_geom_geojson or {"type": "Point", "coordinates": [c.centroid_lon, c.centroid_lat]},
                    "properties": {"case_code": c.case_code, "risk_score": c.risk_score, "status": c.status, "is_demo": True},
                }
                for c in cases
            ],
            metadata={"is_demo": True, "title": "Demo Cases GeoJSON Export"},
        )
        for code, title, rtype, fmt, pth in [
            ("DEMO-RPT-0001", "Demo Monthly Monitoring Report", "MONTHLY", "PDF", pdf_path),
            ("DEMO-RPT-0002", "Demo Potential Cases Export", "CASE", "CSV", csv_path),
            ("DEMO-RPT-0003", "Demo Overlap Polygons Export", "CASE", "GEOJSON", geojson_path),
        ]:
            db.add(
                Report(
                    report_code=code,
                    title=title,
                    report_type=rtype,
                    export_format=fmt,
                    stored_path=str(pth),
                    file_size_bytes=pth.stat().st_size,
                    filters_used={"demo": True},
                    generated_by_id=admin.id,
                    is_demo=True,
                )
            )

        create_notification(
            db,
            title="DEMO MODE Active",
            message=(
                "TerraWatch is populated with fictional DEMO land parcels, building footprints, "
                "and synthetic GeoTIFF imagery. All spatial overlaps and risk scores were computed "
                "by the real geospatial engine."
            ),
            severity="INFO",
        )
        log_audit(
            db,
            action="DEMO_DATA_INITIALIZED",
            resource_type="SYSTEM",
            summary=f"Seeded {len(parcels_spec)} parcels, {len(buildings_spec)} buildings, {analysis_summary['cases_created']} computed cases.",
            details=analysis_summary,
            actor=admin,
        )
        db.commit()

        return {
            "status": "ok",
            "parcels": len(parcels_spec),
            "restricted_zones": len(restricted_spec),
            "buildings": len(buildings_spec),
            "analysis": analysis_summary,
            "temporal_change": {
                "new": fp_diff["new_buildings_count"],
                "removed": fp_diff["removed_buildings_count"],
                "modified": fp_diff["modified_buildings_count"],
                "pixel_diff_pct": img_diff["pixel_diff_pct"],
            },
        }
    finally:
        db.close()


if __name__ == "__main__":
    reset = "--reset" in sys.argv
    summary = generate_demo_data(reset_existing=reset)
    print(json.dumps(summary, indent=2))
