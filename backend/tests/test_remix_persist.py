from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.models import ExamPaper, GovernanceGroup
from app.db.sync_session import sync_session
from app.main import app
from app.models.schemas import PracticeQuestion, PracticeSet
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


def test_persist_returns_download_urls_without_governance_group(tmp_path, monkeypatch):
    def fake_render(practice, path, **kwargs):
        Path(path).write_bytes(b"%PDF")

    with TestClient(app):
        with sync_session() as s:
            n_before = s.scalar(select(func.count()).select_from(GovernanceGroup))
            p = ExamPaper(conversation_id="c-persist", source_type="test", display_name="卷")
            s.add(p)
            s.commit()
            s.refresh(p)
            with patch("app.services.remix_persist.render_practice_pdf", side_effect=fake_render), patch(
                "app.services.remix_persist.render_answer_pdf", side_effect=fake_render
            ):
                out = persist_practice_set(
                    s,
                    paper=p,
                    practice=_set(),
                    knowledge_point_key="kp_a",
                    snapshot={"remix_kind": "similar_question", "count": 1},
                    display_title="数学 · A · 复刻练习",
                )
            assert isinstance(out, dict)
            assert out.get("remix_kind") == "similar_question"
            assert len(out.get("questions") or []) == 1
            q = out["questions"][0]
            assert q["qtype"] == "填空"
            assert q["stem"] == "新题干"
            assert q["options"] == []
            assert "【思路】a" in q["answer_outline"]
            practice_url = out.get("practice_download_url") or ""
            answer_url = out.get("answer_download_url") or ""
            assert practice_url.startswith("/export-files/")
            assert answer_url.startswith("/export-files/")
            assert practice_url.endswith(".pdf")
            assert answer_url.endswith("_answers.pdf")
            n_after = s.scalar(select(func.count()).select_from(GovernanceGroup))
            assert n_after == n_before