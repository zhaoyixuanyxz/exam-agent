"""用户气泡落库不得含系统上下文 / 练习配置 / 工具指令。"""

from __future__ import annotations

from app.api.chat import (
    strip_internal_chat_injections,
    user_message_content_for_storage,
)


PRACTICE_CFG = (
    '【练习生成默认配置】{"question_count": 10, "difficulty": "medium", '
    '"output_mode": "questions_and_answers", "use_original_figures": false, '
    '"include_figures": true}\n'
    "若本回合需要出题，调用 generate_chunk_practice_pdf 或 generate_chunk_practice_pdfs_batch 时，"
    "须通过工具参数传入与上述一致的 difficulty、question_types_json（JSON 数组字符串）、"
    "output_mode、use_original_figures、include_figures；题量以配置中的 question_count 为准"
    "（工具 question_count 应与其一致）。\n"
)


def test_storage_prefers_client_display_over_agent_base_msg():
    stored = user_message_content_for_storage(
        base_msg="请对当前目标材料：调用 run_knowledge_analysis 完成考点分析。",
        client_display="（主流程重试：考点分析）",
    )
    assert stored == "（主流程重试：考点分析）"


def test_storage_uses_base_msg_when_no_client_display():
    stored = user_message_content_for_storage(
        base_msg="初三、数学、选择题 10 道",
        client_display=None,
    )
    assert stored == "初三、数学、选择题 10 道"


def test_strip_internal_removes_practice_config_and_system_ctx():
    raw = (
        "【系统上下文】conversation_id=x；paper_id=y；本会话累计试卷材料份数=1。\n\n"
        "初三、数学\n\n"
        + PRACTICE_CFG
    )
    out = strip_internal_chat_injections(raw)
    assert "练习生成默认配置" not in out
    assert "generate_chunk_practice_pdf" not in out
    assert "系统上下文" not in out
    assert "初三、数学" in out


def test_strip_maps_knowledge_retry_instruction_to_short_label():
    raw = (
        "请对当前目标材料：若尚未完成 save_alignment_metadata，请先向用户确认并保存年级、科目与题型数量；"
        "在结构化结果已确认的前提下，调用 run_knowledge_analysis 完成考点分析。\n\n"
        + PRACTICE_CFG
    )
    out = strip_internal_chat_injections(raw)
    assert "run_knowledge_analysis" not in out
    assert "练习生成默认配置" not in out
    assert "考点分析" in out
