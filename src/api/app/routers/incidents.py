import time
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func
from sqlalchemy.orm import Session
from geoalchemy2.shape import to_shape
from shapely import wkt as shapely_wkt

from ..db import get_db
from ..models import Incident, Candidate, AuditLog, User
from ..queue import enqueue_incident
from ..security import require_role, sanitize_text
from ..schemas import (
    IncidentOut,
    IncidentSummaryOut,
    CandidateOut,
    VerifyIn,
    DispatchLogIn,
    AuditLogOut,
)

router = APIRouter(prefix="/api/incidents", tags=["incidents"])

# Simple in-memory TTL cache (#30) for triage queue list
_LIST_CACHE: dict[tuple, tuple[float, int, list]] = {}
_CACHE_TTL_SEC = 3.0


def invalidate_incidents_cache():
    _LIST_CACHE.clear()


def _parse_uuid(value: str, label: str = "id") -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail=f"{label} not found")


def _extract_sos_lat_lon(sos: dict) -> tuple[Optional[float], Optional[float]]:
    coords = (sos or {}).get("coords")
    if coords and coords.get("lat") is not None and coords.get("lon") is not None:
        return coords.get("lat"), coords.get("lon")
    cell_center = ((sos or {}).get("cell_info") or {}).get("cell_center")
    if cell_center and cell_center.get("lat") is not None and cell_center.get("lon") is not None:
        return cell_center.get("lat"), cell_center.get("lon")
    return None, None


def _geom_to_point(geom):
    if isinstance(geom, str):
        return shapely_wkt.loads(geom)
    return to_shape(geom)


def _incident_to_out(incident, candidates) -> IncidentOut:
    cand_list = []
    top_id, top_score = None, -1.0
    for c in candidates:
        pt = _geom_to_point(c.geom)
        det = c.detection_json or {}
        cand_list.append(CandidateOut(
            candidate_id=str(c.id),
            lat=pt.y,
            lon=pt.x,
            score=c.score,
            uncertainty_m=c.uncertainty_m,
            confidence_components=det.get("confidence_components", {}),
            bounding_box_geojson=det.get("bounding_box_geojson"),
            best_crop_s3=c.crop_s3,
            detection_class=det.get("detection_class"),
            source_tiles=det.get("source_tiles", []),
            processing_version=det.get("processing_version", "v1.0.0"),
            model_version=det.get("model_version", "mock-detector-v0"),
        ))
        if c.score is not None and c.score > top_score:
            top_score, top_id = c.score, str(c.id)

    recommended = None
    if top_id:
        # Section 0: this is only ever a *displayed* recommendation - nothing
        # is dispatched automatically. Threshold is a placeholder; calibrate
        # against Section 1's Precision@Top-1 target.
        recommended = "verify" if top_score < 0.75 else "task_drone"

    return IncidentOut(
        incident_id=str(incident.id),
        created_utc=incident.created_utc.isoformat(),
        sos=incident.sos,
        candidates=cand_list,
        top_candidate_id=top_id,
        recommended_action=recommended,
        status=incident.status,
    )


@router.get("", response_model=List[IncidentSummaryOut])
def list_incidents(
    response: Response,
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: User = Depends(require_role("viewer", "operator", "responder", "authority", "admin")),
    db: Session = Depends(get_db),
):
    cache_key = (status or "", limit, offset)
    now = time.monotonic()
    cached = _LIST_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _CACHE_TTL_SEC:
        response.headers["X-Total-Count"] = str(cached[1])
        response.headers["X-Cache"] = "HIT"
        return cached[2]

    query = db.query(Incident)
    if status:
        query = query.filter(Incident.status == status)
    all_matching = query.order_by(Incident.created_utc.desc()).all()
    total_count = len(all_matching)
    incidents = all_matching[offset : offset + limit]
    response.headers["X-Total-Count"] = str(total_count)
    response.headers["X-Cache"] = "MISS"
    if not incidents:
        _LIST_CACHE[cache_key] = (now, total_count, [])
        return []

    inc_ids = [str(i.id) for i in incidents]
    cands = (
        db.query(Candidate)
        .filter(Candidate.incident_id.in_(inc_ids))
        .order_by(Candidate.score.desc())
        .all()
    )
    stats = {}
    for c in cands:
        iid = str(c.incident_id)
        entry = stats.setdefault(iid, {"count": 0, "top_score": None, "top_id": None})
        entry["count"] += 1
        if c.score is not None and (entry["top_score"] is None or c.score > entry["top_score"]):
            entry["top_score"] = c.score
            entry["top_id"] = str(c.id)

    out = []
    for inc in incidents:
        iid = str(inc.id)
        lat, lon = _extract_sos_lat_lon(inc.sos)
        if (lat is None or lon is None) and inc.geom is not None:
            pt = _geom_to_point(inc.geom)
            lat, lon = pt.y, pt.x
        s = stats.get(iid, {"count": 0, "top_score": None, "top_id": None})
        out.append(IncidentSummaryOut(
            incident_id=iid,
            created_utc=inc.created_utc.isoformat() if inc.created_utc else "",
            status=inc.status,
            source=(inc.sos or {}).get("source"),
            comm_type=(inc.sos or {}).get("comm_type"),
            lat=lat,
            lon=lon,
            accuracy_m=inc.accuracy_m,
            candidate_count=s["count"],
            top_score=s["top_score"],
            top_candidate_id=s["top_id"],
        ))
    _LIST_CACHE[cache_key] = (now, total_count, out)
    return out


@router.get("/{incident_id}", response_model=IncidentOut)
def get_incident(
    incident_id: str,
    _user: User = Depends(require_role("viewer", "operator", "responder", "authority", "admin")),
    db: Session = Depends(get_db),
):
    incident_id = _parse_uuid(incident_id, "incident")
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="incident not found")
    candidates = (
        db.query(Candidate)
        .filter(Candidate.incident_id == incident_id)
        .order_by(Candidate.score.desc())
        .all()
    )
    return _incident_to_out(incident, candidates)


@router.get("/{incident_id}/audit", response_model=List[AuditLogOut])
def get_incident_audit(
    incident_id: str,
    _user: User = Depends(require_role("viewer", "operator", "responder", "authority", "admin")),
    db: Session = Depends(get_db),
):
    incident_id = _parse_uuid(incident_id, "incident")
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="incident not found")
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.incident_id == incident_id)
        .order_by(AuditLog.created_utc.desc())
        .all()
    )
    return [
        AuditLogOut(
            audit_id=str(r.id),
            incident_id=str(r.incident_id),
            candidate_id=str(r.candidate_id) if r.candidate_id else None,
            operator_id=r.operator_id,
            action=r.action,
            detail=r.detail,
            created_utc=r.created_utc.isoformat() if r.created_utc else "",
        )
        for r in rows
    ]


@router.post("/{incident_id}/reprocess")
def reprocess_incident(
    incident_id: str,
    _user: User = Depends(require_role("operator", "responder", "authority", "admin")),
    db: Session = Depends(get_db),
):
    incident_id = _parse_uuid(incident_id, "incident")
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="incident not found")
    incident.status = "new"
    db.commit()
    invalidate_incidents_cache()
    try:
        enqueue_incident(str(incident.id))
    except Exception:
        incident.status = "needs_imagery"
        db.commit()
        raise HTTPException(status_code=503, detail="worker queue unavailable; marked needs_imagery")
    return {"queued": True, "incident_id": str(incident.id)}


@router.post("/{incident_id}/verify")
def verify_candidate(
    incident_id: str,
    body: VerifyIn,
    user: User = Depends(require_role("operator", "responder", "authority", "admin")),
    db: Session = Depends(get_db),
):
    incident_id = _parse_uuid(incident_id, "incident")
    cand_id = _parse_uuid(body.candidate_id, "candidate")
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="incident not found")
    candidate = (
        db.query(Candidate)
        .filter(Candidate.id == cand_id, Candidate.incident_id == incident_id)
        .first()
    )
    if not candidate:
        raise HTTPException(status_code=404, detail="candidate not found")

    action = "verify" if body.verified else "reject"
    op_id = sanitize_text(body.operator_id, 128) or user.email
    db.add(AuditLog(
        incident_id=incident_id,
        candidate_id=cand_id,
        operator_id=op_id,
        action=action,
        detail={"verified": body.verified, "user_id": str(user.id)},
    ))
    incident.status = "verified" if body.verified else "rejected"
    db.commit()
    invalidate_incidents_cache()
    return {"recorded": True, "action": action}


@router.post("/{incident_id}/dispatch_log")
def log_would_dispatch(
    incident_id: str,
    body: DispatchLogIn,
    user: User = Depends(require_role("operator", "responder", "authority", "admin")),
    db: Session = Depends(get_db),
):
    """
    Section 0 / Section 7: a real dispatch integration is Tier 2. This
    endpoint only records what *would* have been dispatched, for the audit
    trail and demo purposes - it never contacts a real agency system.
    """
    incident_id = _parse_uuid(incident_id, "incident")
    cand_id = _parse_uuid(body.candidate_id, "candidate")
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="incident not found")
    candidate = (
        db.query(Candidate)
        .filter(Candidate.id == cand_id, Candidate.incident_id == incident_id)
        .first()
    )
    if not candidate:
        raise HTTPException(status_code=404, detail="candidate not found")

    op_id = sanitize_text(body.operator_id, 128) or user.email
    clean_note = sanitize_text(body.note, 500)
    db.add(AuditLog(
        incident_id=incident_id,
        candidate_id=cand_id,
        operator_id=op_id,
        action=body.action,
        detail={"note": clean_note, "user_id": str(user.id)},
    ))
    db.commit()
    return {"recorded": True, "action": body.action, "note": "no real dispatch was sent (Tier 1 stub)"}
