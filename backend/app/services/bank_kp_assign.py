from __future__ import annotations

import uuid

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import KnowledgePointCanonical, QuestionAsset
from app.models.schemas import QuestionAssetPatchRequest
from app.services.json_from_llm import parse_pydantic_from_llm_text
from app.services.llm_errors import user_message_for_llm_error
from app.services.paper_ai import _invoke_text
from app.services.question_patch import apply_question_patch


class _KpNameOut(BaseModel):
    name: str = ""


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


def assign_named_knowledge_point(
    session: Session,
    *,
    qa: QuestionAsset,
    name: str,
    subject: str | None,
    actor_user_id: str,
    link_raw_key: str = "manual",
) -> KnowledgePointCanonical:
    kpc = upsert_canonical_by_name(session, name=name, subject=subject)
    apply_question_patch(
        session,
        qa=qa,
        body=QuestionAssetPatchRequest(knowledge_point_ids=[kpc.id]),
        actor_user_id=actor_user_id,
        link_raw_key=link_raw_key,
    )
    return kpc


def parse_generated_kp_name(text: str) -> str:
    try:
        obj = parse_pydantic_from_llm_text(text, _KpNameOut)
    except ValueError as e:
        raise ValueError("没能识别考点，请自填或再试") from e
    n = " ".join((obj.name or "").split())
    if not n:
        raise ValueError("没能识别考点，请自填或再试")
    return n


def default_generate_kp_name(*, stem: str, options: list | None, subject: str | None) -> str:
    opts = ""
    if options:
        opts = "\n选项：\n" + "\n".join(str(x) for x in options)
    system = (
        "你是中学教师。根据一道题判断最贴切的一个考点名称。"
        '只输出 JSON：{"name": "考点名"}。只要一个名字，不要编号。'
    )
    human = f"学科：{(subject or '').strip() or '未标'}\n题干：{(stem or '')[:4000]}{opts}"
    try:
        raw = _invoke_text(system, human, max_tokens=200, temperature=0.1)
    except Exception as e:
        raise ValueError(user_message_for_llm_error(e)) from e
    return parse_generated_kp_name(raw)


def assign_generated_knowledge_point(
    session: Session,
    *,
    qa: QuestionAsset,
    subject: str | None,
    actor_user_id: str,
    generate_name=None,
) -> KnowledgePointCanonical:
    fn = generate_name or (
        lambda **kw: default_generate_kp_name(
            stem=qa.stem or "",
            options=qa.options_json,
            subject=subject,
        )
    )
    name = fn(stem=qa.stem or "", options=qa.options_json, subject=subject)
    return assign_named_knowledge_point(
        session,
        qa=qa,
        name=name,
        subject=subject,
        actor_user_id=actor_user_id,
        link_raw_key="generated",
    )