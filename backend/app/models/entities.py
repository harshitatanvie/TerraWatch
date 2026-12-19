import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Role(Base, TimestampMixin):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    users: Mapped[list["User"]] = relationship(back_populates="role")


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    department: Mapped[str] = mapped_column(String(150), default="Land Monitoring Division")
    phone: Mapped[str] = mapped_column(String(40), default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    role: Mapped["Role"] = relationship(back_populates="users")
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped["User"] = relationship(back_populates="refresh_tokens")


class LandParcel(Base, TimestampMixin):
    __tablename__ = "land_parcels"
    __table_args__ = (
        Index("ix_land_parcels_state_district", "state", "district"),
        Index("ix_land_parcels_category", "ownership_category"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    parcel_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    ownership_category: Mapped[str] = mapped_column(String(60), nullable=False)
    # e.g., GOVERNMENT_LAND, PUBLIC_LAND, FOREST_AREA, PROTECTED_ZONE, RESTRICTED_ZONE
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    locality: Mapped[str] = mapped_column(String(150), default="")
    centroid_lat: Mapped[float] = mapped_column(Float, nullable=False)
    centroid_lon: Mapped[float] = mapped_column(Float, nullable=False)
    area_sqm: Mapped[float] = mapped_column(Float, nullable=False)
    perimeter_m: Mapped[float] = mapped_column(Float, default=0.0)
    projected_crs: Mapped[str] = mapped_column(String(40), nullable=False)
    source_crs: Mapped[str] = mapped_column(String(40), default="EPSG:4326")
    geom_wkt: Mapped[str] = mapped_column(Text, nullable=False)
    geom_geojson: Mapped[dict] = mapped_column(JSON, nullable=False)
    geom_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    bbox: Mapped[dict] = mapped_column(JSON, nullable=False)  # minx, miny, maxx, maxy
    uploaded_filename: Mapped[str] = mapped_column(String(255), default="")
    uploaded_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(40), default="UNVERIFIED")
    # VERIFIED, UNVERIFIED, PENDING_REVIEW
    description: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    ownership_records: Mapped[list["LandOwnershipRecord"]] = relationship(
        back_populates="parcel", cascade="all, delete-orphan"
    )
    satellite_images: Mapped[list["SatelliteImage"]] = relationship(back_populates="parcel")
    cases: Mapped[list["EncroachmentCase"]] = relationship(back_populates="parcel")


class LandOwnershipRecord(Base, TimestampMixin):
    __tablename__ = "land_ownership_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    parcel_id: Mapped[str] = mapped_column(
        ForeignKey("land_parcels.id", ondelete="CASCADE"), index=True
    )
    reference_number: Mapped[str] = mapped_column(String(100), nullable=False)
    owner_authority: Mapped[str] = mapped_column(String(200), nullable=False)
    record_type: Mapped[str] = mapped_column(String(60), default="OFFICIAL_DEED")
    effective_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    parcel: Mapped["LandParcel"] = relationship(back_populates="ownership_records")


class RestrictedZone(Base, TimestampMixin):
    __tablename__ = "restricted_zones"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    zone_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(60), nullable=False)
    # FOREST_RESERVE, WETLAND_BUFFER, HERITAGE_BUFFER, DEFENSE_BUFFER, WATER_BODY
    restriction_level: Mapped[int] = mapped_column(Integer, default=80)  # 0-100
    state: Mapped[str] = mapped_column(String(100), default="")
    district: Mapped[str] = mapped_column(String(100), default="")
    area_sqm: Mapped[float] = mapped_column(Float, nullable=False)
    projected_crs: Mapped[str] = mapped_column(String(40), default="EPSG:32643")
    geom_wkt: Mapped[str] = mapped_column(Text, nullable=False)
    geom_geojson: Mapped[dict] = mapped_column(JSON, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class SatelliteImage(Base, TimestampMixin):
    __tablename__ = "satellite_images"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    image_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    parcel_id: Mapped[str | None] = mapped_column(
        ForeignKey("land_parcels.id", ondelete="SET NULL"), nullable=True, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    preview_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_format: Mapped[str] = mapped_column(String(20), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    acquisition_date: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    source_provider: Mapped[str] = mapped_column(String(120), default="Uploaded Imagery")
    crs: Mapped[str | None] = mapped_column(String(60), nullable=True)
    is_georeferenced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preview_only: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    bounds: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # minx,miny,maxx,maxy
    width_px: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height_px: Mapped[int | None] = mapped_column(Integer, nullable=True)
    band_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolution_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    cloud_cover_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    normalization_status: Mapped[str] = mapped_column(String(40), default="RAW")
    uploaded_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    parcel: Mapped["LandParcel | None"] = relationship(back_populates="satellite_images")


class DetectionRun(Base, TimestampMixin):
    __tablename__ = "detection_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    image_id: Mapped[str | None] = mapped_column(
        ForeignKey("satellite_images.id", ondelete="SET NULL"), nullable=True, index=True
    )
    parcel_id: Mapped[str | None] = mapped_column(
        ForeignKey("land_parcels.id", ondelete="SET NULL"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String(30), default="DEMO_MODE")  # MODEL_INFERENCE | DEMO_MODE | UPLOADED_FOOTPRINTS
    model_name: Mapped[str] = mapped_column(String(150), default="None (Demo Mode)")
    model_checkpoint: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(30), default="PENDING")  # PENDING, RUNNING, COMPLETED, FAILED
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.35)
    iou_threshold: Mapped[float] = mapped_column(Float, default=0.45)
    tile_size: Mapped[int] = mapped_column(Integer, default=640)
    tile_overlap: Mapped[int] = mapped_column(Integer, default=128)
    tiles_processed: Mapped[int] = mapped_column(Integer, default=0)
    buildings_detected: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    triggered_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    buildings: Mapped[list["DetectedBuilding"]] = relationship(
        back_populates="detection_run", cascade="all, delete-orphan"
    )


class DetectedBuilding(Base, TimestampMixin):
    __tablename__ = "detected_buildings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    building_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    detection_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("detection_runs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    image_id: Mapped[str | None] = mapped_column(
        ForeignKey("satellite_images.id", ondelete="SET NULL"), nullable=True
    )
    label: Mapped[str] = mapped_column(String(120), default="Structure")
    confidence: Mapped[float] = mapped_column(Float, default=0.85)
    source: Mapped[str] = mapped_column(String(40), default="DEMO_MODE")
    # MODEL_INFERENCE | DEMO_MODE | UPLOADED_GEOJSON
    change_status: Mapped[str] = mapped_column(String(40), default="EXISTING")
    # EXISTING | NEW | MODIFIED | REMOVED
    detected_date: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    centroid_lat: Mapped[float] = mapped_column(Float, nullable=False)
    centroid_lon: Mapped[float] = mapped_column(Float, nullable=False)
    area_sqm: Mapped[float] = mapped_column(Float, nullable=False)
    projected_crs: Mapped[str] = mapped_column(String(40), nullable=False)
    geom_wkt: Mapped[str] = mapped_column(Text, nullable=False)
    geom_geojson: Mapped[dict] = mapped_column(JSON, nullable=False)
    bbox_pixel: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    detection_run: Mapped["DetectionRun | None"] = relationship(back_populates="buildings")


class ChangeDetectionResult(Base, TimestampMixin):
    __tablename__ = "change_detection_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    comparison_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    parcel_id: Mapped[str | None] = mapped_column(
        ForeignKey("land_parcels.id", ondelete="SET NULL"), nullable=True, index=True
    )
    historical_image_id: Mapped[str | None] = mapped_column(
        ForeignKey("satellite_images.id", ondelete="SET NULL"), nullable=True
    )
    recent_image_id: Mapped[str | None] = mapped_column(
        ForeignKey("satellite_images.id", ondelete="SET NULL"), nullable=True
    )
    historical_date: Mapped[str] = mapped_column(String(32), nullable=False)
    recent_date: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="COMPLETED")
    method: Mapped[str] = mapped_column(String(60), default="FOOTPRINT_GEOMETRY_AND_OPENCV_DIFF")
    new_buildings_count: Mapped[int] = mapped_column(Integer, default=0)
    removed_buildings_count: Mapped[int] = mapped_column(Integer, default=0)
    modified_buildings_count: Mapped[int] = mapped_column(Integer, default=0)
    unchanged_buildings_count: Mapped[int] = mapped_column(Integer, default=0)
    net_area_change_sqm: Mapped[float] = mapped_column(Float, default=0.0)
    pixel_diff_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    uncertainty_reasons: Mapped[list] = mapped_column(JSON, default=list)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class EncroachmentCase(Base, TimestampMixin):
    __tablename__ = "encroachment_cases"
    __table_args__ = (
        UniqueConstraint("parcel_id", "building_id", name="uq_case_parcel_building"),
        Index("ix_cases_status_risk", "status", "risk_category"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    parcel_id: Mapped[str] = mapped_column(
        ForeignKey("land_parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    building_id: Mapped[str] = mapped_column(
        ForeignKey("detected_buildings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    historical_image_id: Mapped[str | None] = mapped_column(
        ForeignKey("satellite_images.id", ondelete="SET NULL"), nullable=True
    )
    recent_image_id: Mapped[str | None] = mapped_column(
        ForeignKey("satellite_images.id", ondelete="SET NULL"), nullable=True
    )
    assigned_officer_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    intersection_type: Mapped[str] = mapped_column(String(40), nullable=False)
    # FULLY_CONTAINED | PARTIAL_OVERLAP | PROXIMITY_ALERT
    overlap_area_sqm: Mapped[float] = mapped_column(Float, nullable=False)
    building_area_sqm: Mapped[float] = mapped_column(Float, nullable=False)
    overlap_percentage: Mapped[float] = mapped_column(Float, nullable=False)
    boundary_distance_m: Mapped[float] = mapped_column(Float, default=0.0)
    boundary_tolerance_m: Mapped[float] = mapped_column(Float, default=1.0)
    overlap_geom_geojson: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    centroid_lat: Mapped[float] = mapped_column(Float, nullable=False)
    centroid_lon: Mapped[float] = mapped_column(Float, nullable=False)
    detection_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    risk_category: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    # LOW | MEDIUM | HIGH | CRITICAL
    status: Mapped[str] = mapped_column(String(40), default="NEW", nullable=False, index=True)
    # NEW | UNDER_REVIEW | VERIFICATION_REQUIRED | VERIFIED | DISMISSED | RESOLVED
    detection_date: Mapped[str] = mapped_column(String(32), nullable=False)
    officer_remarks: Mapped[str] = mapped_column(Text, default="")
    decision_reason: Mapped[str] = mapped_column(Text, default="")
    verification_reference: Mapped[str] = mapped_column(String(120), default="")
    legal_disclaimer: Mapped[str] = mapped_column(
        Text,
        default=(
            "INDICATOR ONLY: Automated spatial overlap or AI detection indicates potential "
            "encroachment requiring human field verification and official ownership review. "
            "It is not legal proof of unauthorized occupation."
        ),
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    parcel: Mapped["LandParcel"] = relationship(back_populates="cases")
    building: Mapped["DetectedBuilding"] = relationship()
    assigned_officer: Mapped["User | None"] = relationship(foreign_keys=[assigned_officer_id])
    risk_assessment: Mapped["RiskAssessment | None"] = relationship(
        back_populates="case", uselist=False, cascade="all, delete-orphan"
    )
    evidence_items: Mapped[list["CaseEvidence"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    history: Mapped[list["CaseHistory"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )


class RiskAssessment(Base, TimestampMixin):
    __tablename__ = "risk_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str] = mapped_column(
        ForeignKey("encroachment_cases.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(20), nullable=False)
    is_provisional: Mapped[bool] = mapped_column(Boolean, default=False)
    data_quality_label: Mapped[str] = mapped_column(String(30), default="MODERATE")
    weights: Mapped[dict] = mapped_column(JSON, nullable=False)
    factors: Mapped[dict] = mapped_column(JSON, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    formula_version: Mapped[str] = mapped_column(String(20), default="v1.0")

    case: Mapped["EncroachmentCase"] = relationship(back_populates="risk_assessment")


class CaseEvidence(Base, TimestampMixin):
    __tablename__ = "case_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str] = mapped_column(
        ForeignKey("encroachment_cases.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream")
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    evidence_type: Mapped[str] = mapped_column(String(50), default="FIELD_PHOTO")
    caption: Mapped[str] = mapped_column(String(300), default="")
    uploaded_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    case: Mapped["EncroachmentCase"] = relationship(back_populates="evidence_items")


class CaseHistory(Base):
    __tablename__ = "case_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    case_id: Mapped[str] = mapped_column(
        ForeignKey("encroachment_cases.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(150), default="System")
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    remarks: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    case: Mapped["EncroachmentCase"] = relationship(back_populates="history")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="INFO")  # INFO | WARNING | CRITICAL
    entity_type: Mapped[str] = mapped_column(String(50), default="")
    entity_id: Mapped[str] = mapped_column(String(60), default="")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    actor_email: Mapped[str] = mapped_column(String(255), default="system")
    actor_role: Mapped[str] = mapped_column(String(40), default="SYSTEM")
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(80), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Report(Base, TimestampMixin):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)
    # PARCEL | CASE | DISTRICT | TEMPORAL | MONTHLY
    export_format: Mapped[str] = mapped_column(String(20), nullable=False)  # PDF | CSV | GEOJSON
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    filters_used: Mapped[dict] = mapped_column(JSON, default=dict)
    generated_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class SystemSetting(Base, TimestampMixin):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, nullable=False)
    description: Mapped[str] = mapped_column(String(300), default="")
    updated_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class BackgroundJob(Base, TimestampMixin):
    __tablename__ = "background_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    # QUEUED | RUNNING | COMPLETED | FAILED
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
