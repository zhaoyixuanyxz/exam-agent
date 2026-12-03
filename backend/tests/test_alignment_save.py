"""对齐元数据：界面选择题落库，不经 Agent 打字。"""

from __future__ import annotations

import pytest

from app.services.alignment_save import (
    ALLOWED_SUBJECTS,
    build_alignment_json,
    normalize_grade,
    normalize_subject,
    normalize_type_counts,
)


def test_allowed_subjects_are_four_stem_fields():
    assert ALLOWED_SUBJECTS == ("数学", "物理", "化学", "生物")


def test_build_alignment_json_from_choices():
    out = build_alignment_json(
        grade="初三",
        subject="数学",
        type_counts={"选择题": 10, "填空题": 5, "解答题": 3},
    )
    assert out == {
        "grade_min": "初三",
        "grade_max": "初三",
        "subject": "数学",
        "type_counts": {"选择题": 10, "填空题": 5, "解答题": 3},
    }


def test_build_alignment_rejects_subject_outside_lock():
    with pytest.raises(ValueError, match="科目"):
        build_alignment_json(grade="初二", subject="英语", type_counts={"选择题": 1})


def test_normalize_subject_accepts_biology():
    assert normalize_subject("生物") == "生物"
    assert normalize_subject("历史") is None


def test_normalize_type_counts_drops_non_positive():
    assert normalize_type_counts({"选择题": 8, "填空题": 0, "解答题": -1, "判断题": 2}) == {
        "选择题": 8,
        "判断题": 2,
    }


def test_normalize_grade_maps_numeric_junior_high():
    assert normalize_grade("九年级") == "初三"
    assert normalize_grade("八年级") == "初二"
    assert normalize_grade("七年级") == "初一"
    assert build_alignment_json(grade="九年级", subject="数学", type_counts={})["grade_min"] == "初三"
