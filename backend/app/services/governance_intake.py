from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Iterable, Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem, QuestionAsset
from app.services.governance_kinds import (
    KIND_KNOWLEDGE,
    KIND_PRACTICE_A,
    KIND_PRACTICE_Q,
    KIND_STRUCTURED,
    SOURCE_CHAT,
    SOURCE_STRUCTURED,
    STATUS_APPROVED,
    STATUS_MISSING,
    STATUS_PENDING,
    artifact_kind_to_item_kind,
    structured_generation_id,
)

_CHAT_ARTIFACT_KINDS = ("knowledge_pdf", "pdf_question", "pdf_answer")
from app.services.governance_preview import (
    preview_from_knowledge_json,
    preview_from_practice_json,
    preview_from_question_asset,
)


def record_chat_generation(
    session: Session,
    *,
    paper: ExamPaper,
    generation_id: str,
    artifacts: Sequence[Artifact],
    intended_kinds: Iterable[str],
    knowledge_point_key: str | None,
    snapshot: dict[str, Any] | None,
    practice_payload: dict[str, Any] | None = None,
) -> str:
    gid = (generation_id or "").strip()
    if not gid:
        raise ValueError("generation_id required")
    now = datetime.utcnow()
    group = session.scalar(
        select(GovernanceGroup).where(
            GovernanceGroup.source == SOURCE_CHAT,
            GovernanceGroup.generation_id == gid,
        )
    )
    if group is None:
        group = GovernanceGroup(
            id=str(uuid.uuid4()),
            source=SOURCE_CHAT,
            status=STATUS_PENDING,
            conversation_id=paper.conversation_id,
            paper_id=paper.id,
            knowledge_point_key=(knowledge_point_key or None),
            generation_id=gid,
            config_snapshot_json=dict(snapshot or {}),
            created_at=now,
            updated_at=now,
        )
        session.add(group)
        session.flush()
    else:
        group.updated_at = now

    merged = {**(group.config_snapshot_json or {})}
    if snapshot:
        merged.update(snapshot)
    if practice_payload:
        merged["practice_payload"] = practice_payload
    group.config_snapshot_json = merged

    existing = {
        it.kind: it
        for it in session.scalars(
            select(GovernanceItem).where(GovernanceItem.group_id == group.id)
        ).all()
    }
    by_item_kind: dict[str, Artifact] = {}
    for art in artifacts:
        ik = artifact_kind_to_item_kind(art.kind)
        if ik:
            by_item_kind[ik] = art

    intended = list(dict.fromkeys(intended_kinds))
    for kind in intended:
        art = by_item_kind.get(kind)
        row = existing.get(kind)
        if row is None:
            row = GovernanceItem(
                id=str(uuid.uuid4()),
                group_id=group.id,
                kind=kind,
                status=STATUS_PENDING if art is not None else STATUS_MISSING,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            existing[kind] = row
        if art is not None:
            row.artifact_id = art.id
            row.status = STATUS_PENDING
            row.preview_text = _preview_for_chat(paper, kind, practice_payload)
        else:
            if row.status != STATUS_APPROVED:
                row.status = STATUS_MISSING
                row.artifact_id = None
        row.updated_at = now
    session.flush()
    return group.id


def sync_structured_group(session: Session, *, paper: ExamPaper) -> str:
    sv = int(paper.structured_version or 0)
    gen_id = structured_generation_id(paper.id, sv)
    now = datetime.utcnow()
    align = paper.alignment_json
    snapshot = dict(align) if isinstance(align, dict) else {}

    group = session.scalar(
        select(GovernanceGroup).where(
            GovernanceGroup.source == SOURCE_STRUCTURED,
            GovernanceGroup.generation_id == gen_id,
        )
    )
    if group is None:
        group = GovernanceGroup(
            id=str(uuid.uuid4()),
            source=SOURCE_STRUCTURED,
            status=STATUS_PENDING,
            conversation_id=paper.conversation_id,
            paper_id=paper.id,
            knowledge_point_key=None,
            generation_id=gen_id,
            reject_reason=None,
            config_snapshot_json=snapshot or None,
            created_at=now,
            updated_at=now,
        )
        session.add(group)
        session.flush()
    else:
        group.status = STATUS_PENDING
        group.reject_reason = None
        group.updated_at = now
        if snapshot:
            group.config_snapshot_json = snapshot

    session.execute(delete(GovernanceItem).where(GovernanceItem.group_id == group.id))

    assets = list(
        session.scalars(
            select(QuestionAsset)
            .where(
                QuestionAsset.paper_id == paper.id,
                QuestionAsset.structured_version == sv,
            )
            .order_by(QuestionAsset.question_order)
        ).all()
    )
    for qa in assets:
        qa.review_status = STATUS_PENDING
        qa.updated_at = now
        session.add(
            GovernanceItem(
                id=str(uuid.uuid4()),
                group_id=group.id,
                kind=KIND_STRUCTURED,
                status=STATUS_PENDING,
                question_asset_id=qa.id,
                preview_text=preview_from_question_asset(
                    stem=qa.stem,
                    options=qa.options_json,
                    answer=qa.answer,
                ),
                created_at=now,
                updated_at=now,
            )
        )
    session.flush()
    return group.id


def _preview_for_chat(
    paper: ExamPaper, kind: str, practice_payload: dict[str, Any] | None = None
) -> str:
    if kind == KIND_KNOWLEDGE:
        return preview_from_knowledge_json(paper.knowledge_analysis_json)
    if kind in (KIND_PRACTICE_Q, KIND_PRACTICE_A):
        return preview_from_practice_json(
            practice_payload, answers=(kind == KIND_PRACTICE_A)
        )
    return ""


def _intended_kinds_for_chat_artifact(art: Artifact) -> tuple[str, ...]:
    ik = artifact_kind_to_item_kind(art.kind)
    if ik == KIND_KNOWLEDGE:
        return (KIND_KNOWLEDGE,)
    if ik == KIND_PRACTICE_Q:
        return (KIND_PRACTICE_Q, KIND_PRACTICE_A)
    if ik == KIND_PRACTICE_A:
        return (KIND_PRACTICE_A,)
    return ()


def backfill_legacy_governance(session: Session) -> None:
    """Legacy migration: rows without governance → pending groups (idempotent)."""
    now = datetime.utcnow()
    linked_qa_ids = {
        qid
        for qid in session.scalars(
            select(GovernanceItem.question_asset_id).where(
                GovernanceItem.question_asset_id.is_not(None)
            )
        ).all()
        if qid
    }
    for qa in session.scalars(select(QuestionAsset)).all():
        if qa.id in linked_qa_ids:
            continue
        if qa.review_status != STATUS_PENDING:
            qa.review_status = STATUS_PENDING
            qa.updated_at = now

    papers = session.scalars(
        select(ExamPaper).where(ExamPaper.structured_confirm_status == "confirmed")
    ).all()
    for paper in papers:
        gen_id = structured_generation_id(paper.id, int(paper.structured_version or 0))
        has_group = session.scalar(
            select(GovernanceGroup.id).where(
                GovernanceGroup.source == SOURCE_STRUCTURED,
                GovernanceGroup.generation_id == gen_id,
            )
        )
        if has_group is None:
            sync_structured_group(session, paper=paper)

    linked_artifact_ids = set(
        session.scalars(
            select(GovernanceItem.artifact_id).where(GovernanceItem.artifact_id.is_not(None))
        ).all()
    )
    arts = session.scalars(
        select(Artifact)
        .where(Artifact.kind.in_(_CHAT_ARTIFACT_KINDS))
        .order_by(Artifact.created_at)
    ).all()
    for art in arts:
        if art.id in linked_artifact_ids:
            continue
        paper = session.get(ExamPaper, art.paper_id)
        if paper is None:
            continue
        intended = _intended_kinds_for_chat_artifact(art)
        if not intended:
            continue
        snap = dict(art.config_snapshot_json) if isinstance(art.config_snapshot_json, dict) else {}
        snap.setdefault("generation_id", art.id)
        record_chat_generation(
            session,
            paper=paper,
            generation_id=art.id,
            artifacts=[art],
            intended_kinds=intended,
            knowledge_point_key=art.knowledge_point_key,
            snapshot=snap,
        )
    session.flush()