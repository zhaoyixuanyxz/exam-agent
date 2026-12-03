from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem
from app.models.schemas import (
    GovernanceGroupDetail,
    GovernanceGroupListItem,
    GovernanceItemDTO,
)
from app.services.artifact_url import artifact_download_url
from app.services.governance_kinds import STATUS_PARTIAL, STATUS_PENDING


def _dt_iso(t: datetime | None) -> str | None:
    if t is None:
        return None
    return t.isoformat()


def _kinds_summary(items: list[GovernanceItem]) -> list[str]:
    seen: list[str] = []
    for it in items:
        k = (it.kind or "").strip()
        if k and k not in seen:
            seen.append(k)
    return seen


def _item_dto(session: Session, it: GovernanceItem) -> GovernanceItemDTO:
    download_url = ""
    if it.artifact_id:
        art = session.get(Artifact, it.artifact_id)
        if art and art.path:
            download_url = artifact_download_url(art.path)
    return GovernanceItemDTO(
        id=it.id,
        kind=it.kind,
        status=it.status,
        preview_text=(it.preview_text or ""),
        download_url=download_url,
        reject_reason=it.reject_reason,
        artifact_id=it.artifact_id,
        question_asset_id=it.question_asset_id,
    )


def _paper_name(session: Session, paper_id: str) -> str:
    paper = session.get(ExamPaper, paper_id)
    if paper is None:
        return ""
    return (paper.display_name or "").strip()


def group_to_list_item(
    session: Session, group: GovernanceGroup, items: list[GovernanceItem]
) -> GovernanceGroupListItem:
    return GovernanceGroupListItem(
        id=group.id,
        source=group.source,
        status=group.status,
        paper_id=group.paper_id,
        paper_name=_paper_name(session, group.paper_id),
        knowledge_point_key=group.knowledge_point_key,
        kinds_summary=_kinds_summary(items),
        created_at=_dt_iso(group.created_at),
    )


def group_to_detail(
    session: Session, group: GovernanceGroup, items: list[GovernanceItem]
) -> GovernanceGroupDetail:
    base = group_to_list_item(session, group, items)
    return GovernanceGroupDetail(
        **base.model_dump(),
        conversation_id=group.conversation_id,
        generation_id=group.generation_id,
        config_snapshot=dict(group.config_snapshot_json or {}),
        reject_reason=group.reject_reason,
        items=[_item_dto(session, it) for it in items],
    )


def list_governance_groups(
    session: Session,
    *,
    status: str | None = None,
    source: str | None = None,
    paper_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[GovernanceGroup, list[GovernanceItem]]], int]:
    page = max(1, page)
    page_size = min(100, max(1, page_size))

    stmt = select(GovernanceGroup)
    if status and str(status).strip():
        stmt = stmt.where(GovernanceGroup.status == str(status).strip())
    else:
        stmt = stmt.where(GovernanceGroup.status.in_([STATUS_PENDING, STATUS_PARTIAL]))
    if source and str(source).strip():
        stmt = stmt.where(GovernanceGroup.source == str(source).strip())
    if paper_id and str(paper_id).strip():
        stmt = stmt.where(GovernanceGroup.paper_id == str(paper_id).strip())

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int(session.scalar(count_stmt) or 0)

    rows = list(
        session.scalars(
            stmt.order_by(GovernanceGroup.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    out: list[tuple[GovernanceGroup, list[GovernanceItem]]] = []
    for g in rows:
        items = list(
            session.scalars(
                select(GovernanceItem)
                .where(GovernanceItem.group_id == g.id)
                .order_by(GovernanceItem.created_at.asc())
            ).all()
        )
        out.append((g, items))
    return out, total


def get_governance_group_detail(
    session: Session, group_id: str
) -> GovernanceGroupDetail | None:
    group = session.get(GovernanceGroup, group_id)
    if group is None:
        return None
    items = list(
        session.scalars(
            select(GovernanceItem)
            .where(GovernanceItem.group_id == group.id)
            .order_by(GovernanceItem.created_at.asc())
        ).all()
    )
    return group_to_detail(session, group, items)