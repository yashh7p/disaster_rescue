"""
End-to-end pipeline test (#36):
Register operator -> Submit SOS -> Local worker generates candidates ->
List incidents -> Fetch incident -> Verify candidate -> Log dispatch ->
Check audit log -> Delete account.
"""
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.main import app, _RATE_BUCKETS


def test_full_e2e_sos_to_verification_and_account_deletion(monkeypatch, tmp_path):
    db_file = tmp_path / "e2e.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = _override_db
    _RATE_BUCKETS.clear()

    # Route worker synchronously in test and point SessionLocal at test SQLite engine
    from app import db as db_mod, queue as q_mod
    monkeypatch.setattr(db_mod, "SessionLocal", TestingSession)
    monkeypatch.setattr(q_mod, "LOCAL_WORKER", True)

    client = TestClient(app, raise_server_exceptions=True)

    # 1. Register operator
    reg = client.post(
        "/api/auth/register",
        json={"email": "e2e@floodrescue.local", "password": "E2EPassword!9", "role": "operator"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # 2. Submit SOS
    sos = client.post(
        "/api/sos",
        json={
            "source": "app",
            "user_hash": "e" * 64,
            "timestamp_utc": "2026-01-01T00:00:00Z",
            "coords": {"lat": 12.9351, "lon": 77.6785},
            "accuracy_m": 15.0,
            "comm_type": "gps",
            "consent_flag": True,
        },
    )
    assert sos.status_code == 201
    inc_id = sos.json()["incident_id"]

    # 3. Wait briefly for local worker thread
    candidates = []
    for _ in range(20):
        inc = client.get(f"/api/incidents/{inc_id}", headers=headers)
        assert inc.status_code == 200
        if inc.json()["candidates"]:
            candidates = inc.json()["candidates"]
            break
        time.sleep(0.1)
    assert len(candidates) >= 1

    top_cand = candidates[0]["candidate_id"]

    # 4. Verify & log dispatch
    v = client.post(
        f"/api/incidents/{inc_id}/verify",
        headers=headers,
        json={"candidate_id": top_cand, "operator_id": "e2e-op", "verified": True},
    )
    assert v.status_code == 200

    d = client.post(
        f"/api/incidents/{inc_id}/dispatch_log",
        headers=headers,
        json={"candidate_id": top_cand, "operator_id": "e2e-op", "action": "would_dispatch_boat", "note": "E2E"},
    )
    assert d.status_code == 200

    # 5. Audit log
    audit = client.get(f"/api/incidents/{inc_id}/audit", headers=headers)
    assert audit.status_code == 200
    assert len(audit.json()) >= 2

    # 6. Delete account
    assert client.delete("/api/auth/account", headers=headers).status_code == 200
