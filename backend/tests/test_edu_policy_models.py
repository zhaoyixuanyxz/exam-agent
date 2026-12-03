from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.db.models import EduPolicyItem, EduPolicyRefreshState
from app.db.sync_session import sync_engine
from app.main import app


def test_edu_policy_tables_exist():
    with TestClient(app):
        insp = inspect(sync_engine)
        assert "edu_policy_items" in insp.get_table_names()
        cols = {c["name"] for c in insp.get_columns("edu_policy_items")}
        assert "canonical_url" in cols
        assert "exam_shift" in cols
        assert "body_html" not in cols
        index_names = {idx["name"] for idx in insp.get_indexes("edu_policy_items")}
        assert "uq_edu_policy_url" in index_names
        assert "edu_policy_refresh_state" in insp.get_table_names()
        assert EduPolicyItem.__tablename__ == "edu_policy_items"
        assert EduPolicyRefreshState.__tablename__ == "edu_policy_refresh_state"