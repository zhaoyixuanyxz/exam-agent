import importlib

from fastapi.testclient import TestClient

import app.main as main_mod


def _assert_multi_paper_gone(client: TestClient) -> None:
    r = client.post("/api/conversations")
    assert r.status_code == 200
    cid = r.json()["conversation_id"]
    gone = client.post(
        f"/api/conversations/{cid}/multi-paper-analysis",
        json={"paper_ids": ["a", "b"]},
    )
    assert gone.status_code == 404


def test_multi_paper_analysis_endpoint_gone():
    with TestClient(main_mod.app) as client:
        _assert_multi_paper_gone(client)


def test_multi_paper_analysis_endpoint_gone_with_static_serving(tmp_path, monkeypatch):
    monkeypatch.setenv("EXAM_AGENT_SERVE_STATIC", "1")
    monkeypatch.setenv("EXAM_AGENT_STATIC_DIR", str(tmp_path))
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    importlib.reload(main_mod)
    try:
        with TestClient(main_mod.app) as client:
            _assert_multi_paper_gone(client)
    finally:
        monkeypatch.delenv("EXAM_AGENT_SERVE_STATIC", raising=False)
        monkeypatch.delenv("EXAM_AGENT_STATIC_DIR", raising=False)
        importlib.reload(main_mod)