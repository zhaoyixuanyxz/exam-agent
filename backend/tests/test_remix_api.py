"""HTTP API for bank remix (Task 8)."""

from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.sync_session import sync_session
from app.main import app
from app.services.remix_jobs import MSG_BUSY, create_running_job

from tests.test_remix_run import _approved_structured, _fake_render, _questions


def test_explainer_rejects_count_field():
    with TestClient(app) as client:
        r = client.post(
            "/api/question-bank/not-a-real-id/remix-explainer-paper",
            json={"difficulty": "medium", "include_figures": True, "count": 3},
        )
        assert r.status_code == 400
        assert "题数由考点个数决定" in r.text


def test_pending_item_returns_409():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [
                {
                    "title": "一",
                    "questions": [
                        {
                            "order_index": 1,
                            "qtype": "填空",
                            "stem": "未审核题",
                            "options": [],
                            "blocks": [],
                            "explanation": "【思路】x\n【解答】y\n【相关知识点】z",
                        },
                    ],
                }
            ],
        }
        from app.db.models import ExamPaper, GovernanceItem, QuestionAsset
        from app.services.governance_kinds import KIND_STRUCTURED
        from app.services.governance_intake import sync_structured_group
        from app.services.question_assets import rebuild_question_assets_for_paper_id

        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                display_name="卷",
                structured_confirm_status="confirmed",
                structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
                knowledge_analysis_json={
                    "theme_title": "主题",
                    "knowledge_points": [{"key": "kp_a", "name": "A", "summary": "s"}],
                    "mappings": [],
                },
            )
            s.add(p)
            s.commit()
            pid = p.id
        rebuild_question_assets_for_paper_id(pid)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            gid = sync_structured_group(s, paper=p)
            qa = s.scalar(
                select(QuestionAsset).where(
                    QuestionAsset.paper_id == pid, QuestionAsset.question_order == 1
                )
            )
            qa.knowledge_point_keys_json = ["kp_a"]
            s.add(qa)
            item = s.scalar(
                select(GovernanceItem).where(
                    GovernanceItem.group_id == gid, GovernanceItem.question_asset_id == qa.id
                )
            )
            pending_id = item.id
            s.commit()

        r = client.post(
            f"/api/question-bank/{pending_id}/remix-similar",
            json={"count": 3},
        )
        assert r.status_code == 409
        assert "只能复刻已审核的内容" in r.text


def test_get_remix_job_shape():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client)

        def fake_gen(*args, **kwargs):
            return _questions(kwargs.get("n", 3), "api")

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            posted = client.post(
                f"/api/question-bank/{item_id}/remix-similar",
                json={"count": 2},
            )
        assert posted.status_code == 200
        body = posted.json()
        assert body["status"] == "running"
        assert "job_id" in body

        polled = client.get(f"/api/question-bank/remix-jobs/{body['job_id']}")
        assert polled.status_code == 200
        data = polled.json()
        assert set(data.keys()) >= {"job_id", "status", "governance_group_id", "message"}
        assert data["job_id"] == body["job_id"]
        assert data["status"] == "succeeded"
        assert data.get("governance_group_id") in (None, "")


def test_remix_jobs_route_not_asset_detail():
    with TestClient(app) as client:
        r = client.get("/api/question-bank/remix-jobs/fake-job-id")
        assert r.status_code in (404, 200)
        if r.status_code == 404:
            assert "未在可用区" not in r.text


def test_second_running_returns_409():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client)
        with sync_session() as s:
            create_running_job(s, source_item_id=item_id, remix_kind="similar_question")
            s.commit()
        r = client.post(
            f"/api/question-bank/{item_id}/remix-similar",
            json={"count": 3},
        )
        assert r.status_code == 409
        assert MSG_BUSY in r.text