from __future__ import annotations

from typing import Any


def preview_from_knowledge_json(raw: Any) -> str:
    if not isinstance(raw, dict):
        return ""
    try:
        title = str(raw.get("theme_title") or "").strip()
        lines = [title] if title else []
        for kp in raw.get("knowledge_points") or []:
            if not isinstance(kp, dict):
                continue
            name = str(kp.get("name") or kp.get("key") or "").strip()
            summary = str(kp.get("summary") or "").strip()
            if name:
                lines.append(name)
            if summary:
                lines.append(summary)
        return "\n".join(lines).strip()[:20_000]
    except Exception:
        return ""


def preview_from_question_asset(
    *,
    stem: str | None,
    options: list[str] | None,
    answer: str | None,
) -> str:
    parts = [str(stem or "").strip()]
    for o in options or []:
        if str(o).strip():
            parts.append(str(o).strip())
    if answer:
        parts.append(str(answer).strip())
    return "\n".join(p for p in parts if p)[:20_000]


def preview_from_practice_json(raw: Any, *, answers: bool) -> str:
    if not isinstance(raw, dict):
        return ""
    try:
        lines: list[str] = []
        for q in raw.get("questions") or []:
            if not isinstance(q, dict):
                continue
            stem = str(q.get("stem") or "").strip()
            if stem:
                lines.append(stem)
            if answers:
                ans = str(q.get("answer") or "").strip()
                if not ans:
                    ans = str(q.get("answer_outline") or "").strip()
                if ans:
                    lines.append(ans)
        return "\n".join(lines).strip()[:20_000]
    except Exception:
        return ""