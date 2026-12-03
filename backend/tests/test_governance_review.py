import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem, QuestionAsset
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_intake import record_chat_generation, sync_structured_group
from app.services.governance_kinds import (
    KIND_PRACTICE_A,
    KIND_PRACTICE_Q,
    STATUS_APPROVED,
    STATUS_MISSING,
    STATUS_REJECTED,
)
from app.services.governance_review import (
    approve_group,
    approve_item,
    reject_group,
    reject_item,
)
from app.services.question_assets import rebuild_question_assets_for_paper_id


def _cid_pid():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
    with sync_session() as s:
        p = ExamPaper(conversation_id=cid, source_type="test", display_name="卷")
        s.add(p)
        s.commit()
        return cid, p.id


def test_approve_chat_group_skips_missing():
    _cid, pid = _cid_pid()
    with sync_session() as s:
        p = s.get(ExamPaper, pid)
        a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf", knowledge_point_key="k")
        s.add(a)
        s.flush()
        gid = record_chat_generation(
            s,
            paper=p,
            generation_id="g-m",
            artifacts=[a],
            intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A),
            knowledge_point_key="k",
            snapshot={},
        )
        approve_group(s, group_id=gid)
        s.commit()
        g = s.get(GovernanceGroup, gid)
        assert g.status == STATUS_APPROVED
        items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
        by = {i.kind: i.status for i in items}
        assert by[KIND_PRACTICE_Q] == STATUS_APPROVED
        assert by[KIND_PRACTICE_A] == STATUS_MISSING


def test_reject_chat_keeps_artifact_row():
    _cid, pid = _cid_pid()
    with sync_session() as s:
        p = s.get(ExamPaper, pid)
        a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/keep.pdf", knowledge_point_key="k")
        s.add(a)
        s.flush()
        aid = a.id
        gid = record_chat_generation(
            s,
            paper=p,
            generation_id="g-r",
            artifacts=[a],
            intended_kinds=(KIND_PRACTICE_Q,),
            knowledge_point_key="k",
            snapshot={},
        )
        reject_group(s, group_id=gid, reason="题干错")
        s.commit()
        g = s.get(GovernanceGroup, gid)
        assert g.status == STATUS_REJECTED
        assert g.reject_reason == "题干错"
        assert s.get(Artifact, aid) is not None
        assert s.get(Artifact, aid).path == "/tmp/keep.pdf"


def test_reject_group_requires_reason():
    _cid, pid = _cid_pid()
    with sync_session() as s:
        p = s.get(ExamPaper, pid)
        a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf")
        s.add(a)
        s.flush()
        gid = record_chat_generation(
            s,
            paper=p,
            generation_id="g-nr",
            artifacts=[a],
            intended_kinds=(KIND_PRACTICE_Q,),
            knowledge_point_key=None,
            snapshot={},
        )
        with pytest.raises(ValueError):
            reject_group(s, group_id=gid, reason="  ")


def test_structured_partial_and_item_reject():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [
                {
                    "title": "一",
                    "questions": [
                        {"order_index": 1, "qtype": "单选", "stem": "题1", "options": ["A"], "blocks": []},
                        {"order_index": 2, "qtype": "填空", "stem": "题2", "options": [], "blocks": []},
                    ],
                }
            ],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                structured_confirm_status="confirmed",
                structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            )
            s.add(p)
            s.commit()
            pid = p.id
        rebuild_question_assets_for_paper_id(pid)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            gid = sync_structured_group(s, paper=p)
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
            items.sort(key=lambda i: i.id)
            approve_item(s, item_id=items[0].id)
            reject_item(s, item_id=items[1].id, reason="超纲")
            s.commit()
            g = s.get(GovernanceGroup, gid)
            assert g.status == "partial"
            qa0 = s.get(QuestionAsset, items[0].question_asset_id)
            qa1 = s.get(QuestionAsset, items[1].question_asset_id)
            assert qa0.review_status == STATUS_APPROVED
            assert qa1.review_status == STATUS_REJECTED


def test_approve_item_rejects_missing():
    _cid, pid = _cid_pid()
    with sync_session() as s:
        p = s.get(ExamPaper, pid)
        gid = record_chat_generation(
            s,
            paper=p,
            generation_id="g-miss",
            artifacts=[],
            intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A),
            knowledge_point_key="k",
            snapshot={},
        )
        items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
        missing = next(i for i in items if i.status == STATUS_MISSING)
        with pytest.raises(ValueError):
            approve_item(s, item_id=missing.id)


def test_approve_item_rejects_chat_group_member():
    _cid, pid = _cid_pid()
    with sync_session() as s:
        p = s.get(ExamPaper, pid)
        a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf")
        s.add(a)
        s.flush()
        gid = record_chat_generation(
            s,
            paper=p,
            generation_id="g-chat",
            artifacts=[a],
            intended_kinds=(KIND_PRACTICE_Q,),
            knowledge_point_key=None,
            snapshot={},
        )
        item = s.scalar(select(GovernanceItem).where(GovernanceItem.group_id == gid))
        with pytest.raises(ValueError, match="聊天组请整组审核"):
            approve_item(s, item_id=item.id)