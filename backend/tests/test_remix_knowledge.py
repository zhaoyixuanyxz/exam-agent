from app.db.models import ExamPaper
from app.services.remix_knowledge import ordered_knowledge_point_keys


def test_order_and_dedupe():
    paper = ExamPaper(
        conversation_id="c",
        source_type="test",
        knowledge_analysis_json={
            "theme_title": "t",
            "knowledge_points": [
                {"key": "kp_a", "name": "A", "summary": "sa"},
                {"key": "kp_b", "name": "B", "summary": "sb"},
                {"key": "kp_a", "name": "A2", "summary": "sa2"},
            ],
            "mappings": [],
        },
    )
    assert ordered_knowledge_point_keys(paper) == ["kp_a", "kp_b"]


def test_empty_when_missing():
    paper = ExamPaper(conversation_id="c", source_type="test")
    assert ordered_knowledge_point_keys(paper) == []