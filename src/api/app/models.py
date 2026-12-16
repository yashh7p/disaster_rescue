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
