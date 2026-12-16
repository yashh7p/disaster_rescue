"""
Security, auth, RBAC, encryption, CSRF, rate-limit, XSS, webhook & payment tests.
"""
import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.main import app, _RATE_BUCKETS
from app.routers import incidents as inc_router
from app.routers import sos as sos_router
from app.routers import webhooks as wh_router
from app.security import (
    PAYMENT_WEBHOOK_SECRET,
    WEBHOOK_SECRET,
    decrypt_field,
    encrypt_field,
    hash_password,
    sanitize_text,
    verify_password,
)


def _setup_sqlite_client(monkeypatch, tmp_path):
    db_file = tmp_path / "sec_test.db"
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
    monkeypatch.setattr(sos_router, "enqueue_incident", lambda _id: None)
    monkeypatch.setattr(inc_router, "enqueue_incident", lambda _id: None)
    monkeypatch.setattr(wh_router, "enqueue_incident", lambda _id: None)
    _RATE_BUCKETS.clear()
    return TestClient(app, raise_server_exceptions=True)


def test_password_hashing_and_field_encryption():
    pw = "StrongPass!2026"
    hashed = hash_password(pw)
    assert hashed != pw
    assert verify_password(pw, hashed)
    assert not verify_password("wrong", hashed)

    ct = encrypt_field("+91-9999999999")
    assert ct != "+91-9999999999"
    assert decrypt_field(ct) == "+91-9999999999"


def test_xss_sanitization():
    dirty = "<script>alert(1)</script>Rescue <b>needed</b>\x00"
    assert sanitize_text(dirty) == "alert(1)Rescue needed"


def test_auth_rbac_csrf_and_account_deletion(monkeypatch, tmp_path):
    client = _setup_sqlite_client(monkeypatch, tmp_path)

    # Register viewer (read-only)
    r_view = client.post(
        "/api/auth/register",
        json={"email": "viewer@test.local", "password": "Password123!", "role": "viewer", "contact": "+91-111"},
    )
    assert r_view.status_code == 201
    viewer_token = r_view.json()["access_token"]
    assert r_view.json()["user"]["contact"] == "+91-111"

    # Unauthenticated list -> 401 (use fresh client without cookie jar)
    unauth_client = TestClient(app, raise_server_exceptions=True)
    assert unauth_client.get("/api/incidents").status_code == 401

    # Viewer can list incidents (200) with pagination headers
    lst = client.get("/api/incidents", headers={"Authorization": f"Bearer {viewer_token}"})
    assert lst.status_code == 200
    assert "X-Total-Count" in lst.headers

    # Viewer cannot reprocess/verify (403 RBAC)
    rep = client.post(
        "/api/incidents/00000000-0000-0000-0000-000000000000/reprocess",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert rep.status_code == 403

    # Cookie-based POST without CSRF token -> 403
    client.cookies.set("fr_session", viewer_token)
    csrf_fail = client.post("/api/auth/logout")
    assert csrf_fail.status_code == 403

    # Delete account with Bearer token -> 200 and old token rejected
    del_resp = client.delete("/api/auth/account", headers={"Authorization": f"Bearer {viewer_token}"})
    assert del_resp.status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {viewer_token}"}).status_code == 401


def test_webhook_and_payment_hmac_verification(monkeypatch, tmp_path):
    client = _setup_sqlite_client(monkeypatch, tmp_path)

    sos_body = json.dumps({
        "source": "carrier",
        "user_hash": "b" * 64,
        "timestamp_utc": "2026-01-01T00:00:00Z",
        "coords": {"lat": 12.93, "lon": 77.67},
        "accuracy_m": 25.0,
        "comm_type": "cell",
        "consent_flag": True,
    }).encode()

    # Missing signature -> 401
    assert client.post("/api/webhooks/carrier", content=sos_body).status_code == 401

    sig = hmac.new(WEBHOOK_SECRET.encode(), sos_body, hashlib.sha256).hexdigest()
    ok = client.post(
        "/api/webhooks/carrier",
        content=sos_body,
        headers={"X-Webhook-Signature": f"sha256={sig}", "X-Webhook-Timestamp": str(int(time.time()))},
    )
    assert ok.status_code == 201

    # Payment verification with idempotency
    pay_body = json.dumps({
        "reference_id": "pledge-001",
        "amount_cents": 5000,
        "currency": "USD",
        "provider": "sandbox",
    }).encode()
    psig = hmac.new(PAYMENT_WEBHOOK_SECRET.encode(), pay_body, hashlib.sha256).hexdigest()
    p1 = client.post("/api/donations/verify", content=pay_body, headers={"X-Payment-Signature": psig})
    assert p1.status_code == 200
    assert p1.json()["idempotent"] is False
    p2 = client.post("/api/donations/verify", content=pay_body, headers={"X-Payment-Signature": psig})
    assert p2.status_code == 200
    assert p2.json()["idempotent"] is True


def test_metrics_and_security_headers(monkeypatch, tmp_path):
    client = _setup_sqlite_client(monkeypatch, tmp_path)
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "uptime_seconds" in res.json()
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
