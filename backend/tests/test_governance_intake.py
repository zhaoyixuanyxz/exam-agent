from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem, QuestionAsset
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_kinds import (
    KIND_PRACTICE_A,
    KIND_PRACTICE_Q,
    KIND_STRUCTURED,
    SOURCE_CHAT,
    SOURCE_STRUCTURED,
    STATUS_MISSING,
    structured_generation_id,
)
from app.services.governance_intake import record_chat_generation, sync_structured_group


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


def test_sync_structured_group_one_item_per_question():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [{
                "title": "一",
                "questions": [
                    {"order_index": 1, "qtype": "单选", "stem": "题1", "options": ["A"], "blocks": []},
                    {"order_index": 2, "qtype": "填空", "stem": "题2", "options": [], "blocks": []},
                ],
            }],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                display_name="卷甲",
                structured_confirm_status="confirmed",
                structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            )
            s.add(p)
            s.commit()
            pid = p.id
        from app.services.question_assets import rebuild_question_assets_for_paper_id
        n = rebuild_question_assets_for_paper_id(pid)
        assert n == 2
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            gid = sync_structured_group(s, paper=p)
            s.commit()
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
            assert len(items) == 2
            assert all(i.kind == KIND_STRUCTURED for i in items)
            assert all(i.status == "pending_review" for i in items)
            assets = list(s.scalars(select(QuestionAsset).where(QuestionAsset.paper_id == pid)))
            assert all(a.review_status == "pending_review" for a in assets)
            g = s.get(GovernanceGroup, gid)
            assert g.source == SOURCE_STRUCTURED
            assert g.generation_id == structured_generation_id(pid, 1)


def test_sync_structured_group_inplace_same_generation():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [{
                "title": "一",
                "questions": [
                    {"order_index": 1, "qtype": "单选", "stem": "题1", "options": ["A"], "blocks": []},
                ],
            }],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid, source_type="test",
                structured_confirm_status="confirmed", structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初一", "grade_max": "初一"},
            )
            s.add(p)
            s.commit()
            pid = p.id
        from app.services.question_assets import rebuild_question_assets_for_paper_id
        rebuild_question_assets_for_paper_id(pid)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            g1 = sync_structured_group(s, paper=p)
            g2 = sync_structured_group(s, paper=p)
            s.commit()
            assert g1 == g2
            groups = list(
                s.scalars(
                    select(GovernanceGroup).where(
                        GovernanceGroup.paper_id == pid,
                        GovernanceGroup.source == SOURCE_STRUCTURED,
                    )
                )
            )
            assert len(groups) == 1


def test_backfill_assets_and_artifacts_pending():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [{
                "title": "一",
                "questions": [
                    {"order_index": 1, "qtype": "填空", "stem": "旧题", "options": [], "blocks": []},
                ],
            }],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid, source_type="test", display_name="旧卷",
                structured_confirm_status="confirmed", structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初一", "grade_max": "初一"},
            )
            s.add(p)
            s.flush()
            qa = QuestionAsset(
                conversation_id=cid, paper_id=p.id, structured_version=1,
                question_order=1, stem="旧题", review_status="approved",
                subject_label="数学", grade_label="初一",
            )
            art = Artifact(paper_id=p.id, kind="knowledge_pdf", path="/tmp/k.pdf")
            s.add_all([qa, art])
            s.commit()
            _pid, qid, aid = p.id, qa.id, art.id
        from app.services.governance_intake import backfill_legacy_governance
        with sync_session() as s:
            backfill_legacy_governance(s)
            s.commit()
            qa = s.get(QuestionAsset, qid)
            assert qa.review_status == "pending_review"
            assert s.scalar(select(GovernanceItem).where(GovernanceItem.question_asset_id == qid))
            gchat = s.scalar(
                select(GovernanceGroup).where(
                    GovernanceGroup.source == "chat_generation",
                    GovernanceGroup.generation_id == aid,
                )
            )
            assert gchat is not None
        bank = client.get("/api/question-bank", params={"conversation_id": cid})
        assert bank.json()["total"] == 0


def test_practice_intake_allows_empty_kp(tmp_path):
    from app.agent.tools import commit_practice_artifacts

    q = tmp_path / "q.pdf"
    a = tmp_path / "a.pdf"
    q.write_bytes(b"%PDF")
    a.write_bytes(b"%PDF")
    with TestClient(app):
        with sync_session() as s:
            p = ExamPaper(conversation_id="c-empty-kp", source_type="test")
            s.add(p)
            s.commit()
            s.refresh(p)
            gid = commit_practice_artifacts(
                s,
                paper=p,
                knowledge_point_key=None,
                question_path=q,
                answer_path=a,
                output_mode="questions_and_answers",
                display_q="练习",
                display_a="答案",
                source_tool="bank_remix",
                snapshot={"remix_kind": "explainer_paper"},
            )
            s.commit()
            g = s.scalar(
                select(GovernanceGroup).where(GovernanceGroup.generation_id == gid)
            )
            assert g is not None
            assert g.knowledge_point_key is None
            arts = list(s.scalars(select(Artifact).where(Artifact.paper_id == p.id)))
            assert all(x.knowledge_point_key is None for x in arts)
def test_practice_payload_stored_on_group_snapshot():
    with TestClient(app) as client:
        _cid, pid = _paper(client)
        payload = {"questions": [{"stem": "求顶点坐标", "answer": "(0,0)"}]}
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf", knowledge_point_key="kp1")
            s.add(a)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="gen-snap",
                artifacts=[a],
                intended_kinds=(KIND_PRACTICE_Q,),
                knowledge_point_key="kp1",
                snapshot={"difficulty": "medium"},
                practice_payload=payload,
            )
            s.commit()
        with sync_session() as s:
            g = s.get(GovernanceGroup, gid)
            snap = dict(g.config_snapshot_json or {})
            assert snap.get("difficulty") == "medium"
            assert snap.get("practice_payload") == payload
