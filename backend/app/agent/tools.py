"""LangChain tools — 内部使用同步 DB 会话。"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from langchain_core.tools import tool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Artifact, ExamPaper
from app.db.sync_session import sync_session
from app.models.schemas import (
    KnowledgeAnalysisResult,
    KnowledgePointItem,
    PracticeSet,
    StructuredPaper,
)
from app.services.anthology_ranges import refuse_if_anthology_parent_done
from app.services.export_markdown import build_knowledge_markdown
from app.services.knowledge_fill import (
    UNREADABLE_PAGE,
    KnowledgeFillFailed,
    KnowledgeFillTimeout,
    fill_missing_knowledge,
    is_connection_timeout,
    is_unreadable_page,
)
from app.services.knowledge_pdf import (
    KnowledgePdfTimeout,
    knowledge_pdf_blocks,
    render_knowledge_pdf,
    store_knowledge_pdf,
)
from app.services.layout_timeout import TIMEOUT_MESSAGE, user_text_for_layout_timeout
from app.services.llm_errors import humanize_known_llm_message, tool_error_user_text
from app.services.paper_ai import (
    analyze_knowledge,
    analyze_one_question,
    generate_practice_set,
    structure_paper_text,
)
from app.services.pdf_render import render_answer_pdf, render_practice_pdf
from app.services.practice_figure_diagnostics import (
    FigureEmbedRecord,
    write_figure_embed_records_json,
)
from app.services.practice_fill import (
    PracticeFillTimeout,
    fill_practice_pdfs,
    generate_one_for_tool,
)
from app.services.practice_formula_diagnostics import (
    FormulaRenderRecord,
    write_formula_render_records_json,
)
from app.services.practice_paper_figures import collect_order_index_to_image_paths
from app.services.governance_intake import record_chat_generation
from app.services.governance_kinds import KIND_KNOWLEDGE, KIND_PRACTICE_A, KIND_PRACTICE_Q
from app.services.storage import export_dir_for_conversation

_KNOWLEDGE_PDF_TIMEOUT_MARKERS = (
    "timeout",
    "timed out",
    "connection",
    "connecterror",
    "reset",
    "refused",
)


def _get_paper(session: Session, paper_id: str) -> ExamPaper | None:
    return session.get(ExamPaper, paper_id)


def _is_knowledge_pdf_timeout(exc: BaseException) -> bool:
    blob = f"{type(exc).__name__} {exc}".lower()
    return any(marker in blob for marker in _KNOWLEDGE_PDF_TIMEOUT_MARKERS)


def _unlink_partial_knowledge_pdf(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass


def _knowledge_pdf_already_stored(artifacts: list[Artifact] | None) -> bool:
    return any(
        a.kind == "knowledge_pdf" and bool(a.path) and Path(a.path).is_file()
        for a in (artifacts or [])
    )


def _generation_path_suffix(generation_id: str) -> str:
    return generation_id.replace("-", "")[:8]


def _add_knowledge_pdf_artifact(
    session: Session,
    paper: ExamPaper,
    pdf_path: Path,
    *,
    config_snapshot_json: dict | None = None,
) -> Artifact:
    art = Artifact(
        paper_id=paper.id,
        kind="knowledge_pdf",
        display_name="考点说明",
        path=pdf_path.as_posix(),
        source_tool="run_knowledge_analysis",
        config_snapshot_json=config_snapshot_json,
    )
    session.add(art)
    return art


def commit_knowledge_artifact(
    session: Session,
    *,
    paper: ExamPaper,
    pdf_path: Path,
    generation_id: str | None = None,
) -> str | None:
    """Knowledge PDF on disk → artifact + governance intake; missing file → no-op."""
    if not pdf_path.is_file():
        return None
    gid = (generation_id or "").strip() or str(uuid.uuid4())
    snap = {"generation_id": gid}
    art = _add_knowledge_pdf_artifact(session, paper, pdf_path, config_snapshot_json=snap)
    session.flush()
    record_chat_generation(
        session,
        paper=paper,
        generation_id=gid,
        artifacts=[art],
        intended_kinds=(KIND_KNOWLEDGE,),
        knowledge_point_key=None,
        snapshot=snap,
    )
    return gid


def commit_practice_artifacts(
    session: Session,
    *,
    paper: ExamPaper,
    knowledge_point_key: str | None,
    question_path: Path,
    answer_path: Path | None,
    output_mode: str,
    display_q: str,
    display_a: str,
    source_tool: str,
    snapshot: dict | None,
    generation_id: str | None = None,
    practice_payload: dict | None = None,
) -> str:
    """Persist practice PDF paths as artifacts and enqueue governance intake."""
    if not question_path.is_file():
        raise ValueError("question PDF missing")
    kp = (knowledge_point_key or "").strip() or None
    gid = (generation_id or "").strip() or str(uuid.uuid4())
    snap = dict(snapshot or {})
    snap["generation_id"] = gid
    om = (output_mode or "").strip() or "questions_and_answers"
    arts: list[Artifact] = []
    q_art = Artifact(
        paper_id=paper.id,
        kind="pdf_question",
        path=question_path.as_posix(),
        knowledge_point_key=kp,
        display_name=display_q,
        source_tool=source_tool,
        output_mode=om,
        config_snapshot_json=snap,
    )
    session.add(q_art)
    arts.append(q_art)
    if om == "questions_and_answers" and answer_path is not None and answer_path.is_file():
        a_art = Artifact(
            paper_id=paper.id,
            kind="pdf_answer",
            path=answer_path.as_posix(),
            knowledge_point_key=kp,
            display_name=display_a,
            source_tool=source_tool,
            output_mode=om,
            config_snapshot_json=snap,
        )
        session.add(a_art)
        arts.append(a_art)
    session.flush()
    record_chat_generation(
        session,
        paper=paper,
        generation_id=gid,
        artifacts=arts,
        intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A),
        knowledge_point_key=kp,
        snapshot=snap,
        practice_payload=practice_payload,
    )
    return gid


def _normalize_kp_query(raw: str) -> str:
    s = (raw or "").strip().strip('"').strip("'").strip("`")
    if "```" in s:
        s = s.replace("```json", "").replace("```", "").strip()
    return s.strip()


def _resolve_knowledge_point(
    ka: KnowledgeAnalysisResult, raw: str
) -> KnowledgePointItem | None:
    q = _normalize_kp_query(raw)
    if not q:
        return None
    for kp in ka.knowledge_points:
        if kp.key == q:
            return kp
    qn = q.lower().replace(" ", "_")
    for kp in ka.knowledge_points:
        if kp.key.lower() == qn:
            return kp
    for kp in ka.knowledge_points:
        if q == kp.name or q in kp.name or kp.name in q:
            return kp
    return None


def _parse_allowed_qtypes_from_json(question_types_json: str) -> list[str] | None:
    tj = (question_types_json or "").strip()
    if not tj or tj in ("[]", "null"):
        return None
    try:
        arr = json.loads(tj)
    except json.JSONDecodeError:
        return None
    if not isinstance(arr, list):
        return None
    allowed: list[str] = []
    for x in arr:
        s = str(x).strip()
        if s in ("单选", "多选", "填空", "简答", "判断"):
            allowed.append(s)
        elif s == "选择题":
            allowed.extend(["单选", "多选"])
    out = list(dict.fromkeys(allowed))
    return out or None


def _merge_practice_generation(
    paper: ExamPaper,
    *,
    question_count: int,
    use_original_figures: bool,
    include_figures: bool,
    difficulty: str,
    question_types_json: str,
    output_mode: str,
) -> tuple[int, bool, bool, str, list[str] | None, str]:
    """界面 last_practice_config_json 优先覆盖同名字段；否则用工具入参。"""
    raw_cfg = getattr(paper, "last_practice_config_json", None)
    cfg = dict(raw_cfg) if isinstance(raw_cfg, dict) else {}

    if "question_count" in cfg:
        try:
            n = max(1, min(60, int(cfg["question_count"])))
        except (TypeError, ValueError):
            n = max(1, min(60, int(question_count)))
    else:
        n = max(1, min(60, int(question_count)))

    uof = bool(cfg["use_original_figures"]) if "use_original_figures" in cfg else use_original_figures
    incf = bool(cfg["include_figures"]) if "include_figures" in cfg else include_figures

    diff = cfg.get("difficulty", difficulty) if "difficulty" in cfg else difficulty
    diff = str(diff).strip().lower()
    if diff in ("简单", "易"):
        diff = "easy"
    elif diff in ("困难", "难"):
        diff = "hard"
    elif diff in ("中等",):
        diff = "medium"
    if diff not in ("easy", "medium", "hard"):
        diff = "medium"

    om = cfg.get("output_mode", output_mode) if "output_mode" in cfg else output_mode
    om = str(om).strip().lower()
    if om in ("仅题目",):
        om = "questions_only"
    elif om in ("题目+答案",):
        om = "questions_and_answers"
    if om not in ("questions_only", "questions_and_answers"):
        om = "questions_and_answers"

    allowed: list[str] | None = None
    if "question_types" in cfg and isinstance(cfg["question_types"], list):
        allowed = []
        for x in cfg["question_types"]:
            s = str(x).strip()
            if s in ("单选", "多选", "填空", "简答", "判断"):
                allowed.append(s)
            elif s == "选择题":
                allowed.extend(["单选", "多选"])
        allowed = list(dict.fromkeys(allowed)) or None
    else:
        allowed = _parse_allowed_qtypes_from_json(question_types_json)

    return n, uof, incf, diff, allowed, om


def _artifact_file_present(paper: ExamPaper, kind: str, kp_key: str) -> bool:
    for a in paper.artifacts or []:
        if a.kind != kind:
            continue
        if (a.knowledge_point_key or "") != kp_key:
            continue
        if a.path and Path(a.path).is_file():
            return True
    return False


class _PracticeCall(NamedTuple):
    align: dict
    grade: str
    subject: str
    n: int
    use_original_figures: bool
    include_figures: bool
    diff: str
    allowed: list[str] | None
    om: str
    order_map: dict[int, list[str]]
    original_figure_hint: str | None


def _prepare_practice_call(
    paper: ExamPaper,
    *,
    question_count: int,
    use_original_figures: bool,
    include_figures: bool,
    difficulty: str,
    question_types_json: str,
    output_mode: str,
) -> _PracticeCall:
    align = paper.alignment_json or {}
    grade = f"{align.get('grade_min', '?')}—{align.get('grade_max', '?')}"
    subject = str(align.get("subject", "数学"))
    n, use_original_figures, include_figures, diff, allowed, om = _merge_practice_generation(
        paper,
        question_count=question_count,
        use_original_figures=use_original_figures,
        include_figures=include_figures,
        difficulty=difficulty,
        question_types_json=question_types_json,
        output_mode=output_mode,
    )
    order_map: dict[int, list[str]] = {}
    original_figure_hint: str | None = None
    if paper.parsed_json:
        sp = StructuredPaper.model_validate(paper.parsed_json)
        order_map = collect_order_index_to_image_paths(sp)
        if order_map:
            original_figure_hint = "\n".join(
                f"  第{k}题: " + "；".join(paths[:12])
                for k, paths in sorted(order_map.items())
            )
    return _PracticeCall(
        align=align,
        grade=grade,
        subject=subject,
        n=n,
        use_original_figures=use_original_figures,
        include_figures=include_figures,
        diff=diff,
        allowed=allowed,
        om=om,
        order_map=order_map,
        original_figure_hint=original_figure_hint,
    )


def _draft_is_connection_timeout(exc: BaseException) -> bool:
    blob = f"{type(exc).__name__} {exc}".lower()
    markers = ("timeout", "timed out", "connection", "connecterror", "reset", "refused")
    return any(marker in blob for marker in markers)


def _stored_pdf_question_keys(session: Session, paper_id: str) -> list[str]:
    rows = session.scalars(
        select(Artifact.knowledge_point_key).where(
            Artifact.paper_id == paper_id,
            Artifact.kind == "pdf_question",
        )
    ).all()
    keys: list[str] = []
    for raw in rows:
        if raw is None:
            continue
        key = str(raw)
        if not key.strip():
            continue
        keys.append(key)
    return keys


def store_drafted_practice(
    session: Session,
    paper: ExamPaper,
    kp: KnowledgePointItem,
    practice: PracticeSet,
    *,
    n: int,
    use_original_figures: bool,
    include_figures: bool,
    diff: str,
    allowed: list[str] | None,
    om: str,
    order_map: dict[int, list[str]],
    align: dict,
    subject: str,
    source_tool: str,
    config_extra: dict | None,
) -> str | None:
    """渲染练习 PDF 并写入 Artifact；成功返回 None，失败返回错误文案。"""
    out_dir = export_dir_for_conversation(paper.conversation_id)
    safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in kp.key)[:80]
    base_snap_pre: dict = {
        "question_count": n,
        "use_original_figures": use_original_figures,
        "include_figures": include_figures,
        "difficulty": diff,
        "question_types": allowed,
        "output_mode": om,
        "knowledge_point_key": kp.key,
        "knowledge_point_name": kp.name,
        "subject": subject,
        "grade_min": align.get("grade_min"),
        "grade_max": align.get("grade_max"),
    }
    if config_extra:
        base_snap_pre = {**base_snap_pre, **config_extra}
    gid = (base_snap_pre.get("generation_id") or "").strip() or str(uuid.uuid4())
    base_snap_pre["generation_id"] = gid
    gid8 = _generation_path_suffix(gid)
    q_path = out_dir / f"practice_{safe}_{gid8}.pdf"
    a_path = out_dir / f"practice_{safe}_{gid8}_answers.pdf"
    # Always rewrite both halves of a Q+A pair from the same PracticeSet so
    # a deleted answer (or question) cannot be paired with a leftover mismatch.
    skip_q = False
    skip_a = False
    title = f"{align.get('grade_min', '')} {subject} · {kp.name} · 分块练习"
    diag_practice: list[FigureEmbedRecord] = []
    diag_answers: list[FigureEmbedRecord] = []
    diag_form_practice: list[FormulaRenderRecord] = []
    diag_form_answers: list[FormulaRenderRecord] = []
    write_diag = bool(settings.practice_pdf_write_figure_diagnostics)
    write_formula_diag = bool(settings.practice_pdf_write_formula_diagnostics)
    try:
        if not skip_q:
            render_practice_pdf(
                practice,
                q_path,
                title=title,
                include_answers=False,
                include_figures=include_figures,
                use_original_figures=use_original_figures,
                order_index_to_paper_paths=order_map if use_original_figures else None,
                collect_figure_diagnostics=diag_practice if write_diag else None,
                collect_formula_diagnostics=diag_form_practice if write_formula_diag else None,
            )
        if om == "questions_and_answers" and not skip_a:
            render_answer_pdf(
                practice,
                a_path,
                title=title,
                include_figures=include_figures,
                use_original_figures=use_original_figures,
                order_index_to_paper_paths=order_map if use_original_figures else None,
                collect_figure_diagnostics=diag_answers if write_diag else None,
                collect_formula_diagnostics=diag_form_answers if write_formula_diag else None,
            )
        if write_diag:
            write_figure_embed_records_json(
                out_dir / f"practice_{safe}_figure_diag_practice.json",
                diag_practice,
            )
            if om == "questions_and_answers":
                write_figure_embed_records_json(
                    out_dir / f"practice_{safe}_figure_diag_answers.json",
                    diag_answers,
                )
        if write_formula_diag:
            write_formula_render_records_json(
                out_dir / f"practice_{safe}_formula_diag_practice.json",
                diag_form_practice,
            )
            if om == "questions_and_answers":
                write_formula_render_records_json(
                    out_dir / f"practice_{safe}_formula_diag_answers.json",
                    diag_form_answers,
                )
    except Exception as e:
        timeout = user_text_for_layout_timeout(e)
        if timeout:
            return timeout
        return f"PDF 渲染失败（检查楷体字体配置）：{e!s}"
    q_disp = f"{subject} · {kp.name} · 练习卷"
    a_disp = f"{subject} · {kp.name} · 参考答案"
    base_snap = base_snap_pre
    dumped = (
        practice.model_dump(mode="json")
        if hasattr(practice, "model_dump")
        else None
    )
    practice_payload = dumped if isinstance(dumped, dict) else None
    commit_practice_artifacts(
        session,
        paper=paper,
        knowledge_point_key=kp.key,
        question_path=q_path,
        answer_path=a_path if om == "questions_and_answers" and not skip_a else None,
        output_mode=om,
        display_q=q_disp,
        display_a=a_disp,
        source_tool=source_tool,
        snapshot=base_snap,
        generation_id=gid,
        practice_payload=practice_payload,
    )
    session.commit()
    return None


def _draft_practice_set(kp: KnowledgePointItem, ctx: _PracticeCall) -> PracticeSet:
    practice = generate_practice_set(
        kp.name,
        kp.summary,
        ctx.subject,
        ctx.grade,
        n=ctx.n,
        use_original_figures=ctx.use_original_figures,
        include_figures=ctx.include_figures,
        original_figure_hint=ctx.original_figure_hint,
        difficulty=ctx.diff,
        allowed_qtypes=ctx.allowed,
    )
    practice.knowledge_point_key = kp.key
    practice.knowledge_point_name = kp.name
    return practice


def _generate_chunk_practice_pdf_for_kp(
    session: Session,
    paper: ExamPaper,
    kp: KnowledgePointItem,
    question_count: int,
    *,
    use_original_figures: bool,
    include_figures: bool,
    difficulty: str = "medium",
    question_types_json: str = "[]",
    output_mode: str = "questions_and_answers",
    source_tool: str = "generate_chunk_practice_pdf",
    config_extra: dict | None = None,
) -> str | None:
    """生成单考点练习与答案 PDF 并入库；成功返回 None，失败返回简短错误文案。"""
    ctx = _prepare_practice_call(
        paper,
        question_count=question_count,
        use_original_figures=use_original_figures,
        include_figures=include_figures,
        difficulty=difficulty,
        question_types_json=question_types_json,
        output_mode=output_mode,
    )
    try:
        practice = _draft_practice_set(kp, ctx)
    except Exception as e:
        timeout = user_text_for_layout_timeout(e)
        if timeout:
            return timeout
        return tool_error_user_text("出题失败：", e)
    return store_drafted_practice(
        session,
        paper,
        kp,
        practice,
        n=ctx.n,
        use_original_figures=ctx.use_original_figures,
        include_figures=ctx.include_figures,
        diff=ctx.diff,
        allowed=ctx.allowed,
        om=ctx.om,
        order_map=ctx.order_map,
        align=ctx.align,
        subject=ctx.subject,
        source_tool=source_tool,
        config_extra=config_extra,
    )


@tool
def structure_exam_paper(paper_id: str) -> str:
    """【必选第一步】将数据库中该试卷的 raw_text 解析为结构化题目（选择/填空等）。
    参数 paper_id 必须与用户消息【系统上下文】中的 paper_id 完全一致。
    分析考点、对齐题型前必须先调用；失败时用简短中文说明原因，勿谎称工具不可用。"""
    with sync_session() as session:
        p = _get_paper(session, paper_id)
        if not p:
            return "错误：找不到试卷或尚未提取文本，请先上传 PDF/Word 或粘贴内容。"
        if not (p.raw_text or "").strip():
            from app.services.page_text import EMPTY_PAPER_MESSAGE

            return EMPTY_PAPER_MESSAGE
        if is_unreadable_page(p.raw_text):
            return UNREADABLE_PAGE
        try:
            sp = structure_paper_text(p.raw_text)
        except Exception as e:
            detail = str(e)
            friendly = humanize_known_llm_message(detail)
            if friendly:
                return friendly
            return tool_error_user_text("拆题失败：", e)
        p.parsed_json = sp.model_dump()
        p.structured_confirm_status = "pending"
        p.structured_version = int(p.structured_version or 0) + 1
        p.structured_updated_at = datetime.utcnow()
        session.add(p)
        session.commit()
        n = sum(len(sec.questions) for sec in sp.sections)
        return f"成功：{len(sp.sections)} 个部分，{n} 道题。请在界面「结构化结果」中确认后再继续对齐与考点分析。"


@tool
def save_alignment_metadata(
    paper_id: str,
    grade_min: str,
    grade_max: str,
    subject: str,
    type_counts_json: str,
) -> str:
    """保存年级区间、科目、题型数量。type_counts_json 如 {"选择题":3,"填空题":2}。"""
    with sync_session() as session:
        p = _get_paper(session, paper_id)
        if not p:
            return "错误：找不到试卷。"
        st = (p.structured_confirm_status or "none").strip() or "none"
        if st != "confirmed":
            return "请先在「结构化结果」中确认拆题结果，再保存年级、科目与题型数量。"
        try:
            counts = json.loads(type_counts_json)
        except json.JSONDecodeError:
            return "错误：题型数量格式不对，请重试。"
        from app.services.alignment_save import (
            ALLOWED_SUBJECTS,
            build_alignment_json,
            normalize_type_counts,
        )

        g = (grade_min or grade_max or "").strip() or (grade_max or "").strip()
        try:
            built = build_alignment_json(
                grade=g or str(grade_min),
                subject=subject,
                type_counts=counts if isinstance(counts, dict) else {},
            )
        except ValueError:
            return f"错误：科目须为{'/'.join(ALLOWED_SUBJECTS)}之一。"
        # 工具仍接受区间两端；界面选择题通常两端相同。
        p.alignment_json = {
            **built,
            "grade_min": str(grade_min).strip(),
            "grade_max": str(grade_max).strip(),
            "type_counts": normalize_type_counts(counts if isinstance(counts, dict) else {}),
        }
        session.add(p)
        session.commit()
        return "成功：对齐信息已保存。"


@tool
def run_knowledge_analysis(paper_id: str) -> str:
    """结合结构化试卷与对齐标签，生成考点归类与 Markdown 文件路径。"""
    with sync_session() as session:
        p = _get_paper(session, paper_id)
        if not p:
            return "请先 structure_exam_paper。"
        blocked = refuse_if_anthology_parent_done(
            getattr(p, "anthology_split_status", None)
        )
        if blocked:
            return blocked
        if not p.parsed_json:
            return "请先 structure_exam_paper。"
        st = (p.structured_confirm_status or "none").strip() or "none"
        if st != "confirmed":
            return "请先在「结构化结果」中确认拆题结果，再运行考点分析。"
        st_anth = (getattr(p, "anthology_split_status", None) or "none").strip() or "none"
        if st_anth in ("done", "needed"):
            return (
                "这是已切开或待分套的合订父本，请先在材料列表中选择某一「套卷」材料，"
                "再生成该套的考点说明。"
            )
        if not p.alignment_json:
            return "请先 save_alignment_metadata。"
        sp = StructuredPaper.model_validate(p.parsed_json)
        lines: list[str] = []
        for sec in sp.sections:
            lines.append(sec.title or "部分")
            for q in sec.questions:
                opt = " ".join(q.options) if q.options else ""
                lines.append(f"第{q.order_index}题({q.qtype})：{q.stem} {opt}")
        summary = "\n".join(lines)[:50_000]
        try:
            ka = analyze_knowledge(summary, p.alignment_json)
        except Exception as e:
            return tool_error_user_text("考点分析失败：", e)

        def ask_one(order: int, stem: str) -> KnowledgeAnalysisResult:
            try:
                return analyze_one_question(order, stem, p.alignment_json or {})
            except Exception as exc:
                if is_connection_timeout(exc):
                    raise KnowledgeFillTimeout(
                        KnowledgeAnalysisResult(
                            theme_title="",
                            knowledge_points=[],
                            mappings=[],
                        )
                    ) from exc
                raise

        md_path = export_dir_for_conversation(p.conversation_id) / f"考点说明_{p.id}.md"

        def write_knowledge_markdown(saved: KnowledgeAnalysisResult) -> None:
            md_path.write_text(
                build_knowledge_markdown(saved, p.alignment_json),
                encoding="utf-8",
            )
            p.knowledge_markdown_path = md_path.as_posix()

        try:
            ka = fill_missing_knowledge(sp, ka, ask_one)
        except KnowledgeFillTimeout as exc:
            p.knowledge_analysis_json = exc.analysis.model_dump()
            write_knowledge_markdown(exc.analysis)
            p.knowledge_explanation_hidden = False
            session.add(p)
            session.commit()
            return tool_error_user_text("", exc)
        except KnowledgeFillFailed as exc:
            p.knowledge_analysis_json = exc.analysis.model_dump()
            write_knowledge_markdown(exc.analysis)
            p.knowledge_explanation_hidden = False
            session.add(p)
            session.commit()
            return tool_error_user_text("考点补全失败：", exc.cause)
        except Exception as exc:
            return tool_error_user_text("考点补全失败：", exc)

        p.knowledge_analysis_json = ka.model_dump()
        write_knowledge_markdown(ka)
        session.add(p)
        p.knowledge_explanation_hidden = False
        session.commit()
        already_stored = _knowledge_pdf_already_stored(p.artifacts)
        knowledge_gen_id = str(uuid.uuid4())
        gid8 = _generation_path_suffix(knowledge_gen_id)
        pdf_path = md_path.with_name(f"考点说明_{p.id}_{gid8}.pdf")

        def write_pdf() -> None:
            try:
                render_knowledge_pdf(
                    knowledge_pdf_blocks(ka, p.alignment_json),
                    pdf_path,
                )
            except KnowledgePdfTimeout:
                raise
            except Exception as exc:
                if _is_knowledge_pdf_timeout(exc):
                    raise KnowledgePdfTimeout(stored=False) from exc
                raise

        try:
            outcome = store_knowledge_pdf(
                already_stored=already_stored,
                write_pdf=write_pdf,
            )
        except KnowledgePdfTimeout as exc:
            _unlink_partial_knowledge_pdf(pdf_path)
            return tool_error_user_text("", exc)
        except Exception as e:
            _unlink_partial_knowledge_pdf(pdf_path)
            return f"PDF 渲染失败（检查楷体字体配置）：{e!s}"
        if outcome == "stored":
            commit_knowledge_artifact(
                session, paper=p, pdf_path=pdf_path, generation_id=knowledge_gen_id
            )
            session.commit()
        return "成功：考点分析完成，说明文档已生成。"


@tool
def generate_chunk_practice_pdf(
    paper_id: str,
    knowledge_point_key: str,
    question_count: int = 10,
    use_original_figures: bool = False,
    include_figures: bool = True,
    difficulty: str = "medium",
    question_types_json: str = "[]",
    output_mode: str = "questions_and_answers",
) -> str:
    """生成分块练习 PDF；可选同时生成参考答案 PDF（默认 10 题；题量多时会自动分批出题；若接口截断等导致题数不足，PDF 仅含成功生成的题目，不凑占位题）。
    knowledge_point_key 可为分析结果里的英文 key，或与列表一致的考点中文名称。
    use_original_figures：为 true 时在提示中附带原卷附图索引，并在 PDF 中尝试嵌入（须结构化试卷含 image_ref）。
    include_figures：为 false 时不插入任何配图（仅文本）。
    difficulty：easy / medium / hard（或与界面【练习生成默认配置】一致）。
    question_types_json：JSON 数组，题型仅限 单选、多选、填空、简答、判断；空数组表示不限制。
    output_mode：questions_and_answers（题目+答案）或 questions_only（仅题目）。"""
    with sync_session() as session:
        p = _get_paper(session, paper_id)
        if not p:
            return "请先完成考点分析。"
        blocked = refuse_if_anthology_parent_done(
            getattr(p, "anthology_split_status", None)
        )
        if blocked:
            return blocked
        if not p.knowledge_analysis_json:
            return "请先完成考点分析。"
        ka = KnowledgeAnalysisResult.model_validate(p.knowledge_analysis_json)
        kp = _resolve_knowledge_point(ka, knowledge_point_key)
        if not kp:
            names = "、".join(x.name for x in ka.knowledge_points)
            return f"未匹配到考点。请从下列考点中选一个再试：{names}"
        err = _generate_chunk_practice_pdf_for_kp(
            session,
            p,
            kp,
            question_count,
            use_original_figures=use_original_figures,
            include_figures=include_figures,
            difficulty=difficulty,
            question_types_json=question_types_json,
            output_mode=output_mode,
        )
        if err:
            return err
        return "成功：练习已生成，请在界面「生成文件」中下载。"


@tool
def generate_chunk_practice_pdfs_batch(
    paper_id: str,
    items_json: str,
    use_original_figures: bool = False,
    include_figures: bool = True,
    difficulty: str = "medium",
    question_types_json: str = "[]",
    output_mode: str = "questions_and_answers",
) -> str:
    """一次为多个考点各生成练习卷（及可选答案卷）PDF。items_json 须为 JSON 数组，每项含 knowledge_point_key（或 key）、可选 question_count（默认 10）。
    单次调用条数不得超过服务端配置 practice_batch_max_knowledge_points（默认 8）；超出时须拆成多次调用本工具或改用单考点工具分批。
    多考点时优先使用本工具，减少遗漏。difficulty / question_types_json / output_mode 与单考点工具一致。"""
    cap = max(1, int(settings.practice_batch_max_knowledge_points))
    with sync_session() as session:
        p = _get_paper(session, paper_id)
        if not p:
            return "请先完成考点分析。"
        blocked = refuse_if_anthology_parent_done(
            getattr(p, "anthology_split_status", None)
        )
        if blocked:
            return blocked
        if not p.knowledge_analysis_json:
            return "请先完成考点分析。"
        try:
            raw_items = json.loads(items_json)
        except json.JSONDecodeError:
            return "错误：items_json 不是合法 JSON。"
        if not isinstance(raw_items, list):
            return "错误：items_json 须为数组。"
        if len(raw_items) > cap:
            return f"错误：一次最多 {cap} 个考点，请拆成多次调用。"
        ka = KnowledgeAnalysisResult.model_validate(p.knowledge_analysis_json)
        lines: list[str] = []
        for i, row in enumerate(raw_items):
            if not isinstance(row, dict):
                return f"错误：第 {i + 1} 项须为 JSON 对象。"
            kpk = row.get("knowledge_point_key") or row.get("key")
            if not kpk:
                return f"错误：第 {i + 1} 项缺少 knowledge_point_key。"
            try:
                qc = int(row.get("question_count", 10))
            except (TypeError, ValueError):
                return f"错误：第 {i + 1} 项 question_count 须为整数。"
            kp = _resolve_knowledge_point(ka, str(kpk))
            if not kp:
                names = "、".join(x.name for x in ka.knowledge_points)
                lines.append(f"「{kpk}」未匹配考点，跳过（可选用：{names}）")
                continue
            err = _generate_chunk_practice_pdf_for_kp(
                session,
                p,
                kp,
                qc,
                use_original_figures=use_original_figures,
                include_figures=include_figures,
                difficulty=difficulty,
                question_types_json=question_types_json,
                output_mode=output_mode,
                source_tool="generate_chunk_practice_pdfs_batch",
            )
            if err:
                if err == TIMEOUT_MESSAGE:
                    return TIMEOUT_MESSAGE
                lines.append(f"「{kp.name}」{err}")
            else:
                lines.append(f"「{kp.name}」练习与答案 PDF 已生成。")
        if not lines:
            return "错误：items_json 为空数组。"
        return "批量结果：\n" + "\n".join(lines)


@tool
def generate_all_practice_pdfs(paper_id: str) -> str:
    """为该卷每个考点各生成一份练习卷。已有练习卷的考点会跳过，判断通过后才入库。
    出题选项与单考点工具的默认值相同，并合并该卷已保存的练习配置。"""
    with sync_session() as session:
        paper = _get_paper(session, paper_id)
        if not paper:
            return "请先完成考点分析。"
        blocked = refuse_if_anthology_parent_done(
            getattr(paper, "anthology_split_status", None)
        )
        if blocked:
            return blocked
        if not paper.knowledge_analysis_json:
            return "请先完成考点分析。"
        ka = KnowledgeAnalysisResult.model_validate(paper.knowledge_analysis_json)
        points = [(item.key, item.name) for item in ka.knowledge_points]
        kp_by_key = {item.key: item for item in ka.knowledge_points}
        stored_keys = _stored_pdf_question_keys(session, paper.id)
        ctx = _prepare_practice_call(
            paper,
            question_count=10,
            use_original_figures=False,
            include_figures=True,
            difficulty="medium",
            question_types_json="[]",
            output_mode="questions_and_answers",
        )

        def generate_one(key: str, name: str) -> tuple[str, str]:
            kp = kp_by_key[key]

            def draft(_draft_key: str, _draft_name: str):
                try:
                    practice = _draft_practice_set(kp, ctx)
                except Exception as exc:
                    if _draft_is_connection_timeout(exc):
                        raise PracticeFillTimeout(stored_keys) from exc
                    raise
                stems = [q.stem for q in practice.questions]
                figure_kinds = [q.figure_kind for q in practice.questions]
                uses_paper_figure = [q.use_paper_figure for q in practice.questions]
                return stems, figure_kinds, uses_paper_figure, practice

            def store(practice: PracticeSet) -> None:
                err = store_drafted_practice(
                    session,
                    paper,
                    kp,
                    practice,
                    n=ctx.n,
                    use_original_figures=ctx.use_original_figures,
                    include_figures=ctx.include_figures,
                    diff=ctx.diff,
                    allowed=ctx.allowed,
                    om=ctx.om,
                    order_map=ctx.order_map,
                    align=ctx.align,
                    subject=ctx.subject,
                    source_tool="generate_all_practice_pdfs",
                    config_extra=None,
                )
                if err:
                    if err == TIMEOUT_MESSAGE:
                        raise PracticeFillTimeout(stored_keys)
                    raise RuntimeError(err)

            return generate_one_for_tool(
                key,
                name,
                draft=draft,
                store=store,
                include_figures=ctx.include_figures,
            )

        try:
            fill_practice_pdfs(points, stored_keys, generate_one)
        except PracticeFillTimeout as exc:
            return tool_error_user_text("", exc)
        except Exception as exc:
            if str(exc) == TIMEOUT_MESSAGE or getattr(exc, "args", None) == (TIMEOUT_MESSAGE,):
                return TIMEOUT_MESSAGE
            return tool_error_user_text("出题失败：", exc)
        return "成功：练习卷已入库，每个考点一份。"


AGENT_TOOLS = [
    structure_exam_paper,
    save_alignment_metadata,
    run_knowledge_analysis,
    generate_chunk_practice_pdf,
    generate_chunk_practice_pdfs_batch,
    generate_all_practice_pdfs,
]
