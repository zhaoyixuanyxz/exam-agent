from app.services.edu_policy_hints import PolicyHints, generate_policy_hints


def test_generate_hints_parses_json(monkeypatch):
    def fake_invoke(system, human, **kwargs):
        assert "一定考" in system or "禁止" in system
        return '{"exam_shift":"更重情境","item_mix":"少纯记忆","tutoring_focus":"练跨章节应用"}'

    monkeypatch.setattr("app.services.edu_policy_hints.invoke_deepseek", fake_invoke)
    h = generate_policy_hints("义务教育课程标准……核心素养……")
    assert h == PolicyHints(
        exam_shift="更重情境",
        item_mix="少纯记忆",
        tutoring_focus="练跨章节应用",
        status="ok",
    )


def test_generate_hints_on_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("llm down")

    monkeypatch.setattr("app.services.edu_policy_hints.invoke_deepseek", boom)
    h = generate_policy_hints("正文")
    assert h.status == "unread"
    assert h.exam_shift is None