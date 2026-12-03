from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import GovernanceGroup, GovernanceItem, QuestionAsset
from app.services.governance_kinds import (
    KIND_STRUCTURED,
    STATUS_APPROVED,
    STATUS_MISSING,
    STATUS_PARTIAL,
    STATUS_PENDING,
    STATUS_REJECTED,
)


def recompute_group_status(group: GovernanceGroup, items: list[GovernanceItem]) -> None:
    active = [i for i in items if i.status != STATUS_MISSING]
    if not active:
        group.status = STATUS_PENDING
        return
    statuses = [i.status for i in active]
    if all(s == STATUS_APPROVED for s in statuses):
        group.status = STATUS_APPROVED
    elif all(s == STATUS_REJECTED for s in statuses):
        group.status = STATUS_REJECTED
    elif all(s == STATUS_PENDING for s in statuses):
        group.status = STATUS_PENDING
    else:
        group.status = STATUS_PARTIAL


def _load_group_items(session: Session, group_id: str) -> tuple[GovernanceGroup, list[GovernanceItem]]:
    group = session.get(GovernanceGroup, group_id)
    if group is None:
        raise ValueError("group not found")
    items = list(
        session.scalars(select(GovernanceItem).where(GovernanceItem.group_id == group_id)).all()
    )
    return group, items


def _sync_question_asset_review(session: Session, item: GovernanceItem, status: str) -> None:
    if not item.question_asset_id:
        return
    qa = session.get(QuestionAsset, item.question_asset_id)
    if qa is None:
        return
    qa.review_status = status
    qa.updated_at = datetime.utcnow()


def approve_group(session: Session, *, group_id: str) -> None:
    now = datetime.utcnow()
    group, items = _load_group_items(session, group_id)
    for item in items:
        if item.status == STATUS_MISSING:
            continue
        if item.status != STATUS_APPROVED:
            item.status = STATUS_APPROVED
            item.reject_reason = None
            item.updated_at = now
        if item.kind == KIND_STRUCTURED:
            _sync_question_asset_review(session, item, STATUS_APPROVED)
    group.reject_reason = None
    recompute_group_status(group, items)
    group.updated_at = now


def reject_group(session: Session, *, group_id: str, reason: str) -> None:
    text = (reason or "").strip()
    if not text:
        raise ValueError("请填写驳回原因")
    now = datetime.utcnow()
    group, items = _load_group_items(session, group_id)
    group.reject_reason = text
    for item in items:
        if item.status == STATUS_MISSING:
            continue
        if item.status != STATUS_REJECTED:
            item.status = STATUS_REJECTED
            item.reject_reason = text
            item.updated_at = now
        if item.kind == KIND_STRUCTURED:
            _sync_question_asset_review(session, item, STATUS_REJECTED)
    recompute_group_status(group, items)
    group.updated_at = now


def _require_structured_item(session: Session, item_id: str) -> GovernanceItem:
    item = session.get(GovernanceItem, item_id)
    if item is None:
        raise ValueError("item not found")
    if item.kind != KIND_STRUCTURED:
        raise ValueError("聊天组请整组审核")
    if item.status == STATUS_MISSING:
        raise ValueError("missing 项不可审核")
    return item


def approve_item(session: Session, *, item_id: str) -> None:
    now = datetime.utcnow()
    item = _require_structured_item(session, item_id)
    if item.status != STATUS_APPROVED:
        item.status = STATUS_APPROVED
        item.reject_reason = None
        item.updated_at = now
    _sync_question_asset_review(session, item, STATUS_APPROVED)
    group = session.get(GovernanceGroup, item.group_id)
    if group is None:
        return
    items = list(
        session.scalars(select(GovernanceItem).where(GovernanceItem.group_id == group.id)).all()
    )
    recompute_group_status(group, items)
    group.updated_at = now


def reject_item(session: Session, *, item_id: str, reason: str) -> None:
    text = (reason or "").strip()
    if not text:
        raise ValueError("请填写驳回原因")
    now = datetime.utcnow()
    item = _require_structured_item(session, item_id)
    if item.status != STATUS_REJECTED:
        item.status = STATUS_REJECTED
        item.reject_reason = text
        item.updated_at = now
    _sync_question_asset_review(session, item, STATUS_REJECTED)
    group = session.get(GovernanceGroup, item.group_id)
    if group is None:
        return
    items = list(
        session.scalars(select(GovernanceItem).where(GovernanceItem.group_id == group.id)).all()
    )
    recompute_group_status(group, items)
    group.updated_at = now