from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.db.models import RemixJob
from app.db.sync_session import sync_session
from app.main import app
from app.services.remix_jobs import (
    RemixBusy,
    create_running_job,
    expire_stale_jobs,
    fail_if_running,
    get_job,
    mark_succeeded,
)


def test_mark_succeeded_stores_result_json():
    with TestClient(app):
        with sync_session() as s:
            j = create_running_job(s, source_item_id="it-result-json", remix_kind="similar_question")
            s.commit()
            jid = j.id
        payload = {
            "remix_kind": "similar_question",
            "questions": [{"qtype": "填空", "stem": "一", "options": [], "answer_outline": "【思路】a\n【解答】b\n【相关知识点】c"}],
            "practice_download_url": "/export-files/a.pdf",
            "answer_download_url": "/export-files/b.pdf",
        }
        with sync_session() as s:
            assert mark_succeeded(s, jid, result=payload) is True
            s.commit()
        with sync_session() as s:
            got = s.get(RemixJob, jid)
            assert got.status == "succeeded"
            assert got.governance_group_id is None
            assert got.result_json["questions"][0]["stem"] == "一"


def test_create_and_conflict():
    with TestClient(app):
        with sync_session() as s:
            j = create_running_job(s, source_item_id="it1", remix_kind="similar_question")
            s.commit()
            assert j.status == "running"
            assert fail_if_running(s, "it1") is True
            mark_succeeded(s, j.id, result={"remix_kind": "similar_question", "questions": []})
            s.commit()
            assert fail_if_running(s, "it1") is False
            got = get_job(s, j.id)
            assert got.status == "succeeded"
            assert got.governance_group_id is None


def test_expire_stale():
    with TestClient(app):
        with sync_session() as s:
            j = create_running_job(s, source_item_id="it2", remix_kind="explainer_paper")
            j.created_at = datetime.utcnow() - timedelta(minutes=11)
            s.commit()
            n = expire_stale_jobs(s, minutes=10)
            s.commit()
            assert n == 1
            assert get_job(s, j.id).status == "failed"
            assert "超时" in (get_job(s, j.id).message or "")


def test_expire_on_get_is_committed():
    with TestClient(app) as client:
        with sync_session() as s:
            j = create_running_job(s, source_item_id="it-expire-get", remix_kind="similar_question")
            j.created_at = datetime.utcnow() - timedelta(minutes=11)
            s.commit()
            jid = j.id
        polled = client.get(f"/api/question-bank/remix-jobs/{jid}")
        assert polled.status_code == 200
        assert polled.json()["status"] == "failed"
        assert "超时" in (polled.json().get("message") or "")
        with sync_session() as s:
            got = get_job(s, jid)
            assert got.status == "failed"
            assert mark_succeeded(s, jid, result={}) is False
            s.commit()
            assert get_job(s, jid).status == "failed"


def test_second_create_running_raises_busy():
    with TestClient(app):
        with sync_session() as s:
            create_running_job(s, source_item_id="it-lock", remix_kind="similar_question")
            s.commit()
            try:
                create_running_job(s, source_item_id="it-lock", remix_kind="explainer_paper")
                s.commit()
                raised = False
            except RemixBusy:
                raised = True
            assert raised is True