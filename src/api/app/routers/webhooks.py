"""
Signed webhook & relief-pledge/payment verification endpoints (#18, #19).
"""
import json
import time
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditLog, DonationRecord, Incident
from ..queue import enqueue_incident
from ..schemas import PaymentVerifyIn, SOSCreatedOut, SOSIn
from ..security import PAYMENT_WEBHOOK_SECRET, WEBHOOK_SECRET, verify_hmac_signature

router = APIRouter(prefix="/api", tags=["webhooks"])


@router.post("/webhooks/carrier", response_model=SOSCreatedOut, status_code=201)
async def carrier_sos_webhook(
    request: Request,
    x_webhook_signature: str = Header(default=None, alias="X-Webhook-Signature"),
    x_webhook_timestamp: str = Header(default=None, alias="X-Webhook-Timestamp"),
    db: Session = Depends(get_db),
):
    """
    HMAC-SHA256 verified carrier SOS ingestion webhook (#19) with replay window check.
    """
    raw_body = await request.body()
    if not verify_hmac_signature(raw_body, x_webhook_signature, WEBHOOK_SECRET):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    if x_webhook_timestamp:
        try:
            ts = int(x_webhook_timestamp)
            if abs(time.time() - ts) > 300:
                raise HTTPException(status_code=401, detail="Webhook timestamp outside replay window")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid X-Webhook-Timestamp")

    try:
        sos = SOSIn(**json.loads(raw_body.decode("utf-8")))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid SOS payload: {exc}") from exc

    if not sos.consent_flag:
        raise HTTPException(status_code=400, detail="consent_flag must be true")

    lat = lon = None
    accuracy_m = sos.accuracy_m
    if sos.coords:
        lat, lon = sos.coords.lat, sos.coords.lon
    elif sos.cell_info and sos.cell_info.cell_center:
        lat, lon = sos.cell_info.cell_center.lat, sos.cell_info.cell_center.lon
        accuracy_m = accuracy_m or sos.cell_info.cell_uncertainty_m
    else:
        raise HTTPException(status_code=400, detail="SOS must include coords or cell_info.cell_center")

    pt = Point(lon, lat)
    bind = getattr(db, "bind", None)
    is_sqlite = bind is not None and bind.dialect.name == "sqlite"
    incident = Incident(
        user_hash=sos.user_hash,
        sos=sos.model_dump(),
        geom=pt.wkt if is_sqlite else from_shape(pt, srid=4326),
        accuracy_m=accuracy_m,
        status="new",
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)

    try:
        enqueue_incident(str(incident.id))
    except Exception:
        incident.status = "needs_imagery"
        db.commit()

    return SOSCreatedOut(incident_id=str(incident.id))


@router.post("/donations/verify")
async def verify_payment_webhook(
    request: Request,
    x_payment_signature: str = Header(default=None, alias="X-Payment-Signature"),
    db: Session = Depends(get_db),
):
    """
    Idempotent, HMAC-verified relief-pledge/payment verification endpoint (#18).
    """
    raw_body = await request.body()
    if not verify_hmac_signature(raw_body, x_payment_signature, PAYMENT_WEBHOOK_SECRET):
        raise HTTPException(status_code=401, detail="Invalid payment signature")

    try:
        body = PaymentVerifyIn(**json.loads(raw_body.decode("utf-8")))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid payment payload: {exc}") from exc

    existing = db.query(DonationRecord).filter(DonationRecord.reference_id == body.reference_id).first()
    if existing:
        return {"verified": True, "idempotent": True, "donation_id": str(existing.id), "status": existing.status}

    record = DonationRecord(
        id=str(uuid.uuid4()),
        reference_id=body.reference_id,
        amount_cents=body.amount_cents,
        currency=body.currency.upper(),
        provider=body.provider,
        status="verified",
    )
    db.add(record)
    db.add(
        AuditLog(
            id=str(uuid.uuid4()),
            incident_id=None,
            candidate_id=None,
            operator_id="payment-webhook",
            action="payment_verified",
            detail={"reference_id": body.reference_id, "amount_cents": body.amount_cents, "provider": body.provider},
        )
    )
    db.commit()
    return {"verified": True, "idempotent": False, "donation_id": str(record.id), "status": "verified"}
