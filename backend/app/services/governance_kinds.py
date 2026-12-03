from __future__ import annotations

KIND_KNOWLEDGE = "knowledge_explainer"
KIND_PRACTICE_Q = "practice_questions"
KIND_PRACTICE_A = "practice_answers"
KIND_STRUCTURED = "structured_question"

BANK_KINDS = (KIND_STRUCTURED, KIND_KNOWLEDGE, KIND_PRACTICE_Q, KIND_PRACTICE_A)

SOURCE_CHAT = "chat_generation"
SOURCE_STRUCTURED = "structured_confirm"

STATUS_PENDING = "pending_review"
STATUS_PARTIAL = "partial"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"
STATUS_MISSING = "missing"

_ARTIFACT_TO_ITEM = {
    "knowledge_pdf": KIND_KNOWLEDGE,
    "pdf_question": KIND_PRACTICE_Q,
    "pdf_answer": KIND_PRACTICE_A,
}


def artifact_kind_to_item_kind(artifact_kind: str) -> str | None:
    return _ARTIFACT_TO_ITEM.get((artifact_kind or "").strip())


def structured_generation_id(paper_id: str, structured_version: int) -> str:
    return f"{paper_id}:{int(structured_version)}"