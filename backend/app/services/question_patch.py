"""人工纠错、审核字段更新。"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.models import KnowledgePointCanonical, QuestionAsset, QuestionKnowledgeLink
from app.models.schemas import QuestionAssetPatchRequest
from app.services.audit_log import log_action


def apply_question_patch(
    session: Session,
    *,
    qa: QuestionAsset,
    body: QuestionAssetPatchRequest,
    actor_user_id: str,
    link_raw_key: str = "manual",
) -> None:
    if body.qtype is not None:
        qa.qtype = str(body.qtype)
    if body.difficulty is not None:
        qa.difficulty = body.difficulty
    if body.chapter_path is not None:
        qa.chapter_path = body.chapter_path
    if body.quality_status is not None:
        qa.quality_status = str(body.quality_status)
    if body.review_status is not None:
        raise ValueError("审核状态请在治理台修改")
    if body.answer is not None:
        qa.answer = body.answer
    if body.explanation is not None:
        qa.explanation = body.explanation
    if body.knowledge_point_ids is not None:
        resolved: list[KnowledgePointCanonical] = []
        for kpid in body.knowledge_point_ids:
            kpc = session.get(KnowledgePointCanonical, str(kpid).strip())
            if kpc is None:
                raise ValueError("这个考点已经不在列表里，请另选一个")
            resolved.append(kpc)
        session.execute(
            delete(QuestionKnowledgeLink).where(QuestionKnowledgeLink.question_asset_id == qa.id)
        )
        keys: list[str] = []
        for kpc in resolved:
            session.add(
                QuestionKnowledgeLink(
                    id=str(uuid.uuid4()),
                    question_asset_id=qa.id,
                    knowledge_point_id=str(kpc.id),
                    raw_key=link_raw_key,
                )
            )
            sk = (kpc.standard_key or "").strip()
            if sk:
                keys.append(sk)
        qa.knowledge_point_keys_json = keys
    qa.updated_at = datetime.utcnow()
    log_action(
        session,
        user_id=actor_user_id,
        action="question.patch",
        resource_type="question_asset",
        resource_id=qa.id,
        detail=body.model_dump(exclude_unset=True),
    )
