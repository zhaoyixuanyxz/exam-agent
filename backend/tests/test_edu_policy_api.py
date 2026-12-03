from datetime import datetime

from fastapi.testclient import TestClient

from app.db.models import EduPolicyItem, EduPolicyRefreshState
from app.db.sync_session import sync_session
from app.main import app


def test_get_lists_hints_without_body():
    with TestClient(app) as client:
        with sync_session() as s:
            s.add(
                EduPolicyItem(
                    source_id="pep-news",
                    title="人教版义务教育教科书",
                    published_at=datetime(2026, 5, 1),
                    canonical_url="https://www.pep.com.cn/n1",
                    exam_shift="变了",
                    item_mix="变多情境",
                    tutoring_focus="练应用",
                    hints_status="ok",
                    title_hash="x",
                )
            )
            s.add(
                EduPolicyRefreshState(
                    id="global",
                    last_success_at=datetime(2026, 12, 1),
                    source_status_json={"pep-news": "ok"},
                )
            )
            s.commit()
        r = client.get("/api/edu-policy")
        assert r.status_code == 200
        body = r.json()
        assert "body_html" not in str(body)
        assert body["items"][0]["exam_shift"] == "变了"
        assert body["items"][0]["canonical_url"].startswith("https://www.pep.com.cn/")
        assert any(
            s["listing_url"].endswith("rjdt/")
            or "rjdt/rjdt" in s["listing_url"]
            for s in body["sources"]
        )


def test_refresh_404_when_disabled(monkeypatch):
    monkeypatch.setattr("app.api.edu_policy.settings.edu_policy_refresh_enabled", False)
    with TestClient(app) as client:
        assert client.post("/api/edu-policy/refresh").status_code == 404