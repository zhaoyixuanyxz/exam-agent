import importlib

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_edu_policy_api_module_gone():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("app.api.edu_policy")


def test_edu_policy_route_404():
    with TestClient(app) as client:
        r = client.get("/api/edu-policy")
        assert r.status_code == 404


FORBIDDEN_KEYS = {"body", "html", "exam_shift", "item_mix", "tutoring_focus"}


def test_get_resource_directory_zhenti():
    with TestClient(app) as client:
        r = client.get("/api/resource-directory", params={"kind": "zhenti"})
        assert r.status_code == 200
        payload = r.json()
        assert set(payload.keys()) == {"items"}
        ids = [row["id"] for row in payload["items"]]
        assert ids == [
            "neea-gaokao",
            "bjeea-zkzz",
            "bjeea-gkgz",
            "bjeea-hk",
            "eol-gaokao-shiti",
            "wanfang-gaokao-zhenti",
            "kaosj-papers",
        ]
        blob = r.text
        for key in FORBIDDEN_KEYS:
            assert f'"{key}"' not in blob
        for row in payload["items"]:
            assert set(row.keys()) == {
                "id",
                "kind",
                "title",
                "site_name",
                "landing_url",
                "stages",
                "subjects",
                "needs_login",
                "note",
            }


def test_get_resource_directory_junior_math_filter():
    with TestClient(app) as client:
        r = client.get(
            "/api/resource-directory",
            params={"stage": "junior", "subject": "math"},
        )
        assert r.status_code == 200
        ids = [row["id"] for row in r.json()["items"]]
        assert "shijuan-junior-math" in ids
        assert "wanfang-exam-2025" in ids
        assert "kaosj-papers" in ids
        assert "shijuan-senior-math" not in ids
        assert "eol-gaokao-shiti" not in ids
        assert "wanfang-gaokao-zhenti" not in ids
        blob = r.text
        for key in FORBIDDEN_KEYS:
            assert f'"{key}"' not in blob


def test_get_unknown_kind_empty_items():
    with TestClient(app) as client:
        r = client.get("/api/resource-directory", params={"kind": "nope"})
        assert r.status_code == 200
        assert r.json() == {"items": []}


def test_post_resource_directory_not_allowed():
    with TestClient(app) as client:
        r = client.post("/api/resource-directory")
        assert r.status_code in (404, 405)