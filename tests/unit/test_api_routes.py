"""
FastAPI route unit tests using TestClient with an in-memory fake DB session,
so every endpoint and validation rule is verified without requiring Postgres.
"""
import datetime as dt
import uuid
from types import SimpleNamespace

from fastapi.testclient import TestClient
from shapely.geometry import Point
from geoalchemy2.shape import from_shape

from app.main import app
from app.db import get_db
from app.models import Incident, Candidate, AuditLog, User
from app.security import get_current_user
from app.routers import sos as sos_router
from app.routers import incidents as inc_router


class _FakeQuery:
    def __init__(self, rows):
        self._rows = list(rows)

    def filter(self, *criteria):
        # Support simple equality & IN checks used by the routers
        filtered = self._rows
        for crit in criteria:
            left_name = getattr(getattr(crit, "left", None), "name", None)
            right = getattr(crit, "right", None)
            val = getattr(right, "value", None)
            op = getattr(getattr(crit, "operator", None), "__name__", "")
            if left_name and op == "eq":
                filtered = [r for r in filtered if str(getattr(r, left_name)) == str(val)]
            elif left_name and op == "in_op" and isinstance(val, (list, tuple, set)):
                vals = {str(v) for v in val}
                filtered = [r for r in filtered if str(getattr(r, left_name)) in vals]
        return _FakeQuery(filtered)

    def order_by(self, *args):
        return self

    def offset(self, n):
        return _FakeQuery(self._rows[n:])

    def limit(self, n):
        return _FakeQuery(self._rows[:n])

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._rows)


class _FakeDB:
    def __init__(self):
        self.incidents = []
        self.candidates = []
        self.audit_logs = []

    def query(self, model):
        if model is Incident:
            return _FakeQuery(self.incidents)
        if model is Candidate:
            return _FakeQuery(self.candidates)
        if model is AuditLog:
            return _FakeQuery(self.audit_logs)
        return _FakeQuery([])

    def add(self, obj):
        if not getattr(obj, "id", None):
            obj.id = str(uuid.uuid4())
        if not getattr(obj, "created_utc", None):
            obj.created_utc = dt.datetime.now(dt.timezone.utc)
        if isinstance(obj, Incident):
            if not obj.status:
                obj.status = "new"
            self.incidents.append(obj)
        elif isinstance(obj, Candidate):
            self.candidates.append(obj)
        elif isinstance(obj, AuditLog):
            self.audit_logs.append(obj)

    def commit(self):
        pass

    def refresh(self, obj):
        pass


def _make_client(fake_db):
    def _override_db():
        yield fake_db

    def _override_user():
        return User(id=str(uuid.uuid4()), email="op@test.local", password_hash="x", role="operator", is_active=True)

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = _override_user
    return TestClient(app, raise_server_exceptions=True)


def _valid_sos_payload(**overrides):
    base = {
        "source": "app",
        "user_hash": "a" * 64,
        "timestamp_utc": "2026-01-01T00:00:00Z",
        "coords": {"lat": 12.9351, "lon": 77.6785},
        "accuracy_m": 15.0,
        "comm_type": "gps",
        "consent_flag": True,
    }
    base.update(overrides)
    return base


def test_sos_requires_consent_and_location(monkeypatch):
    fake_db = _FakeDB()
    monkeypatch.setattr(sos_router, "enqueue_incident", lambda _id: None)
    client = _make_client(fake_db)

    r1 = client.post("/api/sos", json=_valid_sos_payload(consent_flag=False))
    assert r1.status_code == 400

    payload = _valid_sos_payload()
    del payload["coords"]
    r2 = client.post("/api/sos", json=payload)
    assert r2.status_code == 400


def test_sos_queue_failure_marks_needs_imagery(monkeypatch):
    fake_db = _FakeDB()

    def _boom(_id):
        raise ConnectionError("redis down")

    monkeypatch.setattr(sos_router, "enqueue_incident", _boom)
    client = _make_client(fake_db)

    r = client.post("/api/sos", json=_valid_sos_payload())
    assert r.status_code == 201
    inc_id = r.json()["incident_id"]
    assert fake_db.incidents[0].id == inc_id
    assert fake_db.incidents[0].status == "needs_imagery"


def test_list_get_verify_dispatch_and_audit_flow(monkeypatch):
    fake_db = _FakeDB()
    monkeypatch.setattr(sos_router, "enqueue_incident", lambda _id: None)
    monkeypatch.setattr(inc_router, "enqueue_incident", lambda _id: None)
    client = _make_client(fake_db)

    # Create cell-only SOS
    r = client.post(
        "/api/sos",
        json=_valid_sos_payload(
            coords=None,
            comm_type="cell",
            cell_info={"cell_center": {"lat": 13.1, "lon": 77.59}, "cell_uncertainty_m": 600.0},
        ),
    )
    assert r.status_code == 201
    inc_id = r.json()["incident_id"]

    # Simulate worker inserting a candidate
    cand_id = str(uuid.uuid4())
    fake_db.add(
        Candidate(
            id=cand_id,
            incident_id=inc_id,
            geom=from_shape(Point(77.5902, 13.1001), srid=4326),
            score=0.82,
            uncertainty_m=20.0,
            detection_json={"confidence_components": {"image_confidence": 0.8}, "detection_class": "person"},
        )
    )
    fake_db.incidents[0].status = "candidate_ready"

    # List incidents
    lst = client.get("/api/incidents")
    assert lst.status_code == 200
    assert len(lst.json()) == 1
    assert lst.json()[0]["candidate_count"] == 1
    assert lst.json()[0]["lat"] == 13.1

    # Invalid UUID returns 404 instead of 500
    assert client.get("/api/incidents/not-a-uuid").status_code == 404

    # Verify candidate
    vr = client.post(
        f"/api/incidents/{inc_id}/verify",
        json={"candidate_id": cand_id, "operator_id": "op-1", "verified": True},
    )
    assert vr.status_code == 200
    assert fake_db.incidents[0].status == "verified"

    # Cross-incident candidate rejected
    other_cand = str(uuid.uuid4())
    assert (
        client.post(
            f"/api/incidents/{inc_id}/verify",
            json={"candidate_id": other_cand, "operator_id": "op-1", "verified": True},
        ).status_code
        == 404
    )

    # Dispatch log
    dl = client.post(
        f"/api/incidents/{inc_id}/dispatch_log",
        json={"candidate_id": cand_id, "operator_id": "op-1", "action": "would_dispatch_boat", "note": "test"},
    )
    assert dl.status_code == 200

    # Audit log endpoint
    au = client.get(f"/api/incidents/{inc_id}/audit")
    assert au.status_code == 200
    actions = {row["action"] for row in au.json()}
    assert actions == {"verify", "would_dispatch_boat"}

    # Reprocess endpoint
    rp = client.post(f"/api/incidents/{inc_id}/reprocess")
    assert rp.status_code == 200
    assert rp.json()["queued"] is True
