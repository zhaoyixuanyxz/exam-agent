from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import AppUser, Artifact, ExamPaper, GovernanceGroup, GovernanceItem, QuestionAsset
from app.models.schemas import (
    GovernanceGroupDetail,
    GovernanceGroupListItem,
    GovernanceItemDTO,
)
from app.services.artifact_url import artifact_download_url
from app.services.governance_kinds import (
    KIND_KNOWLEDGE,
    KIND_PRACTICE_A,
    KIND_PRACTICE_Q,
    KIND_STRUCTURED,
    SOURCE_CHAT,
    SOURCE_STRUCTURED,
    STATUS_PARTIAL,
    STATUS_PENDING,
)
from app.services.governance_preview import (
    preview_from_knowledge_json,
    preview_from_practice_json,
    preview_from_question_asset,
)
from app.services.question_bank_query import _scope_filter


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


def _effective_preview(session: Session, it: GovernanceItem) -> str:
    stored = (it.preview_text or "").strip()
    if stored:
        return stored
    if it.kind == KIND_KNOWLEDGE:
        group = session.get(GovernanceGroup, it.group_id)
        if group is None:
            return ""
        paper = session.get(ExamPaper, group.paper_id)
        if paper is None:
            return ""
        return preview_from_knowledge_json(paper.knowledge_analysis_json)
    if it.kind == KIND_STRUCTURED and it.question_asset_id:
        qa = session.get(QuestionAsset, it.question_asset_id)
        if qa is None:
            return ""
        opts = qa.options_json if isinstance(qa.options_json, list) else []
        return preview_from_question_asset(
            stem=qa.stem, options=opts, answer=qa.answer
        )
    if it.kind in (KIND_PRACTICE_Q, KIND_PRACTICE_A):
        group = session.get(GovernanceGroup, it.group_id)
        if group is None:
            return ""
        snap = group.config_snapshot_json if isinstance(group.config_snapshot_json, dict) else {}
        return preview_from_practice_json(
            snap.get("practice_payload"),
            answers=(it.kind == KIND_PRACTICE_A),
        )
    return ""


def _group_preview_text(session: Session, items: list[GovernanceItem]) -> str:
    parts: list[str] = []
    for it in items:
        t = _effective_preview(session, it)
        if t:
            parts.append(t)
    return "\n\n".join(parts).strip()[:20_000]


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
        preview_text=_effective_preview(session, it),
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


def is_governance_group_visible(
    session: Session, user: AppUser, group: GovernanceGroup
) -> bool:
    if (user.role or "") == "admin":
        return True
    src = (group.source or "").strip()
    if src == SOURCE_CHAT:
        return True
    if src != SOURCE_STRUCTURED:
        return False
    sf = _scope_filter(user)
    if sf is None:
        return True
    stmt = (
        select(1)
        .select_from(GovernanceItem)
        .join(QuestionAsset, QuestionAsset.id == GovernanceItem.question_asset_id)
        .where(
            GovernanceItem.group_id == group.id,
            GovernanceItem.question_asset_id.isnot(None),
            sf,
        )
        .limit(1)
    )
    return session.scalar(stmt) is not None


def _apply_governance_user_scope(stmt: Any, user: AppUser) -> Any:
    if (user.role or "") == "admin":
        return stmt
    sf = _scope_filter(user)
    structured_ok = exists(
        select(1)
        .select_from(GovernanceItem)
        .join(QuestionAsset, QuestionAsset.id == GovernanceItem.question_asset_id)
        .where(
            GovernanceItem.group_id == GovernanceGroup.id,
            GovernanceItem.question_asset_id.isnot(None),
            sf,
        )
    )
    return stmt.where(
        or_(
            GovernanceGroup.source == SOURCE_CHAT,
            and_(GovernanceGroup.source == SOURCE_STRUCTURED, structured_ok),
        )
    )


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
        preview_text=_group_preview_text(session, items),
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
    user: AppUser,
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
        pending_members = exists(
            select(1)
            .select_from(GovernanceItem)
            .where(
                GovernanceItem.group_id == GovernanceGroup.id,
                GovernanceItem.status == STATUS_PENDING,
            )
        )
        stmt = stmt.where(
            or_(
                GovernanceGroup.status == STATUS_PENDING,
                and_(GovernanceGroup.status == STATUS_PARTIAL, pending_members),
            )
        )
    if source and str(source).strip():
        stmt = stmt.where(GovernanceGroup.source == str(source).strip())
    if paper_id and str(paper_id).strip():
        stmt = stmt.where(GovernanceGroup.paper_id == str(paper_id).strip())

    stmt = _apply_governance_user_scope(stmt, user)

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
    session: Session, group_id: str, *, user: AppUser
) -> GovernanceGroupDetail | None:
    group = session.get(GovernanceGroup, group_id)
    if group is None:
        return None
    if not is_governance_group_visible(session, user, group):
        return None
    items = list(
        session.scalars(
            select(GovernanceItem)
            .where(GovernanceItem.group_id == group.id)
            .order_by(GovernanceItem.created_at.asc())
        ).all()
    )
    return group_to_detail(session, group, items)