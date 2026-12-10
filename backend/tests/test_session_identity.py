from fastapi.testclient import TestClient
from app.main import app
from app.db.v23_ids import DEFAULT_USER_ID, INNER_TEACHER_ID


def test_me_without_header_is_not_admin():
    with TestClient(app) as client:
        r = client.get("/api/me")
        assert r.status_code == 200
        body = r.json()
        assert body["id"] == INNER_TEACHER_ID
        assert body["role"] != "admin"


def test_me_with_default_user_header_is_not_admin():
    with TestClient(app) as client:
        r = client.get("/api/me", headers={"X-User-Id": DEFAULT_USER_ID})
        assert r.status_code == 200
        assert r.json()["role"] != "admin"


def test_audit_logs_forbidden_for_default_header():
    with TestClient(app) as client:
        r = client.get("/api/audit-logs", headers={"X-User-Id": DEFAULT_USER_ID})
        assert r.status_code == 403