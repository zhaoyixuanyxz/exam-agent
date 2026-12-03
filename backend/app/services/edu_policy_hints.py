from __future__ import annotations

from dataclasses import dataclass

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.services.json_from_llm import parse_pydantic_from_llm_text
from app.services.paper_ai import _chat


HINT_SYSTEM = (
    "你根据给定的官方网页正文，归纳对人教版初高中数理化生辅导有用的命题变化。"
    "只依据正文，禁止编造文号，禁止写「一定考」或「必考」，禁止复述超过一句的原文。"
    "必须只输出 JSON 对象，字段 exam_shift、item_mix、tutoring_focus，每个字符串不超过 80 字。"
    "分别对应：考查尺子如何变；哪类题变多/变少；辅导应多练什么。"
    "若正文未涉及命题变化，三字段都写成「本文未涉及命题变化，请以原文为准」。"
)


class PolicyHintsModel(BaseModel):
    exam_shift: str = Field(max_length=80)
    item_mix: str = Field(max_length=80)
    tutoring_focus: str = Field(max_length=80)


@dataclass
class PolicyHints:
    exam_shift: str | None
    item_mix: str | None
    tutoring_focus: str | None
    status: str  # ok | unread


def invoke_deepseek(system: str, human: str) -> str:
    llm = _chat(max_tokens=400, temperature=0.2)
    msg = llm.invoke([SystemMessage(content=system), HumanMessage(content=human)])
    c = getattr(msg, "content", "")
    return c if isinstance(c, str) else str(c)


def generate_policy_hints(visible_text: str) -> PolicyHints:
    body = (visible_text or "").strip()
    if not body:
        return PolicyHints(None, None, None, "unread")
    try:
        raw = invoke_deepseek(HINT_SYSTEM, body[:6000])
        m = parse_pydantic_from_llm_text(raw, PolicyHintsModel)
        return PolicyHints(m.exam_shift, m.item_mix, m.tutoring_focus, "ok")
    except Exception:
        return PolicyHints(None, None, None, "unread")