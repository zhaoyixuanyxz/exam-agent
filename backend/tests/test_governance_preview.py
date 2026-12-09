from app.services.governance_preview import (
    preview_from_knowledge_json,
    preview_from_question_asset,
    preview_from_practice_json,
)


def test_knowledge_preview_uses_point_names():
    raw = {
        "theme_title": "一元方程",
        "knowledge_points": [{"key": "k1", "name": "移项", "summary": "把项换边"}],
        "mappings": [],
    }
    text = preview_from_knowledge_json(raw)
    assert "一元方程" in text
    assert "移项" in text


def test_knowledge_preview_bad_json_empty():
    assert preview_from_knowledge_json(None) == ""
    assert preview_from_knowledge_json({"nope": 1}) == ""


def test_structured_preview_joins_stem_options_answer():
    text = preview_from_question_asset(
        stem="1+1=?",
        options=["2", "3"],
        answer="2",
    )
    assert "1+1=?" in text
    assert "2" in text


def test_practice_json_preview():
    data = {"questions": [{"stem": "计算", "answer": "4"}]}
    q = preview_from_practice_json(data, answers=False)
    a = preview_from_practice_json(data, answers=True)
    assert "计算" in q
    assert "4" in a

    outline_only = {"questions": [{"stem": "计算", "answer_outline": "4"}]}
    q_outline = preview_from_practice_json(outline_only, answers=False)
    a_outline = preview_from_practice_json(outline_only, answers=True)
    assert "计算" in q_outline
    assert "4" not in q_outline
    assert "计算" in a_outline
    assert "4" in a_outline