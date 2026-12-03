from __future__ import annotations

from app.db.models import ExamPaper
from app.models.schemas import KnowledgeAnalysisResult


def ordered_knowledge_point_keys(paper: ExamPaper) -> list[str]:
    raw = paper.knowledge_analysis_json
    if not raw or not isinstance(raw, dict):
        return []
    try:
        ka = KnowledgeAnalysisResult.model_validate(raw)
    except Exception:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for kp in ka.knowledge_points:
        key = (kp.key or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out


def knowledge_items_in_order(paper: ExamPaper):
    keys = ordered_knowledge_point_keys(paper)
    raw = paper.knowledge_analysis_json or {}
    by = {}
    try:
        ka = KnowledgeAnalysisResult.model_validate(raw)
    except Exception:
        return []
    for kp in ka.knowledge_points:
        by.setdefault(kp.key, kp)
    return [by[k] for k in keys if k in by]