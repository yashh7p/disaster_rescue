"""Unit & RBAC tests for watch zones, hazard alerts, shelters, and citizen reports."""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.main import app, _RATE_BUCKETS


def _client(tmp_path):
    db_file = tmp_path / "disaster_test.db"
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
    return TestClient(app, raise_server_exceptions=True)


def test_watch_zones_and_geo_targeted_alert_matching(tmp_path):
    client = _client(tmp_path)

    # Citizen creates a watch zone around Bellandur
    cit = client.post(
        "/api/auth/register",
        json={"email": "cit@test.local", "password": "Password123!", "role": "citizen"},
    )
    assert cit.status_code == 201
    cit_headers = {"Authorization": f"Bearer {cit.json()['access_token']}"}

    wz = client.post(
        "/api/watch-zones",
        headers=cit_headers,
        json={"name": "Home Bellandur", "lat": 12.9351, "lon": 77.6785, "radius_km": 10.0, "min_severity": "moderate"},
    )
    assert wz.status_code == 201
    zone_id = wz.json()["zone_id"]

    # Citizen cannot issue official hazard alert (403)
    deny = client.post(
        "/api/alerts",
        headers=cit_headers,
        json={
            "source": "Citizen",
            "hazard_type": "flood",
            "severity": "severe",
            "title": "Test",
            "summary": "Unauthorized alert",
            "lat": 12.9351,
            "lon": 77.6785,
        },
    )
    assert deny.status_code == 403

    # Authority issues geo-targeted alert -> matches citizen watch zone
    auth = client.post(
        "/api/auth/register",
        json={"email": "ndma@test.local", "password": "Password123!", "role": "authority"},
    )
    assert auth.status_code == 201
    auth_headers = {"Authorization": f"Bearer {auth.json()['access_token']}"}

    al = client.post(
        "/api/alerts",
        headers=auth_headers,
        json={
            "source": "SACHET",
            "hazard_type": "flood",
            "severity": "severe",
            "title": "Bellandur Flash Flood",
            "summary": "Water rising rapidly near lake weir.",
            "lat": 12.936,
            "lon": 77.679,
            "radius_km": 5.0,
        },
    )
    assert al.status_code == 201
    assert "Home Bellandur" in al.json()["matched_watch_zones"]

    # Delete watch zone
    assert client.delete(f"/api/watch-zones/{zone_id}", headers=cit_headers).status_code == 200


def test_shelters_and_citizen_reports_flow(tmp_path):
    client = _client(tmp_path)

    sm = client.post(
        "/api/auth/register",
        json={"email": "shelter@test.local", "password": "Password123!", "role": "shelter_manager"},
    )
    assert sm.status_code == 201
    sm_headers = {"Authorization": f"Bearer {sm.json()['access_token']}"}

    sh = client.post(
        "/api/shelters",
        headers=sm_headers,
        json={"name": "East School Shelter", "lat": 12.94, "lon": 77.68, "capacity": 100, "occupied": 20},
    )
    assert sh.status_code == 201
    sh_id = sh.json()["shelter_id"]

    # Update occupancy to full
    up = client.patch(f"/api/shelters/{sh_id}", headers=sm_headers, json={"occupied": 100})
    assert up.status_code == 200
    assert up.json()["status"] == "full"

    # Distance-sorted shelter lookup
    listed = client.get("/api/shelters?lat=12.94&lon=77.68")
    assert listed.status_code == 200
    assert listed.json()[0]["distance_km"] == 0.0

    # Citizen submits crowdsourced report with XSS attempt
    rep = client.post(
        "/api/citizen-reports",
        json={
            "report_type": "safe_checkin",
            "lat": 12.935,
            "lon": 77.678,
            "severity": "advisory",
            "description": "<script>x</script>Family safe at community hall",
            "reporter_alias": "Asha",
        },
    )
    assert rep.status_code == 201
    assert "<script>" not in rep.json()["description"]
