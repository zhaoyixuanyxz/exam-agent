from __future__ import annotations

from dataclasses import dataclass


USER_AGENT = "exam-agent-edu-policy/1.0 (+https://github.com/zhaoyixuanyxz/exam-agent)"


@dataclass(frozen=True)
class PolicySource:
    source_id: str
    name: str
    listing_url: str
    host_allowlist: frozenset[str]
    extra_listing_urls: tuple[str, ...] = ()


POLICY_SOURCES: tuple[PolicySource, ...] = (
    PolicySource(
        source_id="moe-jcb-files",
        name="教育部 · 教育部文件（教材局）",
        listing_url="https://www.moe.gov.cn/was5/web/search?channelid=239993",
        host_allowlist=frozenset({"www.moe.gov.cn", "hudong.moe.gov.cn"}),
    ),
    PolicySource(
        source_id="pep-news",
        name="人民教育出版社 · 人教新闻",
        listing_url="https://www.pep.com.cn/rjdt/rjdt/",
        host_allowlist=frozenset({"www.pep.com.cn"}),
        extra_listing_urls=("https://www.pep.com.cn/rjdt/rjdt/index_1.shtml",),
    ),
    PolicySource(
        source_id="bjedu-policy",
        name="北京市教委 · 政策文件",
        listing_url="https://jw.beijing.gov.cn/xxgk/2024zcwj/",
        host_allowlist=frozenset({"jw.beijing.gov.cn"}),
    ),
)


def source_by_id(source_id: str) -> PolicySource:
    for s in POLICY_SOURCES:
        if s.source_id == source_id:
            return s
    raise KeyError(source_id)