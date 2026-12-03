from __future__ import annotations

from datetime import date, datetime
from urllib.parse import urljoin, urlparse, urlunparse
from zoneinfo import ZoneInfo

from app.services.edu_policy_sources import source_by_id

SHANGHAI = ZoneInfo("Asia/Shanghai")


def shanghai_today() -> date:
    return datetime.now(SHANGHAI).date()

RULER = (
    "课程标准",
    "课程方案",
    "教学用书",
    "用书目录",
    "教科书",
    "教材选用",
    "教材",
    "命题",
    "学业质量",
    "核心素养",
)
STAGE_TOKENS = ("义务教育", "普通高中", "初中", "高中", "中小学")
STEM = ("数学", "物理", "化学", "生物", "生物学", "理科")
PEP = ("人教", "人民教育出版社")
OTHER_PUB = ("苏教", "北师大")
RULER_OR_CATALOG = (
    "教学用书目录",
    "教材选用",
    "课程标准",
    "课程方案",
    "学业质量",
    "命题",
    "核心素养",
)


def within_365_days(published: date, today: date) -> bool:
    return (today - published).days <= 365 and (today - published).days >= 0


def accept_title(title: str, source_id: str) -> bool:
    t = title or ""
    if not any(k in t for k in RULER):
        return False
    if not any(k in t for k in STAGE_TOKENS):
        return False
    if "小学" in t and not any(k in t for k in STAGE_TOKENS):
        return False
    if any(p in t for p in OTHER_PUB) and not any(p in t for p in PEP):
        return False
    if any(p in t for p in PEP) and any(s in t for s in STEM):
        return True
    if any(k in t for k in RULER_OR_CATALOG):
        return True
    if source_id == "pep-news":
        return True
    return False


def canonical_https_url(
    href: str, source_id: str, listing_url: str | None = None
) -> str | None:
    raw = (href or "").strip()
    if not raw or raw.startswith("#"):
        return None
    src = source_by_id(source_id)
    base = listing_url or src.listing_url
    abs_u = urljoin(base, raw)
    p = urlparse(abs_u)
    host = (p.hostname or "").lower()
    if host not in src.host_allowlist:
        return None
    scheme = "https"
    path = p.path or "/"
    query = p.query
    return urlunparse((scheme, host, path, "", query, ""))