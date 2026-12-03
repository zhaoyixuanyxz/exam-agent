from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agent.tools import commit_practice_artifacts
from app.db.models import ExamPaper
from app.models.schemas import PracticeSet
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
) -> str:
    out_dir = export_dir_for_conversation(paper.conversation_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    gid = str(uuid.uuid4())
    snap = {**snapshot, "generation_id": gid}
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
    display_a = (
        display_title.replace("练习", "参考答案")
        if "练习" in display_title
        else display_title + " · 答案"
    )
    commit_practice_artifacts(
        session,
        paper=paper,
        knowledge_point_key=knowledge_point_key,
        question_path=q_path,
        answer_path=a_path,
        output_mode="questions_and_answers",
        display_q=display_title,
        display_a=display_a,
        source_tool="bank_remix",
        snapshot=snap,
        generation_id=gid,
    )
    return gid