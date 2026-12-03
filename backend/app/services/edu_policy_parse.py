from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
from re import DOTALL, IGNORECASE
from urllib.parse import urljoin

import trafilatura

from app.services.edu_policy_sources import source_by_id

DATE_RE = re.compile(r"(\d{4})[-年./](\d{1,2})[-月./](\d{1,2})")
_SCRIPT_RE = re.compile(r"<script[^>]*>.*?</script>", DOTALL | IGNORECASE)
_STYLE_RE = re.compile(r"<style[^>]*>.*?</style>", DOTALL | IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class ListingRow:
    title: str
    published_at: date | None
    href: str


class _ListingParser(HTMLParser):
    """Collect anchor href/title and a short text tail after each </a> for dates."""

    def __init__(self) -> None:
        super().__init__()
        self._in_a = False
        self._href = ""
        self._title_parts: list[str] = []
        self._collect_tail = False
        self._tail_parts: list[str] = []
        self._tail_chars = 0
        self._max_tail = 120
        self.items: list[tuple[str, str, str]] = []

    def _finish_tail(self) -> None:
        if not self.items:
            return
        href, title, _ = self.items[-1]
        tail = "".join(self._tail_parts)
        self.items[-1] = (href, title, tail)
        self._collect_tail = False
        self._tail_parts = []
        self._tail_chars = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            if self._collect_tail:
                self._finish_tail()
            attr_map = dict(attrs)
            self._in_a = True
            self._href = (attr_map.get("href") or "").strip()
            self._title_parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_a:
            title = "".join(self._title_parts).strip()
            self.items.append((self._href, title, ""))
            self._in_a = False
            self._collect_tail = True
            self._tail_parts = []
            self._tail_chars = 0

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._title_parts.append(data)
        elif self._collect_tail:
            self._tail_parts.append(data)
            self._tail_chars += len(data)
            if self._tail_chars >= self._max_tail:
                self._finish_tail()

    def close(self) -> None:
        if self._collect_tail:
            self._finish_tail()
        super().close()


def _parse_published(raw: str) -> date | None:
    match = DATE_RE.search(raw)
    if not match:
        return None
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_listing_items(html: str, source_id: str) -> list[ListingRow]:
    source = source_by_id(source_id)
    base = source.listing_url
    parser = _ListingParser()
    parser.feed(html)
    parser.close()

    rows: list[ListingRow] = []
    for href, title, tail in parser.items:
        if not href or not title:
            continue
        published = _parse_published(title) or _parse_published(tail)
        abs_href = urljoin(base, href)
        rows.append(ListingRow(title=title, published_at=published, href=abs_href))
    return rows


def _fallback_visible_text(html: str) -> str:
    cleaned = _SCRIPT_RE.sub("", html)
    cleaned = _STYLE_RE.sub("", cleaned)
    cleaned = _TAG_RE.sub(" ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def extract_visible_text(html: str, max_chars: int = 6000) -> str:
    text = trafilatura.extract(html, include_comments=False)
    if not text:
        text = _fallback_visible_text(html)
    else:
        text = text.strip()
    return text[:max_chars]