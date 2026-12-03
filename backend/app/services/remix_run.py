from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AppUser, ExamPaper, GovernanceGroup, GovernanceItem, QuestionAsset
from app.models.schemas import PracticeQuestion, PracticeSet
from app.services.governance_kinds import KIND_KNOWLEDGE, KIND_PRACTICE_Q, KIND_STRUCTURED
from app.services.paper_ai import generate_practice_set
from app.services.question_bank_query import _paper_subject_grade, load_approved_bank_item
from app.services.remix_knowledge import knowledge_items_in_order
from app.services.remix_persist import persist_practice_set
from app.services.remix_text import content_fingerprint, extract_approach_text, stem_too_similar

_FIGURE_MARKERS = ("如图", "如下图", "右图")

_MSG_NOT_APPROVED = "只能复刻已审核的内容"
_MSG_WRONG_KIND = "请从对应的题目或说明发起"
_MSG_NEED_KP = "请先补考点再复刻"
_MSG_NEED_APPROACH = "请先把解析补成思路、解答、相关知识点"
_MSG_MULTI_KP_PRACTICE = "这份卷包含多个考点，请从考点说明整卷重出"
_MSG_TOO_SIMILAR = "与来源题过于接近，未入库"
_MSG_GEN_FAILED = "生成失败，未入库"


class RemixError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class RemixJobFailed(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def load_approved_item(session: Session, user: AppUser, item_id: str) -> GovernanceItem:
    item = load_approved_bank_item(session, user=user, item_id=item_id)
    if item is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)
    return item


def assert_kind(item: GovernanceItem, expected: str) -> None:
    if item.kind != expected:
        raise RemixError(_MSG_WRONG_KIND, 409)


def source_stems_for_kp(session: Session, paper_id: str, kp_key: str) -> list[str]:
    key = (kp_key or "").strip()
    if not key:
        return []
    stems: list[str] = []
    for qa in session.scalars(select(QuestionAsset).where(QuestionAsset.paper_id == paper_id)):
        keys = qa.knowledge_point_keys_json or []
        if key in keys:
            stems.append(qa.stem or "")
    return stems


def _kp_name_and_summary(paper: ExamPaper, kp_key: str) -> tuple[str, str]:
    raw = paper.knowledge_analysis_json or {}
    for kp in raw.get("knowledge_points") or []:
        if isinstance(kp, dict) and (kp.get("key") or "").strip() == kp_key:
            return (kp.get("name") or kp_key, kp.get("summary") or "")
    return kp_key, ""


def _qa_wants_figures(qa: QuestionAsset) -> bool:
    text = (qa.stem or "") + "".join(qa.options_json or [])
    return any(m in text for m in _FIGURE_MARKERS)


def _grade_range(paper: ExamPaper, group: GovernanceGroup | None, qa: QuestionAsset | None) -> str:
    _, grade = _paper_subject_grade(paper, group)
    if qa and (qa.grade_label or "").strip():
        return qa.grade_label.strip()
    return grade or "初二"


def _reject_if_too_similar(
    *,
    stem: str,
    options: list[str] | None,
    source_stem: str,
    source_fp: str,
    peer_stems: list[str],
) -> None:
    fp = content_fingerprint(stem, options)
    if source_fp and fp == source_fp:
        raise RemixJobFailed(_MSG_TOO_SIMILAR)
    if stem_too_similar(stem, source_stem):
        raise RemixJobFailed(_MSG_TOO_SIMILAR)
    for prev in peer_stems:
        if stem_too_similar(stem, prev):
            raise RemixJobFailed(_MSG_TOO_SIMILAR)


def _display_title(subject: str, kp_name: str) -> str:
    return f"{subject} · {kp_name} · 复刻练习"


def validate_similar(session: Session, user: AppUser, item_id: str, count: int) -> None:
    if count < 1 or count > 10:
        raise RemixError(_MSG_GEN_FAILED, 400)
    item = load_approved_item(session, user, item_id)
    assert_kind(item, KIND_STRUCTURED)
    qa = session.get(QuestionAsset, item.question_asset_id) if item.question_asset_id else None
    if qa is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)
    keys = [k for k in (qa.knowledge_point_keys_json or []) if (k or "").strip()]
    if not keys:
        raise RemixError(_MSG_NEED_KP, 400)
    approach = extract_approach_text(qa.explanation)
    if not approach:
        raise RemixError(_MSG_NEED_APPROACH, 400)


def run_similar(session: Session, user: AppUser, item_id: str, count: int) -> str:
    validate_similar(session, user, item_id, count)
    item = load_approved_item(session, user, item_id)
    assert_kind(item, KIND_STRUCTURED)
    qa = session.get(QuestionAsset, item.question_asset_id) if item.question_asset_id else None
    if qa is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)
    keys = [k for k in (qa.knowledge_point_keys_json or []) if (k or "").strip()]
    if not keys:
        raise RemixError(_MSG_NEED_KP, 400)
    approach = extract_approach_text(qa.explanation)
    if not approach:
        raise RemixError(_MSG_NEED_APPROACH, 400)
    group = session.get(GovernanceGroup, item.group_id)
    paper = session.get(ExamPaper, group.paper_id) if group else None
    if paper is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)
    subject, _ = _paper_subject_grade(paper, group)
    subject = (qa.subject_label or subject or "数学").strip()
    grade_range = _grade_range(paper, group, qa)
    kp_key = keys[0]
    kp_name, kp_summary = _kp_name_and_summary(paper, kp_key)
    include_figures = _qa_wants_figures(qa)
    qtype = (qa.qtype or "").strip()
    extra = (
        f"【复刻锁】考法必须是：{approach}。"
        "禁止照抄原题，必须更换情景与数字。"
        f"题型必须保持为：{qtype}。"
    )
    practice = generate_practice_set(
        kp_name,
        kp_summary,
        subject,
        grade_range,
        n=count,
        include_figures=include_figures,
        difficulty=(qa.difficulty or "medium"),
        allowed_qtypes=[qtype] if qtype else None,
        extra_instructions=extra,
    )
    if len(practice.questions) != count:
        raise RemixJobFailed(_MSG_GEN_FAILED)
    peer: list[str] = []
    source_fp = qa.content_fingerprint or content_fingerprint(qa.stem, qa.options_json)
    for q in practice.questions:
        _reject_if_too_similar(
            stem=q.stem,
            options=q.options,
            source_stem=qa.stem,
            source_fp=source_fp,
            peer_stems=peer,
        )
        peer.append(q.stem)
    out = PracticeSet(
        knowledge_point_key=kp_key,
        knowledge_point_name=kp_name,
        questions=[
            PracticeQuestion(
                order_index=i,
                qtype=q.qtype,
                stem=q.stem,
                options=q.options,
                answer_outline=q.answer_outline,
                figure_kind=q.figure_kind,
                figure_spec=q.figure_spec,
                source_question_order=q.source_question_order,
                use_paper_figure=q.use_paper_figure,
                paper_image_ref=q.paper_image_ref,
            )
            for i, q in enumerate(practice.questions, start=1)
        ],
    )
    return persist_practice_set(
        session,
        paper=paper,
        practice=out,
        knowledge_point_key=kp_key,
        snapshot={
            "remix_kind": "similar_question",
            "source_item_id": item_id,
            "source_kind": KIND_STRUCTURED,
            "approach_text": approach,
            "knowledge_point_keys": [kp_key],
            "count": count,
            "difficulty": (qa.difficulty or "medium"),
            "qtype": qtype,
            "include_figures": include_figures,
            "subject_label": subject,
            "grade_label": grade_range,
        },
        display_title=_display_title(subject, kp_name),
    )


def validate_explainer_paper(session: Session, user: AppUser, item_id: str) -> None:
    item = load_approved_item(session, user, item_id)
    assert_kind(item, KIND_KNOWLEDGE)
    group = session.get(GovernanceGroup, item.group_id)
    paper = session.get(ExamPaper, group.paper_id) if group else None
    if paper is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)
    kps = knowledge_items_in_order(paper)
    if not kps:
        raise RemixError(_MSG_NEED_KP, 400)


def run_explainer_paper(
    session: Session,
    user: AppUser,
    item_id: str,
    difficulty: str,
    include_figures: bool,
) -> str:
    validate_explainer_paper(session, user, item_id)
    item = load_approved_item(session, user, item_id)
    assert_kind(item, KIND_KNOWLEDGE)
    group = session.get(GovernanceGroup, item.group_id)
    paper = session.get(ExamPaper, group.paper_id) if group else None
    if paper is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)
    kps = knowledge_items_in_order(paper)
    if not kps:
        raise RemixError(_MSG_NEED_KP, 400)
    subject, _ = _paper_subject_grade(paper, group)
    subject = (subject or "数学").strip()
    grade_range = _grade_range(paper, group, None)
    merged: list[PracticeQuestion] = []
    kp_keys: list[str] = []
    accepted_stems: list[str] = []
    extra_line = "本题必须只考该考点，题面不得照抄原卷。"
    for kp in kps:
        key = (kp.key or "").strip()
        if not key:
            continue
        kp_keys.append(key)
        one = generate_practice_set(
            kp.name,
            kp.summary,
            subject,
            grade_range,
            n=1,
            include_figures=include_figures,
            difficulty=difficulty,
            extra_instructions=extra_line,
        )
        if len(one.questions) != 1:
            raise RemixJobFailed(_MSG_GEN_FAILED)
        q = one.questions[0]
        refs = source_stems_for_kp(session, paper.id, key)
        for ref in refs:
            if stem_too_similar(q.stem, ref):
                raise RemixJobFailed(_MSG_TOO_SIMILAR)
        for prev in accepted_stems:
            if stem_too_similar(q.stem, prev):
                raise RemixJobFailed(_MSG_TOO_SIMILAR)
        accepted_stems.append(q.stem)
        merged.append(
            PracticeQuestion(
                order_index=len(merged) + 1,
                qtype=q.qtype,
                stem=q.stem,
                options=q.options,
                answer_outline=q.answer_outline,
                figure_kind=q.figure_kind,
                figure_spec=q.figure_spec,
            )
        )
    n = len(kp_keys)
    if len(merged) != n:
        raise RemixJobFailed(_MSG_GEN_FAILED)
    theme = (paper.knowledge_analysis_json or {}).get("theme_title") or "整卷练习"
    practice = PracticeSet(
        knowledge_point_key=kp_keys[0] if kp_keys else "multi",
        knowledge_point_name=str(theme),
        questions=merged,
    )
    return persist_practice_set(
        session,
        paper=paper,
        practice=practice,
        knowledge_point_key=None,
        snapshot={
            "remix_kind": "explainer_paper",
            "source_item_id": item_id,
            "source_kind": KIND_KNOWLEDGE,
            "approach_text": "",
            "knowledge_point_keys": kp_keys,
            "count": n,
            "difficulty": difficulty,
            "qtype": "",
            "include_figures": include_figures,
            "subject_label": subject,
            "grade_label": grade_range,
        },
        display_title=f"{subject} · {theme} · 复刻练习",
    )


def validate_practice(
    session: Session, user: AppUser, item_id: str, count: int
) -> None:
    if count < 1 or count > 10:
        raise RemixError(_MSG_GEN_FAILED, 400)
    item = load_approved_item(session, user, item_id)
    assert_kind(item, KIND_PRACTICE_Q)
    group = session.get(GovernanceGroup, item.group_id)
    if group is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)
    kp_key = (group.knowledge_point_key or "").strip()
    if not kp_key:
        raise RemixError(_MSG_MULTI_KP_PRACTICE, 409)
    paper = session.get(ExamPaper, group.paper_id)
    if paper is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)


def run_practice(
    session: Session,
    user: AppUser,
    item_id: str,
    count: int,
    difficulty: str,
    include_figures: bool,
) -> str:
    validate_practice(session, user, item_id, count)
    item = load_approved_item(session, user, item_id)
    assert_kind(item, KIND_PRACTICE_Q)
    group = session.get(GovernanceGroup, item.group_id)
    if group is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)
    kp_key = (group.knowledge_point_key or "").strip()
    if not kp_key:
        raise RemixError(_MSG_MULTI_KP_PRACTICE, 409)
    paper = session.get(ExamPaper, group.paper_id)
    if paper is None:
        raise RemixError(_MSG_NOT_APPROVED, 409)
    subject, _ = _paper_subject_grade(paper, group)
    subject = (subject or "数学").strip()
    grade_range = _grade_range(paper, group, None)
    kp_name, kp_summary = _kp_name_and_summary(paper, kp_key)
    practice = generate_practice_set(
        kp_name,
        kp_summary,
        subject,
        grade_range,
        n=count,
        include_figures=include_figures,
        difficulty=difficulty,
        extra_instructions="题面不得照抄原卷，须换情景与数字。",
    )
    if len(practice.questions) != count:
        raise RemixJobFailed(_MSG_GEN_FAILED)
    refs = source_stems_for_kp(session, paper.id, kp_key)
    peer: list[str] = []
    for q in practice.questions:
        for ref in refs:
            if stem_too_similar(q.stem, ref):
                raise RemixJobFailed(_MSG_TOO_SIMILAR)
        for prev in peer:
            if stem_too_similar(q.stem, prev):
                raise RemixJobFailed(_MSG_TOO_SIMILAR)
        peer.append(q.stem)
    out = PracticeSet(
        knowledge_point_key=kp_key,
        knowledge_point_name=kp_name,
        questions=[
            PracticeQuestion(
                order_index=i,
                qtype=q.qtype,
                stem=q.stem,
                options=q.options,
                answer_outline=q.answer_outline,
                figure_kind=q.figure_kind,
                figure_spec=q.figure_spec,
            )
            for i, q in enumerate(practice.questions, start=1)
        ],
    )
    return persist_practice_set(
        session,
        paper=paper,
        practice=out,
        knowledge_point_key=kp_key,
        snapshot={
            "remix_kind": "knowledge_practice",
            "source_item_id": item_id,
            "source_kind": KIND_PRACTICE_Q,
            "approach_text": "",
            "knowledge_point_keys": [kp_key],
            "count": count,
            "difficulty": difficulty,
            "qtype": "",
            "include_figures": include_figures,
            "subject_label": subject,
            "grade_label": grade_range,
        },
        display_title=_display_title(subject, kp_name),
    )