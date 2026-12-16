"""
Thin Celery client used only to enqueue work - the API process never imports
worker code directly (they're separate containers/images). Calling by task
name via send_task keeps the two services decoupled.

When FLOODRESCUE_LOCAL_WORKER=1 (local dev without Docker/Redis), falls back
to running the same mock detection + Section 3 fusion pipeline in a background
thread.
"""
import datetime as dt
import math
import os
import random
import threading
import uuid

from celery import Celery
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_QUEUE = os.getenv("CELERY_QUEUE", "floodrescue")
LOCAL_WORKER = os.getenv("FLOODRESCUE_LOCAL_WORKER", "0") == "1"

celery_client = Celery("floodrescue-client", broker=CELERY_BROKER_URL)
celery_client.conf.task_routes = {"worker.tasks.*": {"queue": CELERY_QUEUE}}


def _make_bbox_geojson(lat: float, lon: float, half_size_m: float = 12.0) -> dict:
    dlat = half_size_m / 111320.0
    dlon = half_size_m / (111320.0 * max(0.1, abs(math.cos(math.radians(lat)))))
    ring = [
        [lon - dlon, lat - dlat],
        [lon + dlon, lat - dlat],
        [lon + dlon, lat + dlat],
        [lon - dlon, lat + dlat],
        [lon - dlon, lat - dlat],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


def _run_local_pipeline(incident_id: str):
    from .db import get_db_context
    from .models import Incident, Candidate, AuditLog
    from .geo import gaussian_location_likelihood, image_confidence, fused_score, FusionInputs

    with get_db_context() as db:
        bind = getattr(db, "bind", None)
        is_sqlite = bind is not None and bind.dialect.name == "sqlite"
        inc = db.query(Incident).filter(Incident.id == incident_id).first()
        if not inc:
            return
        sos = inc.sos or {}
        coords = sos.get("coords") or ((sos.get("cell_info") or {}).get("cell_center")) or {}
        lat, lon = coords.get("lat"), coords.get("lon")
        if lat is None or lon is None:
            inc.status = "needs_imagery"
            return

        accuracy_m = inc.accuracy_m or 50.0
        db.query(Candidate).filter(Candidate.incident_id == incident_id).delete()

        now = dt.datetime.now(dt.timezone.utc)
        t_sos = inc.created_utc
        if t_sos is None:
            t_sos = now
        elif t_sos.tzinfo is None:
            t_sos = t_sos.replace(tzinfo=dt.timezone.utc)

        count = 3
        for idx in range(count):
            spread = 0.00035 * (idx + 1)
            cand_lat = lat + random.uniform(-spread, spread)
            cand_lon = lon + random.uniform(-spread, spread)
            det_class = random.choice(["person", "group", "boat"])
            half_m = 8.0 if det_class == "person" else 16.0

            loc_likelihood = gaussian_location_likelihood(cand_lat, cand_lon, lat, lon, sigma_m=accuracy_m)
            img_conf = image_confidence(
                round(random.uniform(0.50, 0.94), 3),
                round(random.uniform(0.35, 0.96), 3),
                random.choice([1, 1, 2, 3]),
            )
            result = fused_score(FusionInputs(
                image_confidence=img_conf,
                location_likelihood=loc_likelihood,
                t_now_epoch=now.timestamp(),
                t_sos_epoch=t_sos.timestamp(),
                cloud_cover_pct=round(random.uniform(0, 30), 1),
            ))

            pt = Point(cand_lon, cand_lat)
            db.add(Candidate(
                id=str(uuid.uuid4()),
                incident_id=incident_id,
                geom=pt.wkt if is_sqlite else from_shape(pt, srid=4326),
                score=result.score,
                uncertainty_m=max(accuracy_m * 0.6, 10.0),
                detection_json={
                    "confidence_components": result.contributions,
                    "detection_class": det_class,
                    "source_tiles": ["MOCK_TILE_0001"],
                    "processing_version": "v1.0.0",
                    "model_version": "mock-detector-v0",
                    "bounding_box_geojson": _make_bbox_geojson(cand_lat, cand_lon, half_m),
                },
                crop_s3=None,
            ))

        inc.status = "candidate_ready"
        db.add(AuditLog(
            id=str(uuid.uuid4()),
            incident_id=incident_id,
            candidate_id=None,
            operator_id="local-worker",
            action="pipeline_processed",
            detail={"candidate_count": count, "model_version": "mock-detector-v0"},
        ))


def enqueue_incident(incident_id: str):
    if LOCAL_WORKER:
        t = threading.Thread(target=_run_local_pipeline, args=(incident_id,), daemon=True)
        t.start()
        return
    celery_client.send_task(
        "worker.tasks.process_incident",
        args=[incident_id],
        queue=CELERY_QUEUE,
    )
