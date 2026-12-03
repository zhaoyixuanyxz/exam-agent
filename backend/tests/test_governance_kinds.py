from app.services.governance_kinds import (
    KIND_KNOWLEDGE,
    KIND_PRACTICE_Q,
    KIND_PRACTICE_A,
    KIND_STRUCTURED,
    SOURCE_CHAT,
    SOURCE_STRUCTURED,
    artifact_kind_to_item_kind,
    structured_generation_id,
)

def test_artifact_kind_map():
    assert artifact_kind_to_item_kind("knowledge_pdf") == KIND_KNOWLEDGE
    assert artifact_kind_to_item_kind("pdf_question") == KIND_PRACTICE_Q
    assert artifact_kind_to_item_kind("pdf_answer") == KIND_PRACTICE_A
    assert artifact_kind_to_item_kind("markdown") is None

def test_structured_generation_id_stable():
    assert structured_generation_id("paper-a", 3) == "paper-a:3"

def test_source_constants():
    assert SOURCE_CHAT == "chat_generation"
    assert SOURCE_STRUCTURED == "structured_confirm"
    assert KIND_STRUCTURED == "structured_question"