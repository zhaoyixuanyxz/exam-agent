"""Inner teacher must see assets owned by the shared office bank (DEFAULT_USER_ID)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import AppUser, ExamPaper, QuestionAsset
from app.db.sync_session import sync_session
from app.db.v23_ids import DEFAULT_USER_ID, INNER_TEACHER_ID
from app.main import app
from app.services.question_bank_query import _scope_filter


def test_teacher_scope_includes_default_admin_owned_assets():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            teacher = s.get(AppUser, INNER_TEACHER_ID)
            assert teacher is not None
            paper = ExamPaper(conversation_id=cid, source_type="test")
            s.add(paper)
            s.flush()
            asset_id = str(uuid.uuid4())
            s.add(
                QuestionAsset(
                    id=asset_id,
                    conversation_id=cid,
                    paper_id=paper.id,
                    owner_user_id=DEFAULT_USER_ID,
                    visibility="own",
                    stem="shared office item",
                    question_order=1,
                    structured_version=1,
                )
            )
            s.commit()
            sf = _scope_filter(teacher)
            assert sf is not None
            found = s.scalar(
                select(QuestionAsset.id).where(QuestionAsset.id == asset_id, sf).limit(1)
            )
            assert found == asset_id