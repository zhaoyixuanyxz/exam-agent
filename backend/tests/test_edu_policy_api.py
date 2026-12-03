from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import EduPolicyItem, EduPolicyRefreshState
from app.db.sync_session import sync_session
from app.main import app

_API_TEST_URL = "https://www.pep.com.cn/n1-api-test"


def test_get_lists_hints_without_body():
    with TestClient(app) as client:
        with sync_session() as s:
            s.execute(
                delete(EduPolicyRefreshState).where(EduPolicyRefreshState.id == "global")
            )
            s.execute(
                delete(EduPolicyItem).where(
                    EduPolicyItem.canonical_url == _API_TEST_URL
                )
            )
            s.add(
                EduPolicyItem(
                    source_id="pep-news",
                    title="人教版义务教育教科书",
                    published_at=datetime(2026, 5, 1),
                    canonical_url=_API_TEST_URL,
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
        seeded = next(
            i for i in body["items"] if i["canonical_url"] == _API_TEST_URL
        )
        assert seeded["exam_shift"] == "变了"
        assert seeded["canonical_url"].startswith("https://www.pep.com.cn/")
        assert any(
            s["listing_url"].endswith("rjdt/")
            or "rjdt/rjdt" in s["listing_url"]
            for s in body["sources"]
        )


def test_refresh_404_when_disabled(monkeypatch):
    monkeypatch.setattr("app.api.edu_policy.settings.edu_policy_refresh_enabled", False)
    with TestClient(app) as client:
        assert client.post("/api/edu-policy/refresh").status_code == 404