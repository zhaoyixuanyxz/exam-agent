"""V2.3 题库列表、详情、纠错。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Header, Query

from app.api.deps import get_or_ensure_user
from app.db.models import AppUser
from app.db.v23_ids import DEFAULT_USER_ID
from app.db.sync_session import sync_session
from app.models.schemas import (
    BankItemDTO,
    QuestionAssetDTO,
    QuestionAssetPatchRequest,
    QuestionBankListResponse,
)
from app.services.alignment_save import ALLOWED_SUBJECTS
from app.services.governance_kinds import BANK_KINDS, KIND_STRUCTURED
from app.services.question_bank_query import (
    bank_item_dto_for_approved_item,
    list_bank_items,
    question_asset_to_dto,
)
from app.db.models import QuestionAsset
from app.services.governance_kinds import KIND_STRUCTURED
from app.services.question_bank_query import load_approved_bank_item
from app.services.question_patch import apply_question_patch

router = APIRouter(prefix="/api", tags=["question-bank"])


@router.get("/question-bank", response_model=QuestionBankListResponse)
def get_question_bank(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    subject: str | None = None,
    grade: str | None = None,
    qtype: str | None = None,
    knowledge_point_id: str | None = None,
    chapter: str | None = None,
    source: str | None = None,
    quality: str | None = None,
    review: str | None = None,
    conversation_id: str | None = None,
    kind: str = KIND_STRUCTURED,
    sort: str = "created_desc",
) -> QuestionBankListResponse:
    _ = review
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    subj = (subject or "").strip() or None
    kind_norm = (kind or KIND_STRUCTURED).strip() or KIND_STRUCTURED
    if kind_norm not in BANK_KINDS:
        raise HTTPException(400, f"kind 须为 {', '.join(BANK_KINDS)} 之一。")
    if subj and subj not in ALLOWED_SUBJECTS:
        raise HTTPException(400, f"科目须为{'/'.join(ALLOWED_SUBJECTS)}之一。")
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        items, total = list_bank_items(
            s,
            user=user,
            kind=kind_norm,
            page=page,
            page_size=page_size,
            q=q,
            subject=subj,
            grade=grade,
            qtype=qtype,
            knowledge_point_id=knowledge_point_id,
            chapter=chapter,
            source=source,
            quality=quality,
            conversation_id=conversation_id,
            sort=sort,
        )
    return QuestionBankListResponse(
        items=items, total=total, page=page, page_size=page_size
    )


@router.get("/question-bank/{asset_id}", response_model=BankItemDTO)
def get_question_detail(
    asset_id: str,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> BankItemDTO:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        dto = bank_item_dto_for_approved_item(s, user=user, item_id=asset_id)
        if dto is None:
            raise HTTPException(404, "未在可用区")
        return dto


@router.patch("/question-bank/{item_id}", response_model=QuestionAssetDTO)
def patch_question(
    item_id: str,
    body: QuestionAssetPatchRequest,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> QuestionAssetDTO:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user: AppUser = get_or_ensure_user(s, uid)
        item = load_approved_bank_item(s, user=user, item_id=item_id)
        if item is None:
            raise HTTPException(404, "未在可用区")
        if item.kind != KIND_STRUCTURED:
            raise HTTPException(404, "未在可用区")
        if not item.question_asset_id:
            raise HTTPException(404, "未在可用区")
        qa = s.get(QuestionAsset, item.question_asset_id)
        if qa is None:
            raise HTTPException(404, "not found")
        if (user.role or "") not in ("admin", "researcher"):
            o = qa.owner_user_id
            if o and str(o) not in (str(user.id), str(DEFAULT_USER_ID)):
                raise HTTPException(403, "forbidden")
        try:
            apply_question_patch(s, qa=qa, body=body, actor_user_id=uid)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        s.commit()
        s.refresh(qa)
        return question_asset_to_dto(s, qa)
