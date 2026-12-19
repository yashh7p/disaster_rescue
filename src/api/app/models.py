"""
SQLAlchemy models mirroring the PostGIS schema in project_brief.md Section 4.
Tables are created by infra/init.sql (loaded automatically by the postgis
docker image on first boot) rather than by SQLAlchemy, so the DDL in the
brief stays the single source of truth.
"""
import uuid
from sqlalchemy import Boolean, Column, String, Float, Integer, DateTime, ForeignKey, Index, Text, JSON, func
from sqlalchemy.dialects.postgresql import UUID, JSONB
from geoalchemy2 import Geometry
from .db import Base

UUIDType = String(36).with_variant(UUID(as_uuid=False), "postgresql")
JSONType = JSON().with_variant(JSONB(), "postgresql")
PointGeomType = Text().with_variant(Geometry("POINT", srid=4326), "postgresql")
PolygonGeomType = Text().with_variant(Geometry("POLYGON", srid=4326), "postgresql")


def gen_uuid():
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="operator")  # admin | operator | viewer
    encrypted_contact = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_utc = Column(DateTime(timezone=True), server_default=func.now())


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_jti = Column(String(64), unique=True, nullable=False, index=True)
    csrf_token = Column(String(64), nullable=False)
    expires_utc = Column(DateTime(timezone=True), nullable=False)
    revoked = Column(Boolean, nullable=False, default=False)
    created_utc = Column(DateTime(timezone=True), server_default=func.now())


class DonationRecord(Base):
    __tablename__ = "donations"

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    reference_id = Column(String(128), unique=True, nullable=False, index=True)
    amount_cents = Column(Integer, nullable=False)
    currency = Column(String(8), nullable=False, default="USD")
    provider = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default="verified")
    created_utc = Column(DateTime(timezone=True), server_default=func.now())


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_status_created", "status", "created_utc"),
    )

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    user_hash = Column(String(128), nullable=False)
    created_utc = Column(DateTime(timezone=True), server_default=func.now())
    sos = Column(JSONType, nullable=False)
    geom = Column(PointGeomType)
    accuracy_m = Column(Float)
    status = Column(String(32), default="new")


class Tile(Base):
    __tablename__ = "tiles"

    tile_id = Column(String, primary_key=True)
    sensor = Column(String)
    acquisition_utc = Column(DateTime(timezone=True))
    bbox = Column(PolygonGeomType)
    resolution_m = Column(Float)
    s3_url = Column(String)


class Candidate(Base):
    __tablename__ = "candidates"
    __table_args__ = (
        Index("ix_candidates_incident_score", "incident_id", "score"),
    )

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    incident_id = Column(UUIDType, ForeignKey("incidents.id"))
    geom = Column(PointGeomType)
    score = Column(Float)
    uncertainty_m = Column(Float)
    detection_json = Column(JSONType)
    crop_s3 = Column(String)
    created_utc = Column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    """Append-only per Section 9: infra/init.sql revokes UPDATE/DELETE on this table."""
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_incident_created", "incident_id", "created_utc"),
    )

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    incident_id = Column(UUIDType)
    candidate_id = Column(UUIDType, nullable=True)
    operator_id = Column(String)
    action = Column(String)
    detail = Column(JSONType)
    created_utc = Column(DateTime(timezone=True), server_default=func.now())


class WatchZone(Base):
    __tablename__ = "watch_zones"
    __table_args__ = (Index("ix_watch_zones_user", "user_id"),)

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(120), nullable=False)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    radius_km = Column(Float, nullable=False, default=15.0)
    min_severity = Column(String(24), nullable=False, default="moderate")
    created_utc = Column(DateTime(timezone=True), server_default=func.now())


class HazardAlert(Base):
    __tablename__ = "hazard_alerts"
    __table_args__ = (Index("ix_hazard_alerts_severity_created", "severity", "created_utc"),)

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    source = Column(String(48), nullable=False)  # GDACS | USGS | NOAA | MetOffice | SACHET | Authority
    hazard_type = Column(String(48), nullable=False)  # flood | cyclone | earthquake | landslide | storm
    severity = Column(String(24), nullable=False)  # advisory | moderate | severe | extreme
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=False)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    radius_km = Column(Float, nullable=False, default=25.0)
    active = Column(Boolean, nullable=False, default=True)
    created_utc = Column(DateTime(timezone=True), server_default=func.now())


class Shelter(Base):
    __tablename__ = "shelters"

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    name = Column(String(160), nullable=False)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    capacity = Column(Integer, nullable=False, default=100)
    occupied = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="open")  # open | full | closed
    supplies = Column(String(255), nullable=True)
    updated_utc = Column(DateTime(timezone=True), server_default=func.now())


class CitizenReport(Base):
    __tablename__ = "citizen_reports"
    __table_args__ = (Index("ix_citizen_reports_type_created", "report_type", "created_utc"),)

    id = Column(UUIDType, primary_key=True, default=gen_uuid)
    report_type = Column(String(32), nullable=False)  # flood_depth | road_blocked | power_out | safe_checkin | need_rescue
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    severity = Column(String(24), nullable=False, default="moderate")
    description = Column(Text, nullable=False)
    reporter_alias = Column(String(64), nullable=True)
    verified = Column(Boolean, nullable=False, default=False)
    created_utc = Column(DateTime(timezone=True), server_default=func.now())
