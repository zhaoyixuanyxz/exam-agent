from app.services.remix_text import (
    extract_approach_text,
    normalize_stem,
    stem_too_similar,
    content_fingerprint,
)

def test_extract_labeled_approach():
    raw = "【思路】先垂径再勾股。\n【解答】略\n【相关知识点】圆"
    assert extract_approach_text(raw) == "先垂径再勾股。"

def test_extract_first_paragraph_without_label():
    assert extract_approach_text("入口是配方。\n\n后面是解答") == "入口是配方。"

def test_extract_empty_rejected():
    assert extract_approach_text("   ") is None
    assert extract_approach_text(None) is None

def test_normalize_and_similar():
    a = normalize_stem("已知　Ａ＝１")
    b = normalize_stem("已知 A=1")
    assert a == b
    assert stem_too_similar("圆的半径为5，求面积", "圆的半径为5，求面积") is True
    assert stem_too_similar("圆的半径为5，求面积", "一艘船以每小时12千米航行") is False

def test_fingerprint_stable():
    assert content_fingerprint("题干", ["A", "B"]) == content_fingerprint("题干", ["A", "B"])