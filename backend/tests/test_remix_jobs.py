from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.db.sync_session import sync_session
from app.main import app
from app.services.remix_jobs import (
    create_running_job,
    expire_stale_jobs,
    fail_if_running,
    get_job,
    mark_succeeded,
)


def test_create_and_conflict():
    with TestClient(app):
        with sync_session() as s:
            j = create_running_job(s, source_item_id="it1", remix_kind="similar_question")
            s.commit()
            assert j.status == "running"
            assert fail_if_running(s, "it1") is True
            mark_succeeded(s, j.id, governance_group_id="g1")
            s.commit()
            assert fail_if_running(s, "it1") is False
            got = get_job(s, j.id)
            assert got.status == "succeeded"
            assert got.governance_group_id == "g1"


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