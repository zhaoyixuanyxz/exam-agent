from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem
from app.services.governance_kinds import (
    SOURCE_CHAT,
    STATUS_APPROVED,
    STATUS_MISSING,
    STATUS_PENDING,
    artifact_kind_to_item_kind,
)
from app.services.governance_preview import preview_from_knowledge_json, preview_from_practice_json


def record_chat_generation(
    session: Session,
    *,
    paper: ExamPaper,
    generation_id: str,
    artifacts: Sequence[Artifact],
    intended_kinds: Iterable[str],
    knowledge_point_key: str | None,
    snapshot: dict[str, Any] | None,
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
        if snapshot:
            group.config_snapshot_json = {**(group.config_snapshot_json or {}), **snapshot}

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
            row.preview_text = _preview_for_chat(paper, kind)
        else:
            if row.status != STATUS_APPROVED:
                row.status = STATUS_MISSING
                row.artifact_id = None
        row.updated_at = now
    session.flush()
    return group.id


def _preview_for_chat(paper: ExamPaper, kind: str) -> str:
    from app.services.governance_kinds import KIND_KNOWLEDGE, KIND_PRACTICE_A, KIND_PRACTICE_Q

    if kind == KIND_KNOWLEDGE:
        return preview_from_knowledge_json(paper.knowledge_analysis_json)
    if kind in (KIND_PRACTICE_Q, KIND_PRACTICE_A):
        return preview_from_practice_json(None, answers=(kind == KIND_PRACTICE_A))
    return ""