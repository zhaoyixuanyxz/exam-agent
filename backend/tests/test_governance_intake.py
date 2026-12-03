from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_kinds import KIND_PRACTICE_A, KIND_PRACTICE_Q, SOURCE_CHAT, STATUS_MISSING
from app.services.governance_intake import record_chat_generation


def _paper(client: TestClient) -> tuple[str, str]:
    cid = client.post("/api/conversations").json()["conversation_id"]
    with sync_session() as s:
        p = ExamPaper(conversation_id=cid, source_type="test", display_name="卷甲")
        s.add(p)
        s.commit()
        return cid, p.id


def test_practice_qa_one_group_two_items():
    with TestClient(app) as client:
        cid, pid = _paper(client)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            arts = []
            for kind, path in (("pdf_question", "/tmp/q.pdf"), ("pdf_answer", "/tmp/a.pdf")):
                a = Artifact(
                    paper_id=pid,
                    kind=kind,
                    path=path,
                    knowledge_point_key="kp1",
                    display_name=kind,
                    config_snapshot_json={"generation_id": "gen-1", "output_mode": "questions_and_answers"},
                )
                s.add(a)
                arts.append(a)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="gen-1",
                artifacts=arts,
                intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A),
                knowledge_point_key="kp1",
                snapshot={"output_mode": "questions_and_answers"},
            )
            s.commit()
        with sync_session() as s:
            g = s.get(GovernanceGroup, gid)
            assert g.source == SOURCE_CHAT
            assert g.conversation_id == cid
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
            kinds = {i.kind: i.status for i in items}
            assert kinds[KIND_PRACTICE_Q] == "pending_review"
            assert kinds[KIND_PRACTICE_A] == "pending_review"


def test_questions_only_marks_answer_missing():
    with TestClient(app) as client:
        _cid, pid = _paper(client)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf", knowledge_point_key="kp1")
            s.add(a)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="gen-qo",
                artifacts=[a],
                intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A),
                knowledge_point_key="kp1",
                snapshot={"output_mode": "questions_only"},
            )
            s.commit()
        with sync_session() as s:
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
            by = {i.kind: i.status for i in items}
            assert by[KIND_PRACTICE_Q] == "pending_review"
            assert by[KIND_PRACTICE_A] == STATUS_MISSING
            assert all(i.artifact_id is None for i in items if i.kind == KIND_PRACTICE_A)


def test_same_generation_updates_not_second_group():
    with TestClient(app) as client:
        _cid, pid = _paper(client)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            a1 = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q1.pdf", knowledge_point_key="kp1")
            s.add(a1)
            s.flush()
            g1 = record_chat_generation(
                s, paper=p, generation_id="gen-u", artifacts=[a1],
                intended_kinds=(KIND_PRACTICE_Q,), knowledge_point_key="kp1", snapshot={},
            )
            a2 = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q2.pdf", knowledge_point_key="kp1")
            s.add(a2)
            s.flush()
            g2 = record_chat_generation(
                s, paper=p, generation_id="gen-u", artifacts=[a2],
                intended_kinds=(KIND_PRACTICE_Q,), knowledge_point_key="kp1", snapshot={},
            )
            s.commit()
            assert g1 == g2
            groups = list(s.scalars(select(GovernanceGroup).where(GovernanceGroup.generation_id == "gen-u")))
            assert len(groups) == 1