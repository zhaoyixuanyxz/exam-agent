from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Artifact, ExamPaper, GovernanceItem
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_intake import record_chat_generation
from app.services.governance_kinds import KIND_PRACTICE_A, KIND_PRACTICE_Q


def test_empty_preview_falls_back_to_snapshot_payload():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        payload = {"questions": [{"stem": "求顶点坐标", "answer": "(0,0)"}]}
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test", display_name="卷甲")
            s.add(p)
            s.commit()
            a_q = Artifact(paper_id=p.id, kind="pdf_question", path="/tmp/q.pdf")
            a_a = Artifact(paper_id=p.id, kind="pdf_answer", path="/tmp/a.pdf")
            s.add_all([a_q, a_a])
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="gen-fallback",
                artifacts=[a_q, a_a],
                intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A),
                knowledge_point_key=None,
                snapshot={"difficulty": "easy"},
                practice_payload=payload,
            )
            for it in s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)):
                it.preview_text = ""
            s.commit()
        det = client.get(f"/api/governance/groups/{gid}").json()
        by_kind = {i["kind"]: i["preview_text"] for i in det["items"]}
        assert "求顶点坐标" in by_kind[KIND_PRACTICE_Q]
        assert "(0,0)" not in by_kind[KIND_PRACTICE_Q]
        assert "求顶点坐标" in by_kind[KIND_PRACTICE_A]
        assert "(0,0)" in by_kind[KIND_PRACTICE_A]
        assert det["config_snapshot"]["difficulty"] == "easy"


def test_no_snapshot_payload_keeps_empty_preview():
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
                generation_id="gen-empty",
                artifacts=[a],
                intended_kinds=(KIND_PRACTICE_Q,),
                knowledge_point_key=None,
                snapshot={},
            )
            item = s.scalar(
                select(GovernanceItem).where(
                    GovernanceItem.group_id == gid,
                    GovernanceItem.kind == KIND_PRACTICE_Q,
                )
            )
            item.preview_text = ""
            s.commit()
        det = client.get(f"/api/governance/groups/{gid}").json()
        assert det["items"][0]["preview_text"] == ""