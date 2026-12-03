"""教育政策只读列表与门控刷新 HTTP API。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import EduPolicyItem, EduPolicyRefreshState
from app.db.sync_session import sync_session
from app.models.schemas import (
    EduPolicyItemDTO,
    EduPolicyListResponse,
    EduPolicySourceDTO,
)
from app.services.edu_policy_filter import shanghai_today, within_365_days
from app.services.edu_policy_refresh import refresh_edu_policy
from app.services.edu_policy_sources import POLICY_SOURCES, source_by_id

router = APIRouter(prefix="/api/edu-policy", tags=["edu-policy"])


def _source_name(source_id: str) -> str:
    try:
        return source_by_id(source_id).name
    except KeyError:
        return source_id


def _build_edu_policy_list(session: Session) -> EduPolicyListResponse:
    rows = session.scalars(
        select(EduPolicyItem).order_by(EduPolicyItem.published_at.desc())
    ).all()

    today = shanghai_today()
    items = [
        EduPolicyItemDTO(
            source_id=row.source_id,
            source_name=_source_name(row.source_id),
            title=row.title,
            published_at=row.published_at,
            canonical_url=row.canonical_url,
            exam_shift=row.exam_shift,
            item_mix=row.item_mix,
            tutoring_focus=row.tutoring_focus,
            hints_status=row.hints_status,
        )
        for row in rows
        if within_365_days(row.published_at.date(), today)
    ]

    state = session.get(EduPolicyRefreshState, "global")
    last_success_at = state.last_success_at if state else None
    source_status = dict(state.source_status_json or {}) if state else {}

    sources = [
        EduPolicySourceDTO(
            source_id=src.source_id, name=src.name, listing_url=src.listing_url
        )
        for src in POLICY_SOURCES
    ]

    return EduPolicyListResponse(
        items=items,
        last_success_at=last_success_at,
        sources=sources,
        source_status=source_status,
    )


@router.get("", response_model=EduPolicyListResponse)
def get_edu_policy() -> EduPolicyListResponse:
    with sync_session() as session:
        return _build_edu_policy_list(session)


@router.post("/refresh", response_model=EduPolicyListResponse)
def post_edu_policy_refresh() -> EduPolicyListResponse:
    if not settings.edu_policy_refresh_enabled:
        raise HTTPException(404)
    refresh_edu_policy()
    with sync_session() as session:
        return _build_edu_policy_list(session)