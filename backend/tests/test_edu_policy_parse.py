from datetime import date

from app.services.edu_policy_parse import extract_visible_text, parse_listing_items

LIST = """
<html><body>
<a href="/a.html">义务教育课程标准印发</a><span>2026-04-01</span>
<a href="https://www.pep.com.cn/x">人教版义务教育教科书</a> 2026-05-02
</body></html>
"""

ARTICLE = "<html><body><p>" + ("考查核心素养。" * 50) + "</p><script>secret()</script></body></html>"


def test_parse_listing_and_cap_text():
    rows = parse_listing_items(LIST, "pep-news")
    std_row = next(r for r in rows if "义务教育课程标准" in r.title)
    assert std_row.published_at == date(2026, 4, 1)
    assert std_row.href.endswith("/a.html") or "a.html" in std_row.href

    pep_row = next(r for r in rows if "人教版义务教育教科书" in r.title)
    assert pep_row.published_at == date(2026, 5, 2)
    assert pep_row.href == "https://www.pep.com.cn/x"

    text = extract_visible_text(ARTICLE, max_chars=6000)
    assert "secret()" not in text
    assert "核心素养" in text
    assert len(text) <= 6000