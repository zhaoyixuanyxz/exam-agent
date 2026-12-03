"""对齐元数据构造：供界面选择题与工具共用。科目锁定数理化生。"""

from __future__ import annotations

from typing import Any

ALLOWED_SUBJECTS: tuple[str, ...] = ("数学", "物理", "化学", "生物")

# 对齐界面用初一/初二/初三；数字年级与之同义。
GRADE_ALIASES: dict[str, str] = {
    "初一": "初一",
    "七年级": "初一",
    "初二": "初二",
    "八年级": "初二",
    "初三": "初三",
    "九年级": "初三",
}


def normalize_type_counts(raw: dict[str, Any] | None) -> dict[str, int]:
    out: dict[str, int] = {}
    if not isinstance(raw, dict):
        return out
    for k, v in raw.items():
        name = str(k).strip()
        if not name:
            continue
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        if n > 0:
            out[name] = n
    return out


def normalize_subject(subject: str | None) -> str | None:
    s = (subject or "").strip()
    if s in ALLOWED_SUBJECTS:
        return s
    return None


def normalize_grade(grade: str | None) -> str | None:
    s = (grade or "").strip()
    if not s:
        return None
    if s in GRADE_ALIASES:
        return GRADE_ALIASES[s]
    return s


def build_alignment_json(
    *,
    grade: str,
    subject: str,
    type_counts: dict[str, Any] | None,
) -> dict[str, Any]:
    g = normalize_grade(grade) or (grade or "").strip()
    s = normalize_subject(subject)
    if not s:
        raise ValueError(f"科目须为{'/'.join(ALLOWED_SUBJECTS)}之一")
    return {
        "grade_min": g,
        "grade_max": g,
        "subject": s,
        "type_counts": normalize_type_counts(type_counts),
    }
