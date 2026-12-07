from fastapi.testclient import TestClient

from app.main import app


def test_multi_paper_analysis_endpoint_gone():
    with TestClient(app) as client:
        r = client.post("/api/conversations")
        assert r.status_code == 200
        cid = r.json()["conversation_id"]
        gone = client.post(
            f"/api/conversations/{cid}/multi-paper-analysis",
            json={"paper_ids": ["a", "b"]},
        )
        assert gone.status_code == 404