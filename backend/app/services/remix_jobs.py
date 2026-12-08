from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import RemixJob

MSG_TIMEOUT = "生成超时，未入库"
MSG_BUSY = "已有复刻进行中"


class RemixBusy(Exception):
    def __init__(self, message: str = MSG_BUSY):
        super().__init__(message)
        self.message = message


def create_running_job(session: Session, *, source_item_id: str, remix_kind: str) -> RemixJob:
    expire_stale_jobs(session)
    row = RemixJob(
        id=str(uuid.uuid4()),
        source_item_id=source_item_id,
        remix_kind=remix_kind,
        status="running",
    )
    try:
        with session.begin_nested():
            session.add(row)
            session.flush()
    except IntegrityError as exc:
        raise RemixBusy(MSG_BUSY) from exc
    return row


def fail_if_running(session: Session, source_item_id: str) -> bool:
    expire_stale_jobs(session)
    row = session.scalar(
        select(RemixJob).where(
            RemixJob.source_item_id == source_item_id,
            RemixJob.status == "running",
        )
    )
    return row is not None


def get_job(session: Session, job_id: str) -> RemixJob | None:
    expire_stale_jobs(session)
    return session.get(RemixJob, job_id)


def mark_succeeded(session: Session, job_id: str, *, result: dict) -> bool:
    row = session.get(RemixJob, job_id)
    if row is None or row.status != "running":
        return False
    row.status = "succeeded"
    row.result_json = dict(result)
    row.governance_group_id = None
    row.message = None
    row.updated_at = datetime.utcnow()
    return True


def mark_failed(session: Session, job_id: str, message: str) -> None:
    row = session.get(RemixJob, job_id)
    if row is None:
        return
    if row.status != "running":
        return
    row.status = "failed"
    row.message = message
    row.updated_at = datetime.utcnow()


def expire_stale_jobs(session: Session, minutes: int = 10) -> int:
    cutoff = datetime.utcnow() - timedelta(minutes=minutes)
    rows = list(
        session.scalars(
            select(RemixJob).where(
                RemixJob.status == "running",
                RemixJob.created_at < cutoff,
            )
        )
    )
    for row in rows:
        row.status = "failed"
        row.message = MSG_TIMEOUT
        row.updated_at = datetime.utcnow()
    return len(rows)


def job_is_running(session: Session, job_id: str | None) -> bool:
    if not job_id:
        return True
    expire_stale_jobs(session)
    row = session.get(RemixJob, job_id)
    return row is not None and row.status == "running"
