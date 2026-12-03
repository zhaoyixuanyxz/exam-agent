from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import ExamPaper, GovernanceGroup, GovernanceItem
from app.db.sync_session import sync_session
from app.main import app
from app.models.schemas import PracticeQuestion, PracticeSet
from app.services.governance_kinds import KIND_PRACTICE_A, KIND_PRACTICE_Q
from app.services.remix_persist import persist_practice_set


def _set():
    q = PracticeQuestion(
        order_index=1,
        qtype="填空",
        stem="新题干",
        options=[],
        answer_outline="【思路】a\n【解答】b\n【相关知识点】c",
    )
    return PracticeSet(knowledge_point_key="kp_a", knowledge_point_name="A", questions=[q])


def test_persist_creates_pending_group(tmp_path, monkeypatch):
    def fake_render(practice, path, **kwargs):
        Path(path).write_bytes(b"%PDF")

    with TestClient(app):
        with sync_session() as s:
            p = ExamPaper(conversation_id="c-persist", source_type="test", display_name="卷")
            s.add(p)
            s.commit()
            s.refresh(p)
            with patch("app.services.remix_persist.render_practice_pdf", side_effect=fake_render), patch(
                "app.services.remix_persist.render_answer_pdf", side_effect=fake_render
            ):
                gid = persist_practice_set(
                    s,
                    paper=p,
                    practice=_set(),
                    knowledge_point_key="kp_a",
                    snapshot={"remix_kind": "similar_question", "count": 1},
                    display_title="数学 · A · 复刻练习",
                )
                s.commit()
            g = s.scalar(select(GovernanceGroup).where(GovernanceGroup.generation_id == gid))
            assert g.status == "pending_review"
            kinds = {
                it.kind
                for it in s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == g.id))
            }
            assert kinds == {KIND_PRACTICE_Q, KIND_PRACTICE_A}