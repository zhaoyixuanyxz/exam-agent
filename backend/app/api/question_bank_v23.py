"""V2.3 题库列表、详情、纠错。"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Header, Query
from sqlalchemy import select

from app.api.deps import get_or_ensure_user
from app.db.models import AppUser, GovernanceGroup, RemixJob
from app.db.v23_ids import DEFAULT_USER_ID
from app.db.sync_session import sync_session
from app.models.schemas import (
    BankItemDTO,
    BankKnowledgePointBody,
    QuestionAssetDTO,
    QuestionAssetPatchRequest,
    QuestionBankListResponse,
    RemixExplainerRequest,
    RemixJobDTO,
    RemixPracticeRequest,
    RemixSimilarRequest,
)
from app.services.remix_jobs import (
    MSG_BUSY,
    RemixBusy,
    create_running_job,
    expire_stale_jobs,
    fail_if_running,
    get_job,
    job_is_running,
)
from app.services.remix_run import (
    RemixError,
    RemixJobFailed,
    run_explainer_paper,
    run_practice,
    run_similar,
    validate_explainer_paper,
    validate_practice,
    validate_similar,
)
from app.services.alignment_save import ALLOWED_SUBJECTS
from app.services.governance_kinds import BANK_KINDS, KIND_STRUCTURED
from app.services.question_bank_query import (
    bank_item_dto_for_approved_item,
    list_bank_items,
    question_asset_to_dto,
)
from app.db.models import QuestionAsset
from app.services.question_bank_query import load_approved_bank_item
from app.services import bank_kp_assign
from app.services.bank_kp_assign import assign_named_knowledge_point
from app.services.question_patch import apply_question_patch

router = APIRouter(prefix="/api", tags=["question-bank"])

_MSG_GEN_FAILED = "生成失败，未入库"


def _remix_job_dto(row: RemixJob) -> RemixJobDTO:
    return RemixJobDTO(
        job_id=row.id,
        status=row.status,
        governance_group_id=row.governance_group_id,
        message=row.message,
    )


def _execute_remix(
    job_id: str,
    user_id: str,
    remix_kind: str,
    item_id: str,
    params: dict[str, Any],
) -> None:
    from app.services.remix_jobs import mark_failed, mark_succeeded

    with sync_session() as s:
        user = get_or_ensure_user(s, user_id)
        try:
            expire_stale_jobs(s)
            if not job_is_running(s, job_id):
                s.commit()
                return
            if remix_kind == "similar_question":
                gen_id = run_similar(
                    s, user, item_id, int(params["count"]), job_id=job_id
                )
            elif remix_kind == "explainer_paper":
                gen_id = run_explainer_paper(
                    s,
                    user,
                    item_id,
                    str(params["difficulty"]),
                    bool(params["include_figures"]),
                    job_id=job_id,
                )
            elif remix_kind == "knowledge_practice":
                gen_id = run_practice(
                    s,
                    user,
                    item_id,
                    int(params["count"]),
                    str(params["difficulty"]),
                    bool(params["include_figures"]),
                    job_id=job_id,
                )
            else:
                mark_failed(s, job_id, _MSG_GEN_FAILED)
                s.commit()
                return
            if not job_is_running(s, job_id):
                s.rollback()
                return
            grp = s.scalar(
                select(GovernanceGroup).where(GovernanceGroup.generation_id == gen_id)
            )
            if grp is None:
                mark_failed(s, job_id, _MSG_GEN_FAILED)
            elif not mark_succeeded(s, job_id, governance_group_id=grp.id):
                s.rollback()
                return
            s.commit()
        except RemixJobFailed as e:
            s.rollback()
            mark_failed(s, job_id, e.message)
            s.commit()
        except RemixError as e:
            s.rollback()
            mark_failed(s, job_id, e.message)
            s.commit()
        except Exception:
            s.rollback()
            mark_failed(s, job_id, _MSG_GEN_FAILED)
            s.commit()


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


@router.get("/question-bank/remix-jobs/{job_id}", response_model=RemixJobDTO)
def get_remix_job(
    job_id: str,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> RemixJobDTO:
    _ = x_user_id
    with sync_session() as s:
        row = get_job(s, job_id)
        if row is None:
            raise HTTPException(404, "not found")
        s.commit()
        return _remix_job_dto(row)


@router.post("/question-bank/{item_id}/remix-similar", response_model=RemixJobDTO)
def remix_similar(
    item_id: str,
    body: RemixSimilarRequest,
    background_tasks: BackgroundTasks,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> RemixJobDTO:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user = get_or_ensure_user(s, uid)
        try:
            validate_similar(s, user, item_id, body.count)
        except RemixError as e:
            raise HTTPException(e.status_code, e.message) from e
        if fail_if_running(s, item_id):
            raise HTTPException(409, MSG_BUSY)
        try:
            job = create_running_job(s, source_item_id=item_id, remix_kind="similar_question")
        except RemixBusy as e:
            raise HTTPException(409, e.message) from e
        s.commit()
        job_id = job.id
    params = {"count": body.count}
    background_tasks.add_task(_execute_remix, job_id, uid, "similar_question", item_id, params)
    return RemixJobDTO(
        job_id=job_id, status="running", governance_group_id=None, message=None
    )


@router.post(
    "/question-bank/{item_id}/remix-explainer-paper", response_model=RemixJobDTO
)
def remix_explainer_paper(
    item_id: str,
    body: dict[str, Any],
    background_tasks: BackgroundTasks,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> RemixJobDTO:
    if "count" in body:
        raise HTTPException(400, "题数由考点个数决定，不能手改")
    req = RemixExplainerRequest.model_validate(body)
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user = get_or_ensure_user(s, uid)
        try:
            validate_explainer_paper(s, user, item_id)
        except RemixError as e:
            raise HTTPException(e.status_code, e.message) from e
        if fail_if_running(s, item_id):
            raise HTTPException(409, MSG_BUSY)
        try:
            job = create_running_job(s, source_item_id=item_id, remix_kind="explainer_paper")
        except RemixBusy as e:
            raise HTTPException(409, e.message) from e
        s.commit()
        job_id = job.id
    params = {"difficulty": req.difficulty, "include_figures": req.include_figures}
    background_tasks.add_task(
        _execute_remix, job_id, uid, "explainer_paper", item_id, params
    )
    return RemixJobDTO(
        job_id=job_id, status="running", governance_group_id=None, message=None
    )


@router.post("/question-bank/{item_id}/remix-practice", response_model=RemixJobDTO)
def remix_practice(
    item_id: str,
    body: RemixPracticeRequest,
    background_tasks: BackgroundTasks,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> RemixJobDTO:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    with sync_session() as s:
        user = get_or_ensure_user(s, uid)
        try:
            validate_practice(s, user, item_id, body.count)
        except RemixError as e:
            raise HTTPException(e.status_code, e.message) from e
        if fail_if_running(s, item_id):
            raise HTTPException(409, MSG_BUSY)
        try:
            job = create_running_job(s, source_item_id=item_id, remix_kind="knowledge_practice")
        except RemixBusy as e:
            raise HTTPException(409, e.message) from e
        s.commit()
        job_id = job.id
    params = {
        "count": body.count,
        "difficulty": body.difficulty,
        "include_figures": body.include_figures,
    }
    background_tasks.add_task(
        _execute_remix, job_id, uid, "knowledge_practice", item_id, params
    )
    return RemixJobDTO(
        job_id=job_id, status="running", governance_group_id=None, message=None
    )


def _assert_bank_kp_context(
    s: Any, *, user: AppUser, item_id: str
) -> tuple[QuestionAsset, str | None]:
    item = load_approved_bank_item(s, user=user, item_id=item_id)
    if item is None or item.kind != KIND_STRUCTURED or not item.question_asset_id:
        raise HTTPException(404, "未在可用区")
    qa = s.get(QuestionAsset, item.question_asset_id)
    if qa is None:
        raise HTTPException(404, "未在可用区")
    if (user.role or "") not in ("admin", "researcher"):
        o = qa.owner_user_id
        if o and str(o) not in (str(user.id), str(DEFAULT_USER_ID)):
            raise HTTPException(403, "forbidden")
    dto = bank_item_dto_for_approved_item(s, user=user, item_id=item_id)
    subject = (dto.subject_label if dto else None) or None
    return qa, subject


@router.post("/question-bank/{item_id}/knowledge-point", response_model=BankItemDTO)
def post_question_knowledge_point(
    item_id: str,
    body: BankKnowledgePointBody,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> BankItemDTO:
    uid = (x_user_id or "").strip() or DEFAULT_USER_ID
    generated_name: str | None = None
    stem: str = ""
    options: list | None = None
    subject: str | None = None

    if body.generate:
        with sync_session() as s:
            user = get_or_ensure_user(s, uid)
            qa, subject = _assert_bank_kp_context(s, user=user, item_id=item_id)
            stem = qa.stem or ""
            options = qa.options_json
        try:
            generated_name = bank_kp_assign.default_generate_kp_name(
                stem=stem, options=options, subject=subject
            )
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        with sync_session() as s:
            user = get_or_ensure_user(s, uid)
            qa, subject = _assert_bank_kp_context(s, user=user, item_id=item_id)
            try:
                assign_named_knowledge_point(
                    s,
                    qa=qa,
                    name=generated_name,
                    subject=subject,
                    actor_user_id=uid,
                    link_raw_key="generated",
                )
            except ValueError as e:
                raise HTTPException(400, str(e)) from e
            s.commit()
            out = bank_item_dto_for_approved_item(s, user=user, item_id=item_id)
            if out is None:
                raise HTTPException(404, "未在可用区")
            return out

    with sync_session() as s:
        user = get_or_ensure_user(s, uid)
        qa, subject = _assert_bank_kp_context(s, user=user, item_id=item_id)
        try:
            assign_named_knowledge_point(
                s,
                qa=qa,
                name=body.name or "",
                subject=subject,
                actor_user_id=uid,
                link_raw_key="manual",
            )
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        s.commit()
        out = bank_item_dto_for_approved_item(s, user=user, item_id=item_id)
        if out is None:
            raise HTTPException(404, "未在可用区")
        return out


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
