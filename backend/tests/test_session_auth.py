from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.session_auth import resolve_session_middleware_secret
from app.config import settings
from app.main import app, _SESSION_MIDDLEWARE_SECRET


def test_empty_session_secret_uses_random_not_committed_fallback():
    key = resolve_session_middleware_secret("")
    assert key != "dev-invalid-not-for-login"
    assert len(key) == 64


def test_configured_session_secret_used_for_middleware():
    assert _SESSION_MIDDLEWARE_SECRET == (settings.session_secret or "").strip()


def test_conversations_without_session_is_401():
    with TestClient(app, skip_gate_login=True) as client:
        client.cookies.clear()
        r = client.post("/api/conversations")
        assert r.status_code == 401


def test_login_wrong_password_401():
    with TestClient(app, skip_gate_login=True) as client:
        r = client.post("/api/login", json={"username": "pytest-gate", "password": "nope"})
        assert r.status_code == 401
        assert "账号或密码不对" in (r.json().get("detail") or "")
        r2 = client.post("/api/conversations")
        assert r2.status_code == 401


def test_login_then_create_conversation_200():
    with TestClient(app) as client:
        r = client.post(
            "/api/login",
            json={"username": "pytest-gate", "password": "pytest-gate-secret"},
        )
        assert r.status_code == 200
        r2 = client.post("/api/conversations")
        assert r2.status_code == 200
        assert r2.json().get("conversation_id")


def test_export_files_without_session_is_401(tmp_path):
    export = settings.export_dir
    export.mkdir(parents=True, exist_ok=True)
    p = export / "gate-probe.txt"
    p.write_text("x", encoding="utf-8")
    with TestClient(app, skip_gate_login=True) as client:
        client.cookies.clear()
        r = client.get("/export-files/gate-probe.txt")
        assert r.status_code == 401