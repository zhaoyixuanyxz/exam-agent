import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import KnowledgePointCanonical
from app.db.sync_session import sync_session
from app.main import app
from app.services.bank_kp_assign import upsert_canonical_by_name


def test_upsert_reuses_same_subject_and_name():
    with TestClient(app):
        with sync_session() as s:
            existing = KnowledgePointCanonical(
                id=str(uuid.uuid4()),
                standard_key="kp_sqrt",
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