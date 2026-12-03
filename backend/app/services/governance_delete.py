"""Remove governance rows when chat artifacts or conversations are deleted."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.db.models import GovernanceGroup, GovernanceItem
from app.services.governance_review import recompute_group_status


def purge_governance_for_artifact(session: Session, artifact_id: str) -> None:
    """Delete governance items for this artifact; drop empty groups."""
    items = list(
        session.scalars(
            select(GovernanceItem).where(GovernanceItem.artifact_id == artifact_id)
        ).all()
    )
    if not items:
        return
    group_ids = {i.group_id for i in items}
    for item in items:
        session.delete(item)
    session.flush()
    for gid in group_ids:
        rest = list(
            session.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)).all()
        )
        group = session.get(GovernanceGroup, gid)
        if group is None:
            continue
        if not rest:
            session.delete(group)
        else:
            recompute_group_status(group, rest)
            session.add(group)


async def delete_governance_for_conversation(
    session: AsyncSession, conversation_id: str
) -> None:
    group_ids = list(
        (
            await session.scalars(
                select(GovernanceGroup.id).where(
                    GovernanceGroup.conversation_id == conversation_id
                )
            )
        ).all()
    )
    if not group_ids:
        return
    await session.execute(delete(GovernanceItem).where(GovernanceItem.group_id.in_(group_ids)))
    await session.execute(
        delete(GovernanceGroup).where(GovernanceGroup.conversation_id == conversation_id)
    )