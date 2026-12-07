from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import ExamPaper
from app.models.schemas import PracticeSet
from app.services.artifact_url import artifact_download_url
from app.services.pdf_render import render_answer_pdf, render_practice_pdf
from app.services.storage import export_dir_for_conversation


def persist_practice_set(
    session: Session,
    *,
    paper: ExamPaper,
    practice: PracticeSet,
    knowledge_point_key: str | None,
    snapshot: dict[str, Any],
    display_title: str,
) -> dict[str, Any]:
    out_dir = export_dir_for_conversation(paper.conversation_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    gid = str(uuid.uuid4())
    safe = "remix_" + gid[:8]
    q_path = out_dir / f"{safe}.pdf"
    a_path = out_dir / f"{safe}_answers.pdf"
    render_practice_pdf(
        practice,
        q_path,
        title=display_title,
        include_answers=False,
        include_figures=True,
    )
    render_answer_pdf(
        practice,
        a_path,
        title=display_title,
        include_figures=True,
    )
    questions = [
        {
            "qtype": q.qtype,
            "stem": q.stem,
            "options": list(q.options or []),
            "answer_outline": q.answer_outline,
        }
        for q in practice.questions
    ]
    return {
        "remix_kind": str((snapshot or {}).get("remix_kind") or ""),
        "questions": questions,
        "practice_download_url": artifact_download_url(q_path.as_posix()),
        "answer_download_url": artifact_download_url(a_path.as_posix()),
    }