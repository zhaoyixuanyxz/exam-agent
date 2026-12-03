from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.main import app
from app.db.sync_session import sync_session


def test_governance_tables_exist():
    with TestClient(app):
        with sync_session() as s:
            insp = inspect(s.bind)
            assert insp.has_table("governance_groups")
            assert insp.has_table("governance_items")
            cols_g = {c["name"] for c in insp.get_columns("governance_groups")}
            cols_i = {c["name"] for c in insp.get_columns("governance_items")}
            assert "generation_id" in cols_g
            assert "question_asset_id" in cols_i
            s.execute(
                text(
                    "INSERT INTO governance_groups "
                    "(id, source, status, conversation_id, paper_id, generation_id) "
                    "VALUES ('g1','chat_generation','pending_review','c1','p1','gen-schema-smoke')"
                )
            )
            s.commit()