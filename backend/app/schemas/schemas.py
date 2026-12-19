from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------- Auth & Users ----------
class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(default="VIEWER", pattern="^(ADMIN|LAND_OFFICER|VIEWER)$")
    department: str = Field(default="Land Monitoring Division", max_length=150)
    phone: str = Field(default="", max_length=40)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=4)
    new_password: str = Field(..., min_length=8, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    department: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=40)


class UserUpdateAdminRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    role: Optional[str] = Field(default=None, pattern="^(ADMIN|LAND_OFFICER|VIEWER)$")
    department: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=40)
    is_active: Optional[bool] = None
    reset_password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    department: str
    phone: str
    role: str
    is_active: bool
    is_demo: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


# ---------- Parcels ----------
class ParcelUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    ownership_category: Optional[str] = Field(default=None, max_length=60)
    state: Optional[str] = Field(default=None, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    locality: Optional[str] = Field(default=None, max_length=150)
    verification_status: Optional[str] = Field(
        default=None, pattern="^(VERIFIED|UNVERIFIED|PENDING_REVIEW)$"
    )
    description: Optional[str] = None


class ParcelOut(BaseModel):
    id: str
    parcel_code: str
    name: str
    ownership_category: str
    state: str
    district: str
    locality: str
    centroid_lat: float
    centroid_lon: float
    area_sqm: float
    perimeter_m: float
    projected_crs: str
    source_crs: str
    bbox: Dict[str, float]
    uploaded_filename: str
    verification_status: str
    description: str
    is_demo: bool
    version: int
    created_at: datetime
    updated_at: datetime
    geom_geojson: Optional[Dict[str, Any]] = None


# ---------- Imagery ----------
class GeoreferenceHint(BaseModel):
    minx: float
    miny: float
    maxx: float
    maxy: float
    crs: str = "EPSG:4326"


# ---------- Detection & Change ----------
class DetectionRunRequest(BaseModel):
    image_id: Optional[str] = None
    parcel_id: Optional[str] = None
    confidence_threshold: float = Field(default=0.35, ge=0.05, le=0.99)
    iou_threshold: float = Field(default=0.45, ge=0.05, le=0.95)
    tile_size: int = Field(default=640, ge=256, le=2048)
    tile_overlap: int = Field(default=128, ge=0, le=512)
    use_demo_mode: Optional[bool] = None
    detected_date: Optional[str] = None


class ChangeDetectionRequest(BaseModel):
    parcel_id: Optional[str] = None
    historical_image_id: Optional[str] = None
    recent_image_id: Optional[str] = None
    historical_date: str = Field(default="2025-01-15")
    recent_date: str = Field(default="2026-12-01")
    min_confidence: float = Field(default=0.3, ge=0.0, le=1.0)


# ---------- Encroachment Analysis & Cases ----------
class EncroachmentAnalyzeRequest(BaseModel):
    parcel_ids: Optional[List[str]] = None
    boundary_tolerance_m: float = Field(default=1.0, ge=0.0, le=20.0)
    proximity_threshold_m: float = Field(default=10.0, ge=0.0, le=200.0)
    include_proximity_alerts: bool = False
    async_mode: bool = False


class CaseStatusUpdateRequest(BaseModel):
    status: str = Field(
        ...,
        pattern="^(NEW|UNDER_REVIEW|VERIFICATION_REQUIRED|VERIFIED|DISMISSED|RESOLVED)$",
    )
    officer_remarks: Optional[str] = None
    decision_reason: Optional[str] = None
    verification_reference: Optional[str] = None


class CaseAssignRequest(BaseModel):
    officer_id: str
    remarks: Optional[str] = ""


# ---------- Reports ----------
class ReportGenerateRequest(BaseModel):
    report_type: str = Field(
        ..., pattern="^(PARCEL|CASE|DISTRICT|TEMPORAL|MONTHLY)$"
    )
    export_format: str = Field(..., pattern="^(PDF|CSV|GEOJSON)$")
    title: Optional[str] = None
    parcel_id: Optional[str] = None
    case_id: Optional[str] = None
    district: Optional[str] = None
    comparison_id: Optional[str] = None


# ---------- Settings ----------
class RiskWeightsSetting(BaseModel):
    overlap: float = Field(default=0.35, ge=0.0, le=1.0)
    confidence: float = Field(default=0.20, ge=0.0, le=1.0)
    temporal: float = Field(default=0.20, ge=0.0, le=1.0)
    restriction: float = Field(default=0.15, ge=0.0, le=1.0)
    quality: float = Field(default=0.10, ge=0.0, le=1.0)


class SettingsUpdateRequest(BaseModel):
    risk_weights: Optional[RiskWeightsSetting] = None
    boundary_tolerance_m: Optional[float] = Field(default=None, ge=0.0, le=25.0)
    proximity_thresholds_m: Optional[List[float]] = None
    demo_mode: Optional[bool] = None
    email_alerts_enabled: Optional[bool] = None
