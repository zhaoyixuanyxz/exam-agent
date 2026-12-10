"""V2.3：题库列表、详情与更新。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import (
    AppUser,
    Artifact,
    ExamPaper,
    GovernanceGroup,
    GovernanceItem,
    KnowledgePointCanonical,
    QuestionAsset,
    QuestionKnowledgeLink,
    RemixJob,
)
from app.db.v23_ids import DEFAULT_USER_ID
from app.models.schemas import BankItemDTO, BankLatestRemixDTO, QuestionAssetDTO
from app.services.alignment_save import ALLOWED_SUBJECTS
from app.services.artifact_url import artifact_download_url
from app.services.governance_kinds import KIND_STRUCTURED, SOURCE_CHAT, STATUS_APPROVED
from app.services.remix_knowledge import ordered_knowledge_point_keys
from app.services.remix_text import extract_approach_text


def _dt_iso(t: datetime | None) -> str | None:
    if t is None:
        return None
    if hasattr(t, "isoformat"):
        return t.isoformat()
    return str(t)


def load_kp_ids_for_assets(session: Session, asset_ids: list[str]) -> dict[str, list[str]]:
    if not asset_ids:
        return {}
    r = session.execute(
        select(
            QuestionKnowledgeLink.question_asset_id,
            QuestionKnowledgeLink.knowledge_point_id,
        ).where(QuestionKnowledgeLink.question_asset_id.in_(asset_ids))
    )
    out: dict[str, list[str]] = {i: [] for i in asset_ids}
    for aid, kpid in r.all():
        out.setdefault(str(aid), []).append(str(kpid))
    return out


def question_asset_to_dto(session: Session, row: QuestionAsset) -> QuestionAssetDTO:
    kp_map = load_kp_ids_for_assets(session, [str(row.id)])
    kp_ids = kp_map.get(str(row.id), [])
    return QuestionAssetDTO(
        id=row.id,
        business_id=row.business_id or row.id,
        paper_id=row.paper_id,
        conversation_id=row.conversation_id,
        structured_version=int(row.structured_version or 0),
        question_order=int(row.question_order),
        section_title=row.section_title or "",
        qtype=row.qtype or "",
        stem=row.stem or "",
        options=list(row.options_json or []),
        knowledge_point_keys=list(row.knowledge_point_keys_json or []),
        knowledge_point_ids=kp_ids,
        alignment_snapshot=row.alignment_snapshot_json,
        content_fingerprint=row.content_fingerprint or "",
        answer=row.answer,
        explanation=row.explanation,
        difficulty=row.difficulty,
        textbook_version=row.textbook_version,
        chapter_path=row.chapter_path,
        grade_label=row.grade_label,
        subject_label=row.subject_label,
        source_paper_name=row.source_paper_name,
        quality_status=row.quality_status or "pending",
        review_status=row.review_status or "pending_review",
        created_at=_dt_iso(row.created_at),
        updated_at=_dt_iso(row.updated_at),
    )


def _scope_filter(user: AppUser) -> Any:
    if (user.role or "") == "admin":
        return None
    return or_(
        QuestionAsset.owner_user_id == str(user.id),
        QuestionAsset.owner_user_id == DEFAULT_USER_ID,
        QuestionAsset.owner_user_id.is_(None),
        QuestionAsset.visibility == "public",
    )


def _build_list_stmt(
    user: AppUser,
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
    sort: str = "created_desc",
) -> Any:
    stmt = select(QuestionAsset)
    sf = _scope_filter(user)
    if sf is not None:
        stmt = stmt.where(sf)
    if conversation_id:
        stmt = stmt.where(QuestionAsset.conversation_id == conversation_id)
    if q and str(q).strip():
        t = f"%{str(q).strip()}%"
        stmt = stmt.where(
            (QuestionAsset.stem.ilike(t)) | (QuestionAsset.stem.like(t))  # type: ignore[operator]
        )
    # 题库对外只暴露数理化生；未指定科目时也锁在这四门内。
    subj = str(subject).strip() if subject else ""
    if subj:
        if subj not in ALLOWED_SUBJECTS:
            stmt = stmt.where(QuestionAsset.id == "__no_such_subject__")
        else:
            stmt = stmt.where(QuestionAsset.subject_label == subj)
    else:
        stmt = stmt.where(QuestionAsset.subject_label.in_(ALLOWED_SUBJECTS))
    if grade and str(grade).strip():
        g = f"%{str(grade).strip()}%"
        stmt = stmt.where(
            (QuestionAsset.grade_label.ilike(g)) | (QuestionAsset.grade_label.like(g))  # type: ignore[operator]
        )
    if qtype and str(qtype).strip():
        stmt = stmt.where(QuestionAsset.qtype == str(qtype).strip())
    if quality and str(quality).strip():
        stmt = stmt.where(QuestionAsset.quality_status == str(quality).strip())
    if review and str(review).strip():
        stmt = stmt.where(QuestionAsset.review_status == str(review).strip())
    if chapter and str(chapter).strip():
        c = f"%{str(chapter).strip()}%"
        stmt = stmt.where(
            (QuestionAsset.chapter_path.ilike(c)) | (QuestionAsset.chapter_path.like(c))  # type: ignore[operator]
        )
    if source and str(source).strip():
        c = f"%{str(source).strip()}%"
        stmt = stmt.where(
            (QuestionAsset.source_paper_name.ilike(c))  # type: ignore[operator]
            | (QuestionAsset.source_paper_name.like(c))  # type: ignore[operator]
        )
    if knowledge_point_id and str(knowledge_point_id).strip():
        kid = str(knowledge_point_id).strip()
        sub = select(QuestionKnowledgeLink.question_asset_id).where(
            QuestionKnowledgeLink.knowledge_point_id == kid
        )
        stmt = stmt.where(QuestionAsset.id.in_(sub))

    if sort == "created_asc":
        stmt = stmt.order_by(QuestionAsset.created_at.asc().nulls_last(), QuestionAsset.id.asc())
    elif sort == "updated_desc":
        stmt = stmt.order_by(QuestionAsset.updated_at.desc().nulls_last(), QuestionAsset.id.desc())
    else:
        stmt = stmt.order_by(QuestionAsset.created_at.desc().nulls_last(), QuestionAsset.id.desc())
    return stmt


def list_questions(
    session: Session,
    *,
    user: AppUser,
    page: int = 1,
    page_size: int = 20,
    **filters: Any,
) -> tuple[list[QuestionAsset], int]:
    page = max(1, int(page or 1))
    page_size = min(100, max(1, int(page_size or 20)))
    stmt = _build_list_stmt(
        user,
        q=filters.get("q"),
        subject=filters.get("subject"),
        grade=filters.get("grade"),
        qtype=filters.get("qtype"),
        knowledge_point_id=filters.get("knowledge_point_id"),
        chapter=filters.get("chapter"),
        source=filters.get("source"),
        quality=filters.get("quality"),
        review=filters.get("review"),
        conversation_id=filters.get("conversation_id"),
        sort=filters.get("sort") or "created_desc",
    )
    all_rows = list(session.execute(stmt).scalars().all())
    total = len(all_rows)
    start = (page - 1) * page_size
    return all_rows[start : start + page_size], total


def _paper_subject_grade(
    paper: ExamPaper | None,
    group: GovernanceGroup | None = None,
) -> tuple[str | None, str | None]:
    subj: str | None = None
    grade: str | None = None
    if paper is not None and paper.alignment_json:
        aj = paper.alignment_json
        subj = (aj.get("subject") or "").strip() or None
        gmin = (aj.get("grade_min") or "").strip()
        gmax = (aj.get("grade_max") or "").strip()
        if gmin and gmax and gmin != gmax:
            grade = f"{gmin}-{gmax}"
        else:
            grade = gmin or gmax or None
    if not subj and group is not None:
        snap = group.config_snapshot_json or {}
        subj = (snap.get("subject") or "").strip() or None
    return subj, grade


def _siblings_by_group(session: Session, group_ids: list[str]) -> dict[str, list[str]]:
    if not group_ids:
        return {}
    rows = session.execute(
        select(GovernanceItem.group_id, GovernanceItem.id).where(
            GovernanceItem.group_id.in_(group_ids),
            GovernanceItem.status == STATUS_APPROVED,
        )
    ).all()
    out: dict[str, list[str]] = {}
    for gid, iid in rows:
        out.setdefault(str(gid), []).append(str(iid))
    return out


def _latest_remix_for_item(session: Session, item_id: str) -> BankLatestRemixDTO | None:
    row = session.scalar(
        select(RemixJob)
        .where(RemixJob.source_item_id == item_id, RemixJob.status == "succeeded")
        .order_by(RemixJob.updated_at.desc())
    )
    if row is None or not isinstance(row.result_json, dict):
        return None
    data = dict(row.result_json)
    data["job_id"] = row.id
    data["remix_kind"] = data.get("remix_kind") or row.remix_kind
    return BankLatestRemixDTO.model_validate(data)


def _artifact_download(session: Session, artifact_id: str | None) -> str:
    if not artifact_id:
        return ""
    art = session.get(Artifact, artifact_id)
    if art is None or not art.path:
        return ""
    return artifact_download_url(art.path)


def _bank_item_dto(
    session: Session,
    item: GovernanceItem,
    *,
    siblings: list[str],
    paper: ExamPaper | None,
    qa: QuestionAsset | None,
    artifact: Artifact | None,
    group: GovernanceGroup | None = None,
) -> BankItemDTO:
    subj, grade = _paper_subject_grade(paper, group)
    if qa is not None:
        subj = qa.subject_label or subj
        grade = qa.grade_label or grade
    stem = ""
    title = ""
    qtype = ""
    source_name = None
    if qa is not None:
        stem = qa.stem or ""
        qtype = qa.qtype or ""
        source_name = qa.source_paper_name
    elif artifact is not None:
        title = (artifact.display_name or "").strip()
        stem = title or ((paper.display_name or "") if paper else "")
    preview = (item.preview_text or "").strip()
    if not stem and preview:
        stem = preview[:200]
    q_keys = (
        [str(k).strip() for k in (qa.knowledge_point_keys_json or []) if str(k).strip()]
        if qa is not None
        else []
    )
    q_name = None
    if qa is not None:
        lid = session.scalar(
            select(QuestionKnowledgeLink.knowledge_point_id).where(
                QuestionKnowledgeLink.question_asset_id == qa.id
            )
        )
        if lid:
            kpc = session.get(KnowledgePointCanonical, lid)
            if kpc is not None:
                q_name = (kpc.name or "").strip() or (kpc.standard_key or "").strip() or None
        if not q_name and q_keys:
            q_name = q_keys[0]
    has_approach = bool(qa is not None and extract_approach_text(qa.explanation))
    return BankItemDTO(
        id=item.id,
        kind=item.kind,
        group_id=item.group_id,
        stem=stem,
        title=title,
        subject_label=subj,
        grade_label=grade,
        source_paper_name=source_name or ((paper.display_name or "") if paper else None),
        qtype=qtype,
        review_status=STATUS_APPROVED,
        preview_text=preview,
        download_url=_artifact_download(session, item.artifact_id),
        sibling_ids=[x for x in siblings if x != item.id],
        question_asset_id=item.question_asset_id,
        created_at=_dt_iso(item.created_at),
        group_knowledge_point_key=(group.knowledge_point_key if group else None),
        paper_knowledge_point_keys=ordered_knowledge_point_keys(paper) if paper else [],
        question_knowledge_point_keys=q_keys,
        question_knowledge_point_name=q_name,
        has_similar_approach=has_approach,
        latest_remix=_latest_remix_for_item(session, item.id),
    )


def _structured_matches_filters(
    qa: QuestionAsset,
    *,
    q: str | None,
    subject: str | None,
    grade: str | None,
    qtype: str | None,
    quality: str | None,
    chapter: str | None,
    source: str | None,
    knowledge_point_id: str | None,
    conversation_id: str | None,
) -> bool:
    if conversation_id and qa.conversation_id != conversation_id:
        return False
    if q and str(q).strip():
        t = str(q).strip().lower()
        if t not in (qa.stem or "").lower():
            return False
    subj = str(subject).strip() if subject else ""
    if subj:
        if subj not in ALLOWED_SUBJECTS or qa.subject_label != subj:
            return False
    else:
        if (qa.subject_label or "") not in ALLOWED_SUBJECTS:
            return False
    if grade and str(grade).strip():
        g = str(grade).strip().lower()
        gl = (qa.grade_label or "").lower()
        if g not in gl:
            return False
    if qtype and str(qtype).strip() and qa.qtype != str(qtype).strip():
        return False
    if quality and str(quality).strip() and qa.quality_status != str(quality).strip():
        return False
    if chapter and str(chapter).strip():
        c = str(chapter).strip().lower()
        cp = (qa.chapter_path or "").lower()
        if c not in cp:
            return False
    if source and str(source).strip():
        c = str(source).strip().lower()
        sp = (qa.source_paper_name or "").lower()
        if c not in sp:
            return False
    return True


def list_bank_items(
    session: Session,
    *,
    user: AppUser,
    kind: str = KIND_STRUCTURED,
    page: int = 1,
    page_size: int = 20,
    **filters: Any,
) -> tuple[list[BankItemDTO], int]:
    page = max(1, int(page or 1))
    page_size = min(100, max(1, int(page_size or 20)))
    sort = filters.get("sort") or "created_desc"

    items = list(
        session.scalars(
            select(GovernanceItem).where(
                GovernanceItem.kind == kind,
                GovernanceItem.status == STATUS_APPROVED,
            )
        ).all()
    )
    if not items:
        return [], 0

    group_ids = list({i.group_id for i in items})
    sibling_map = _siblings_by_group(session, group_ids)
    dtos: list[BankItemDTO] = []

    if kind == KIND_STRUCTURED:
        asset_ids = [i.question_asset_id for i in items if i.question_asset_id]
        assets = {
            str(a.id): a
            for a in session.scalars(
                select(QuestionAsset).where(QuestionAsset.id.in_(asset_ids))
            ).all()
        }
        sf = _scope_filter(user)
        for item in items:
            qa = assets.get(str(item.question_asset_id or ""))
            if qa is None:
                continue
            if sf is not None:
                scoped = session.scalar(
                    select(QuestionAsset.id).where(QuestionAsset.id == qa.id, sf).limit(1)
                )
                if scoped is None:
                    continue
            if not _structured_matches_filters(
                qa,
                q=filters.get("q"),
                subject=filters.get("subject"),
                grade=filters.get("grade"),
                qtype=filters.get("qtype"),
                quality=filters.get("quality"),
                chapter=filters.get("chapter"),
                source=filters.get("source"),
                knowledge_point_id=filters.get("knowledge_point_id"),
                conversation_id=filters.get("conversation_id"),
            ):
                continue
            if filters.get("knowledge_point_id") and str(filters.get("knowledge_point_id")).strip():
                kid = str(filters["knowledge_point_id"]).strip()
                links = load_kp_ids_for_assets(session, [str(qa.id)])
                if kid not in links.get(str(qa.id), []):
                    continue
            group = session.get(GovernanceGroup, item.group_id)
            paper = session.get(ExamPaper, group.paper_id) if group else None
            dtos.append(
                _bank_item_dto(
                    session,
                    item,
                    siblings=sibling_map.get(item.group_id, []),
                    paper=paper,
                    qa=qa,
                    artifact=None,
                    group=group,
                )
            )
    else:
        for item in items:
            group = session.get(GovernanceGroup, item.group_id)
            if group is None:
                continue
            if (group.source or "").strip() != SOURCE_CHAT and (user.role or "") != "admin":
                continue
            paper = session.get(ExamPaper, group.paper_id)
            conv = str(filters.get("conversation_id") or "").strip()
            if conv and (paper is None or paper.conversation_id != conv):
                continue
            subj, _grade = _paper_subject_grade(paper, group)
            subj_filter = str(filters.get("subject") or "").strip()
            if subj_filter:
                if subj_filter not in ALLOWED_SUBJECTS or subj != subj_filter:
                    continue
            elif (subj or "") not in ALLOWED_SUBJECTS:
                continue
            artifact = session.get(Artifact, item.artifact_id) if item.artifact_id else None
            dtos.append(
                _bank_item_dto(
                    session,
                    item,
                    siblings=sibling_map.get(item.group_id, []),
                    paper=paper,
                    qa=None,
                    artifact=artifact,
                    group=group,
                )
            )

    reverse = sort != "created_asc"
    dtos.sort(key=lambda d: d.created_at or "", reverse=reverse)
    total = len(dtos)
    start = (page - 1) * page_size
    return dtos[start : start + page_size], total


def _asset_visible_to_user(user: AppUser, row: QuestionAsset) -> bool:
    if (user.role or "") == "admin":
        return True
    if (row.visibility or "own") == "public":
        return True
    owner = row.owner_user_id
    if not owner or str(owner) in (str(user.id), str(DEFAULT_USER_ID)):
        return True
    return False


def load_approved_bank_item(
    session: Session, *, user: AppUser, item_id: str
) -> GovernanceItem | None:
    item = session.get(GovernanceItem, item_id)
    if item is None or item.status != STATUS_APPROVED:
        return None
    if item.kind == KIND_STRUCTURED:
        if not item.question_asset_id:
            return None
        qa = session.get(QuestionAsset, item.question_asset_id)
        if qa is None or not _asset_visible_to_user(user, qa):
            return None
        return item
    group = session.get(GovernanceGroup, item.group_id)
    if group is None:
        return None
    if (group.source or "").strip() != SOURCE_CHAT and (user.role or "") != "admin":
        return None
    paper = session.get(ExamPaper, group.paper_id)
    subj, _ = _paper_subject_grade(paper, group)
    if (subj or "") not in ALLOWED_SUBJECTS:
        return None
    return item


def bank_item_dto_for_approved_item(
    session: Session, *, user: AppUser, item_id: str
) -> BankItemDTO | None:
    item = load_approved_bank_item(session, user=user, item_id=item_id)
    if item is None:
        return None
    group = session.get(GovernanceGroup, item.group_id)
    paper = session.get(ExamPaper, group.paper_id) if group else None
    sibling_map = _siblings_by_group(session, [item.group_id])
    siblings = sibling_map.get(item.group_id, [])
    qa: QuestionAsset | None = None
    artifact: Artifact | None = None
    if item.kind == KIND_STRUCTURED:
        if item.question_asset_id:
            qa = session.get(QuestionAsset, item.question_asset_id)
    elif item.artifact_id:
        artifact = session.get(Artifact, item.artifact_id)
    return _bank_item_dto(
        session,
        item,
        siblings=siblings,
        paper=paper,
        qa=qa,
        artifact=artifact,
        group=group,
    )
