import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import ExamPaper, KnowledgePointCanonical, QuestionAsset, QuestionKnowledgeLink
from app.db.sync_session import sync_session
from app.main import app
from app.models.schemas import QuestionAssetPatchRequest
from app.services.question_patch import apply_question_patch


def _minimal_qa(s, *, conversation_id: str, paper_id: str, **kwargs) -> QuestionAsset:
    qa = QuestionAsset(
        conversation_id=conversation_id,
        paper_id=paper_id,
        structured_version=1,
        question_order=1,
        stem="题",
        **kwargs,
    )
    s.add(qa)
    s.flush()
    return qa


def test_patch_writes_standard_key_and_link():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            paper = ExamPaper(conversation_id=cid, source_type="test")
            s.add(paper)
            s.flush()
            kpc = KnowledgePointCanonical(
                id=str(uuid.uuid4()),
                standard_key="kp_sqrt",
                name="二次根式",
                subject="数学",
            )
            qa = _minimal_qa(
                s,
                conversation_id=cid,
                paper_id=paper.id,
                knowledge_point_keys_json=[],
            )
            s.add(kpc)
            s.commit()
            apply_question_patch(
                s,
                qa=qa,
                body=QuestionAssetPatchRequest(knowledge_point_ids=[kpc.id]),
                actor_user_id="u1",
            )
            s.commit()
            s.refresh(qa)
            assert qa.knowledge_point_keys_json == ["kp_sqrt"]
            link = s.scalar(
                select(QuestionKnowledgeLink).where(
                    QuestionKnowledgeLink.question_asset_id == qa.id
                )
            )
            assert link is not None
            assert link.knowledge_point_id == kpc.id


def test_patch_unknown_canonical_raises():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            paper = ExamPaper(conversation_id=cid, source_type="test")
            s.add(paper)
            s.flush()
            qa = _minimal_qa(
                s,
                conversation_id=cid,
                paper_id=paper.id,
                knowledge_point_keys_json=["old"],
            )
            s.commit()
            try:
                apply_question_patch(
                    s,
                    qa=qa,
                    body=QuestionAssetPatchRequest(knowledge_point_ids=["missing-id"]),
                    actor_user_id="u1",
                )
                raised = False
            except ValueError as e:
                raised = True
                assert "不在列表里" in str(e)
            assert raised is True
            s.refresh(qa)
            assert qa.knowledge_point_keys_json == ["old"]