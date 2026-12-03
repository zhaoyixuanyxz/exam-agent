from fastapi.testclient import TestClient

from app.db.models import Artifact, ExamPaper
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_intake import record_chat_generation
from app.services.governance_kinds import KIND_PRACTICE_Q


def test_list_default_pending_and_detail_has_trace():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test", display_name="卷甲")
            s.add(p)
            s.commit()
            pid = p.id
            a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf", knowledge_point_key="kp1")
            s.add(a)
            s.flush()
            record_chat_generation(
                s,
                paper=p,
                generation_id="api-1",
                artifacts=[a],
                intended_kinds=(KIND_PRACTICE_Q,),
                knowledge_point_key="kp1",
                snapshot={"difficulty": "medium"},
            )
            s.commit()
        lst = client.get("/api/governance/groups")
        assert lst.status_code == 200
        body = lst.json()
        assert body["total"] >= 1
        gid = body["items"][0]["id"]
        assert body["items"][0]["status"] in ("pending_review", "partial")
        d = client.get(f"/api/governance/groups/{gid}")
        assert d.status_code == 200
        det = d.json()
        assert det["conversation_id"] == cid
        assert det["paper_id"] == pid
        assert det["knowledge_point_key"] == "kp1"
        assert det["config_snapshot"]["difficulty"] == "medium"
        assert det["items"][0]["kind"] == KIND_PRACTICE_Q
        ap = client.post(f"/api/governance/groups/{gid}/approve")
        assert ap.status_code == 200
        lst2 = client.get("/api/governance/groups")
        ids = [x["id"] for x in lst2.json()["items"]]
        assert gid not in ids
        lst3 = client.get("/api/governance/groups", params={"status": "approved"})
        assert gid in [x["id"] for x in lst3.json()["items"]]


def test_reject_400_without_reason():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test")
            s.add(p)
            s.commit()
            a = Artifact(paper_id=p.id, kind="pdf_question", path="/tmp/q.pdf")
            s.add(a)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="api-2",
                artifacts=[a],
                intended_kinds=(KIND_PRACTICE_Q,),
                knowledge_point_key=None,
                snapshot={},
            )
            s.commit()
        r = client.post(f"/api/governance/groups/{gid}/reject", json={"reason": "  "})
        assert r.status_code == 400


def test_item_approve_chat_member_400():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test")
            s.add(p)
            s.commit()
            a = Artifact(paper_id=p.id, kind="pdf_question", path="/tmp/q.pdf")
            s.add(a)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="api-3",
                artifacts=[a],
                intended_kinds=(KIND_PRACTICE_Q,),
                knowledge_point_key=None,
                snapshot={},
            )
            from sqlalchemy import select

            from app.db.models import GovernanceItem

            item_id = s.scalars(
                select(GovernanceItem.id).where(GovernanceItem.group_id == gid)
            ).first()
            s.commit()
        r = client.post(f"/api/governance/items/{item_id}/approve")
        assert r.status_code == 400