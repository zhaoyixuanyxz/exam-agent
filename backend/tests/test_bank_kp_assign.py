import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import ExamPaper, KnowledgePointCanonical, QuestionAsset, QuestionKnowledgeLink
from app.db.sync_session import sync_session
from app.main import app
from app.services.bank_kp_assign import (
    assign_generated_knowledge_point,
    assign_named_knowledge_point,
    parse_generated_kp_name,
    upsert_canonical_by_name,
)


def test_upsert_reuses_same_subject_and_name():
    with TestClient(app):
        with sync_session() as s:
            existing = KnowledgePointCanonical(
                id=str(uuid.uuid4()),
                standard_key=f"kp_upsert_{uuid.uuid4().hex[:8]}",
                name="二次根式",
                subject="数学",
            )
            s.add(existing)
            s.commit()
            a = upsert_canonical_by_name(s, name="  二次根式  ", subject="数学")
            b = upsert_canonical_by_name(s, name="二次根式", subject="数学")
            s.flush()
            assert a.id == existing.id == b.id
            rows = s.scalars(
                select(KnowledgePointCanonical).where(KnowledgePointCanonical.subject == "数学")
            ).all()
            named = [r for r in rows if (r.name or "").strip() == "二次根式"]
            assert len(named) == 1


def test_upsert_blank_raises():
    with TestClient(app):
        with sync_session() as s:
            try:
                upsert_canonical_by_name(s, name="   ", subject="数学")
                raised = False
            except ValueError as e:
                raised = True
                assert "请写下考点名字" in str(e)
            assert raised is True


def test_assign_named_writes_keys_and_manual_link():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            paper = ExamPaper(conversation_id=cid, source_type="test")
            s.add(paper)
            s.flush()
            qa = QuestionAsset(
                conversation_id=cid,
                paper_id=paper.id,
                structured_version=1,
                question_order=1,
                stem="题",
                knowledge_point_keys_json=["old"],
            )
            s.add(qa)
            s.commit()
            kpc = assign_named_knowledge_point(
                s,
                qa=qa,
                name="有理数",
                subject="数学",
                actor_user_id="u1",
                link_raw_key="manual",
            )
            s.commit()
            s.refresh(qa)
            assert qa.knowledge_point_keys_json == [kpc.standard_key]
            link = s.scalar(
                select(QuestionKnowledgeLink).where(
                    QuestionKnowledgeLink.question_asset_id == qa.id
                )
            )
            assert link is not None
            assert link.knowledge_point_id == kpc.id
            assert link.raw_key == "manual"


def test_parse_generated_kp_name_from_json():
    assert parse_generated_kp_name('{"name":"二次根式"}') == "二次根式"


def test_parse_generated_empty_raises():
    try:
        parse_generated_kp_name('{"name":"  "}')
        raised = False
    except ValueError as e:
        raised = True
        assert "没能识别考点" in str(e)
    assert raised is True


def test_assign_generated_uses_injected_fn():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            paper = ExamPaper(conversation_id=cid, source_type="test")
            s.add(paper)
            s.flush()
            qa = QuestionAsset(
                conversation_id=cid,
                paper_id=paper.id,
                structured_version=1,
                question_order=1,
                stem="计算根式",
                options_json=["1", "2"],
                knowledge_point_keys_json=[],
            )
            s.add(qa)
            s.commit()
            kpc = assign_generated_knowledge_point(
                s,
                qa=qa,
                subject="数学",
                actor_user_id="u1",
                generate_name=lambda **_: "二次根式",
            )
            s.commit()
            s.refresh(qa)
            assert qa.knowledge_point_keys_json == [kpc.standard_key]
            link = s.scalar(
                select(QuestionKnowledgeLink).where(
                    QuestionKnowledgeLink.question_asset_id == qa.id
                )
            )
            assert link is not None
            assert link.raw_key == "generated"
            assert kpc.name == "二次根式"