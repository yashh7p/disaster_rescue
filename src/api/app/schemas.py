"""Pydantic schemas mirroring project_brief.md Section 2 with strict input validation."""
from typing import Optional, List, Literal
from pydantic import BaseModel, Field, field_validator


class Coords(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)


class CellCenter(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)


class CellInfo(BaseModel):
    mcc: Optional[str] = Field(default=None, max_length=8)
    mnc: Optional[str] = Field(default=None, max_length=8)
    lac: Optional[int] = Field(default=None, ge=0)
    cid: Optional[int] = Field(default=None, ge=0)
    cell_center: Optional[CellCenter] = None
    cell_uncertainty_m: Optional[float] = Field(default=None, ge=0.0, le=100000.0)


class SOSIn(BaseModel):
    source: Literal["app", "sms", "carrier"]
    user_hash: str = Field(min_length=8, max_length=128)
    timestamp_utc: str = Field(min_length=10, max_length=64)
    coords: Optional[Coords] = None
    accuracy_m: Optional[float] = Field(default=None, ge=0.0, le=100000.0)
    comm_type: Literal["gps", "cell", "sms"]
    cell_info: Optional[CellInfo] = None
    rssi: Optional[float] = Field(default=None, ge=-200.0, le=50.0)
    battery_pct: Optional[int] = Field(default=None, ge=0, le=100)
    optional_photo_url: Optional[str] = Field(default=None, max_length=512)
    consent_flag: bool
    app_version: Optional[str] = Field(default=None, max_length=32)
    device_make: Optional[str] = Field(default=None, max_length=64)
    device_model: Optional[str] = Field(default=None, max_length=64)

    @field_validator("optional_photo_url")
    @classmethod
    def _validate_photo_url(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not (v.startswith("https://") or v.startswith("http://") or v.startswith("s3://")):
            raise ValueError("optional_photo_url must use http(s):// or s3://")
        return v


class SOSCreatedOut(BaseModel):
    incident_id: str


class CandidateOut(BaseModel):
    candidate_id: str
    lat: float
    lon: float
    score: float
    uncertainty_m: float
    confidence_components: dict
    bounding_box_geojson: Optional[dict] = None
    best_crop_s3: Optional[str] = None
    detection_class: Optional[str] = None
    source_tiles: List[str] = []
    processing_version: str
    model_version: str


class IncidentOut(BaseModel):
    incident_id: str
    created_utc: str
    sos: dict
    candidates: List[CandidateOut]
    top_candidate_id: Optional[str] = None
    recommended_action: Optional[str] = None
    status: str


class VerifyIn(BaseModel):
    candidate_id: str
    operator_id: str
    verified: bool


class DispatchLogIn(BaseModel):
    candidate_id: str
    operator_id: str
    action: Literal["would_dispatch_boat", "would_dispatch_helicopter", "request_drone"]
    note: Optional[str] = None


class AuditLogOut(BaseModel):
    audit_id: str
    incident_id: str
    candidate_id: Optional[str] = None
    operator_id: Optional[str] = None
    action: str
    detail: Optional[dict] = None
    created_utc: str


class IncidentSummaryOut(BaseModel):
    incident_id: str
    created_utc: str
    status: str
    source: Optional[str] = None
    comm_type: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    accuracy_m: Optional[float] = None
    candidate_count: int = 0
    top_score: Optional[float] = None
    top_candidate_id: Optional[str] = None


class RegisterIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: Literal[
        "operator",
        "viewer",
        "citizen",
        "responder",
        "volunteer",
        "shelter_manager",
        "authority",
    ] = "operator"
    contact: Optional[str] = Field(default=None, max_length=64)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@", 1)[-1]:
            raise ValueError("Invalid email address")
        return v


class LoginIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    user_id: str
    email: str
    role: str
    contact: Optional[str] = None
    created_utc: str


class TokenOut(BaseModel):
    access_token: str
    csrf_token: str
    token_type: str = "bearer"
    expires_utc: str
    user: UserOut


class PaymentVerifyIn(BaseModel):
    reference_id: str = Field(min_length=4, max_length=128)
    amount_cents: int = Field(gt=0, le=100_000_000)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    provider: Literal["stripe", "razorpay", "sandbox"] = "sandbox"


class WatchZoneIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    radius_km: float = Field(default=15.0, ge=0.5, le=500.0)
    min_severity: Literal["advisory", "moderate", "severe", "extreme"] = "moderate"


class WatchZoneOut(WatchZoneIn):
    zone_id: str
    created_utc: str


class HazardAlertIn(BaseModel):
    source: str = Field(default="Authority", min_length=2, max_length=48)
    hazard_type: Literal["flood", "cyclone", "earthquake", "landslide", "storm"] = "flood"
    severity: Literal["advisory", "moderate", "severe", "extreme"] = "severe"
    title: str = Field(min_length=4, max_length=200)
    summary: str = Field(min_length=4, max_length=1000)
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    radius_km: float = Field(default=25.0, ge=1.0, le=1000.0)


class HazardAlertOut(HazardAlertIn):
    alert_id: str
    active: bool
    created_utc: str
    matched_watch_zones: List[str] = []


class ShelterIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    capacity: int = Field(ge=1, le=100000)
    occupied: int = Field(default=0, ge=0, le=100000)
    status: Literal["open", "full", "closed"] = "open"
    supplies: Optional[str] = Field(default=None, max_length=255)


class ShelterPatchIn(BaseModel):
    occupied: Optional[int] = Field(default=None, ge=0, le=100000)
    status: Optional[Literal["open", "full", "closed"]] = None
    supplies: Optional[str] = Field(default=None, max_length=255)


class ShelterOut(ShelterIn):
    shelter_id: str
    distance_km: Optional[float] = None
    updated_utc: str


class CitizenReportIn(BaseModel):
    report_type: Literal["flood_depth", "road_blocked", "power_out", "safe_checkin", "need_rescue"]
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    severity: Literal["advisory", "moderate", "severe", "extreme"] = "moderate"
    description: str = Field(min_length=2, max_length=600)
    reporter_alias: Optional[str] = Field(default=None, max_length=64)


class CitizenReportOut(CitizenReportIn):
    report_id: str
    verified: bool
    created_utc: str
