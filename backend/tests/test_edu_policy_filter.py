from datetime import date

from app.services.edu_policy_filter import (
    accept_title,
    canonical_https_url,
    within_365_days,
)


def test_filter_cases():
    today = date(2026, 12, 3)
    assert within_365_days(date(2026, 1, 1), today) is True
    assert within_365_days(date(2025, 12, 1), today) is False
    assert accept_title("小学数学教材修订", "pep-news") is False
    assert accept_title("苏教版初中数学教科书介绍", "pep-news") is False
    assert accept_title("教育部办公厅关于印发2026年中小学教学用书目录的通知", "moe-jcb-files") is True
    assert accept_title("义务教育课程标准（2022年版）修订说明", "moe-jcb-files") is True
    assert accept_title("普通高中学生发展核心素养指导", "moe-jcb-files") is True
    assert accept_title("北京市教育委员会关于2026年义务教育阶段入学工作的意见", "bjedu-policy") is False
    assert accept_title("人教版义务教育教科书启用说明", "pep-news") is True


def test_url_allowlist():
    assert canonical_https_url("https://example.com/a", "pep-news") is None
    u = canonical_https_url("http://www.pep.com.cn/rjdt/x", "pep-news")
    assert u == "https://www.pep.com.cn/rjdt/x"