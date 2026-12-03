from sqlalchemy.ext.asyncio import AsyncEngine

from app.db.migrate import (
    apply_sqlite_artifact_v21_columns,
    apply_sqlite_edu_policy_tables,
    apply_sqlite_exam_paper_anthology_split_status,
    apply_sqlite_exam_paper_knowledge_explanation_hidden,
    apply_sqlite_exam_paper_practice_config_column,
    apply_sqlite_exam_paper_v2_columns,
    apply_sqlite_governance_tables,
    apply_sqlite_question_assets_v23_columns,
    apply_sqlite_remix_jobs,
)
from app.db.models import Base
from app.db.session import engine
from app.db.seed_v23 import ensure_v23_seed_data
from app.db.sync_session import sync_session
from app.services.governance_intake import backfill_legacy_governance


async def init_db(db_engine: AsyncEngine | None = None) -> None:
    eng = db_engine or engine
    async with eng.begin() as conn:
        await conn.run_sync(apply_sqlite_governance_tables)
        await conn.run_sync(apply_sqlite_edu_policy_tables)
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(apply_sqlite_remix_jobs)
        await conn.run_sync(apply_sqlite_exam_paper_v2_columns)
        await conn.run_sync(apply_sqlite_exam_paper_practice_config_column)
        await conn.run_sync(apply_sqlite_exam_paper_knowledge_explanation_hidden)
        await conn.run_sync(apply_sqlite_artifact_v21_columns)
        await conn.run_sync(apply_sqlite_question_assets_v23_columns)
        await conn.run_sync(apply_sqlite_exam_paper_anthology_split_status)
        await conn.run_sync(apply_sqlite_governance_tables)
        await conn.run_sync(apply_sqlite_remix_jobs)
        await conn.run_sync(apply_sqlite_edu_policy_tables)
    await ensure_v23_seed_data(eng)
    with sync_session() as s:
        backfill_legacy_governance(s)
        s.commit()
