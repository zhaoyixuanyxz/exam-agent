from __future__ import annotations

import hashlib
from datetime import date, datetime
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx
from sqlalchemy import delete, select

from app.db.models import EduPolicyItem, EduPolicyRefreshState
from app.db.sync_session import sync_session
from app.services.edu_policy_filter import (
    SHANGHAI,
    accept_title,
    canonical_https_url,
    shanghai_today,
    within_365_days,
)
from app.services.edu_policy_hints import generate_policy_hints
from app.services.edu_policy_parse import extract_visible_text, parse_listing_items
from app.services.edu_policy_sources import POLICY_SOURCES, USER_AGENT, source_by_id


class HttpClient(Protocol):
    def get(self, url: str, **kwargs: Any) -> Any: ...


def _title_hash(title: str) -> str:
    return hashlib.sha256(title.encode("utf-8")).hexdigest()


def _published_dt(published: date) -> datetime:
    return datetime(published.year, published.month, published.day)


def _default_http() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=20.0,
    )


def _get_request_kwargs() -> dict[str, Any]:
    return {"timeout": 20, "headers": {"User-Agent": USER_AGENT}, "follow_redirects": True}


def _robots_url(listing_url: str) -> str:
    parsed = urlparse(listing_url)
    return f"{parsed.scheme}://{parsed.netloc}/robots.txt"


def _wildcard_disallow_prefixes(robots_body: str) -> list[str]:
    prefixes: list[str] = []
    for_wildcard = False
    for raw in robots_body.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        lower = line.lower()
        if lower.startswith("user-agent:"):
            agent = line.split(":", 1)[1].strip()
            for_wildcard = agent == "*"
        elif for_wildcard and lower.startswith("disallow:"):
            path = line.split(":", 1)[1].strip()
            prefixes.append(path)
    return prefixes


def _path_disallowed(path: str, disallow_prefixes: list[str]) -> bool:
    for prefix in disallow_prefixes:
        if not prefix:
            continue
        if path.startswith(prefix):
            return True
    return False


def _listing_blocked_by_robots(http: HttpClient, listing_url: str) -> bool | None:
    """Return True if blocked, False if allowed, None if robots check failed (proceed)."""
    robots_url = _robots_url(listing_url)
    try:
        resp = http.get(robots_url, **_get_request_kwargs())
    except Exception:
        return None
    if resp.status_code != 200:
        return None
    parsed = urlparse(listing_url)
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    prefixes = _wildcard_disallow_prefixes(resp.text)
    return _path_disallowed(path, prefixes)


def _collect_filtered_items(
    http: HttpClient, source_id: str, listing_urls: tuple[str, ...], today: date
) -> tuple[list[dict[str, Any]] | None, str]:
    """Return (items, status) where status is ok | fetch_failed | skipped_robots."""
    for listing_url in listing_urls:
        blocked = _listing_blocked_by_robots(http, listing_url)
        if blocked is True:
            return None, "skipped_robots"

    merged: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_title_pub: set[tuple[str, date]] = set()
    any_raw_rows = False
    any_page_ok = False

    for listing_url in listing_urls:
        try:
            resp = http.get(listing_url, **_get_request_kwargs())
        except Exception:
            continue
        if resp.status_code != 200:
            continue
        any_page_ok = True
        rows = parse_listing_items(resp.text, source_id)
        if rows:
            any_raw_rows = True
        for row in rows:
            if row.published_at is None:
                continue
            if not within_365_days(row.published_at, today):
                continue
            if not accept_title(row.title, source_id):
                continue
            canon = canonical_https_url(row.href, source_id, listing_url=listing_url)
            title_pub = (row.title, row.published_at)
            if not canon or canon in seen_urls or title_pub in seen_title_pub:
                continue
            seen_urls.add(canon)
            seen_title_pub.add(title_pub)
            merged.append(
                {
                    "title": row.title,
                    "published_at": row.published_at,
                    "canonical_url": canon,
                    "title_hash": _title_hash(row.title),
                }
            )

    if not any_page_ok or not any_raw_rows:
        return None, "fetch_failed"
    return merged, "ok"


def _load_existing_by_url(session, url: str) -> EduPolicyItem | None:
    return session.scalars(
        select(EduPolicyItem).where(EduPolicyItem.canonical_url == url)
    ).first()


def _response_final_url(resp: Any, requested_url: str) -> str:
    final = getattr(resp, "url", None)
    if final:
        return str(final)
    return requested_url


def _html_content_type(headers: Any) -> bool:
    ct = (headers.get("content-type") if headers else None) or ""
    return "html" in ct.lower()


def _article_fetch_allowed(resp: Any, source_id: str, requested_url: str) -> bool:
    src = source_by_id(source_id)
    host = (urlparse(_response_final_url(resp, requested_url)).hostname or "").lower()
    if host not in src.host_allowlist:
        return False
    if not _html_content_type(resp.headers):
        return False
    return True


def _fetch_article_hints(
    http: HttpClient, url: str, source_id: str
) -> tuple[str | None, str | None, str | None, str]:
    try:
        resp = http.get(url, **_get_request_kwargs())
    except Exception:
        return None, None, None, "unread"
    if resp.status_code != 200:
        return None, None, None, "unread"
    if not _article_fetch_allowed(resp, source_id, url):
        return None, None, None, "unread"
    text = extract_visible_text(resp.text)
    hints = generate_policy_hints(text)
    return hints.exam_shift, hints.item_mix, hints.tutoring_focus, hints.status


def _apply_source_success(
    session,
    http: HttpClient,
    source_id: str,
    items: list[dict[str, Any]],
    now: datetime,
) -> None:
    new_urls = {it["canonical_url"] for it in items}
    session.execute(
        delete(EduPolicyItem).where(
            EduPolicyItem.source_id == source_id,
            EduPolicyItem.canonical_url.not_in(new_urls),
        )
    )

    for it in items:
        url = it["canonical_url"]
        existing = _load_existing_by_url(session, url)
        reuse = (
            existing is not None
            and existing.title_hash == it["title_hash"]
            and existing.hints_status == "ok"
        )
        if reuse:
            exam_shift = existing.exam_shift
            item_mix = existing.item_mix
            tutoring_focus = existing.tutoring_focus
            hints_status = existing.hints_status
        else:
            exam_shift, item_mix, tutoring_focus, hints_status = _fetch_article_hints(
                http, url, source_id
            )

        pub_dt = _published_dt(it["published_at"])
        if existing is not None:
            existing.source_id = source_id
            existing.title = it["title"]
            existing.published_at = pub_dt
            existing.title_hash = it["title_hash"]
            existing.exam_shift = exam_shift
            existing.item_mix = item_mix
            existing.tutoring_focus = tutoring_focus
            existing.hints_status = hints_status
            existing.fetched_at = now
        else:
            session.add(
                EduPolicyItem(
                    source_id=source_id,
                    title=it["title"],
                    published_at=pub_dt,
                    canonical_url=url,
                    title_hash=it["title_hash"],
                    exam_shift=exam_shift,
                    item_mix=item_mix,
                    tutoring_focus=tutoring_focus,
                    hints_status=hints_status,
                    fetched_at=now,
                )
            )


def refresh_edu_policy(
    http: HttpClient | None = None,
    today: date | None = None,
) -> dict[str, str]:
    """Refresh edu-policy snapshot from all configured sources."""
    run_day = today or shanghai_today()
    now = datetime.now(SHANGHAI)
    status_by_source: dict[str, str] = {}

    own_client = None
    client = http
    if client is None:
        own_client = _default_http()
        client = own_client

    try:
        with sync_session() as session:
            any_ok = False
            for source in POLICY_SOURCES:
                listing_urls = (source.listing_url, *source.extra_listing_urls)
                try:
                    items, status = _collect_filtered_items(
                        client, source.source_id, listing_urls, run_day
                    )
                    status_by_source[source.source_id] = status
                    if status == "ok" and items is not None:
                        _apply_source_success(
                            session, client, source.source_id, items, now
                        )
                        any_ok = True
                except Exception:
                    status_by_source[source.source_id] = "fetch_failed"

            state = session.get(EduPolicyRefreshState, "global")
            if state is None:
                state = EduPolicyRefreshState(id="global")
                session.add(state)

            state.source_status_json = status_by_source
            if any_ok:
                state.last_success_at = now
            session.commit()
    finally:
        if own_client is not None:
            own_client.close()

    return status_by_source