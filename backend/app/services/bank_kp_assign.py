from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import KnowledgePointCanonical


def normalize_kp_name(name: str) -> str:
    return " ".join((name or "").split()).casefold()


def upsert_canonical_by_name(
    session: Session, *, name: str, subject: str | None
) -> KnowledgePointCanonical:
    n = " ".join((name or "").split())
    if not n:
        raise ValueError("请写下考点名字")
    subj = (subject or "").strip() or None
    stmt = select(KnowledgePointCanonical)
    if subj:
        stmt = stmt.where(KnowledgePointCanonical.subject == subj)
    else:
        stmt = stmt.where(
            or_(
                KnowledgePointCanonical.subject.is_(None),
                KnowledgePointCanonical.subject == "",
            )
        )
    for row in session.scalars(stmt):
        if normalize_kp_name(row.name or "") == normalize_kp_name(n):
            return row
    kpc = KnowledgePointCanonical(
        id=str(uuid.uuid4()),
        standard_key=f"kp_{uuid.uuid4().hex[:12]}",
        name=n,
        aliases_json=[],
        subject=subj,
    )
    session.add(kpc)
    session.flush()
    return kpc