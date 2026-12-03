from datetime import date, datetime

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import EduPolicyItem
from app.db.sync_session import sync_session
from app.main import app
from app.services.edu_policy_refresh import _collect_filtered_items, refresh_edu_policy


class FakeResp:
    def __init__(self, status, text, headers=None, url=None):
        self.status_code = status
        self.text = text
        self.headers = headers or {"content-type": "text/html"}
        self.url = url or ""


class FakeClient:
    def __init__(self, mapping):
        self.mapping = mapping
        self.gets = []

    def get(self, url, **kwargs):
        self.gets.append(url)
        resp = self.mapping[url]
        if not resp.url:
            resp.url = url
        return resp


def _base_policy_mapping(**extra) -> dict:
    """Minimal HTTP stubs for refresh across all policy sources."""
    return {
        "https://www.moe.gov.cn/was5/web/search?channelid=239993": FakeResp(
            200, "<html></html>"
        ),
        "https://www.pep.com.cn/rjdt/rjdt/": FakeResp(200, "<html></html>"),
        "https://www.pep.com.cn/rjdt/rjdt/index_1.shtml": FakeResp(200, "<html></html>"),
        "https://jw.beijing.gov.cn/xxgk/2024zcwj/": FakeResp(200, "<html></html>"),
        "https://www.moe.gov.cn/robots.txt": FakeResp(200, "User-agent: *\nDisallow:\n"),
        "https://www.pep.com.cn/robots.txt": FakeResp(200, "User-agent: *\nDisallow:\n"),
        "https://jw.beijing.gov.cn/robots.txt": FakeResp(
            200, "User-agent: *\nDisallow:\n"
        ),
        **extra,
    }


def test_refresh_reuses_hints_and_keeps_snapshot_on_fail(monkeypatch):
    with TestClient(app) as client:
        calls = {"n": 0}

        def fake_hints(text):
            calls["n"] += 1
            from app.services.edu_policy_hints import PolicyHints

            return PolicyHints("a", "b", "c", "ok")

        monkeypatch.setattr(
            "app.services.edu_policy_refresh.generate_policy_hints", fake_hints
        )
        list_html = (
            '<a href="https://www.pep.com.cn/n1">人教版义务教育教科书</a> 2026-05-01'
        )
        art = "<html><p>课程标准 核心素养</p></html>"
        pep_list = "https://www.pep.com.cn/rjdt/rjdt/"
        pep_p2 = "https://www.pep.com.cn/rjdt/rjdt/index_1.shtml"
        article = "https://www.pep.com.cn/n1"
        mapping = _base_policy_mapping(
            **{
                pep_list: FakeResp(200, list_html),
                pep_p2: FakeResp(200, "<html></html>"),
                article: FakeResp(200, art),
            }
        )
        c = FakeClient(mapping)
        refresh_edu_policy(http=c, today=date(2026, 12, 3))
        assert calls["n"] == 1
        refresh_edu_policy(http=c, today=date(2026, 12, 3))
        assert calls["n"] == 1
        mapping[pep_list] = FakeResp(500, "no")
        mapping[pep_p2] = FakeResp(500, "no")
        refresh_edu_policy(http=c, today=date(2026, 12, 3))
        with sync_session() as s:
            rows = s.scalars(select(EduPolicyItem)).all()
            assert any(
                r.canonical_url == article and r.hints_status == "ok" for r in rows
            )


def test_robots_disallow_skips_source_keeps_snapshot(monkeypatch):
    with TestClient(app) as client:
        from app.services.edu_policy_hints import PolicyHints

        monkeypatch.setattr(
            "app.services.edu_policy_refresh.generate_policy_hints",
            lambda text: PolicyHints("a", "b", "c", "ok"),
        )
        list_html = (
            '<a href="https://www.pep.com.cn/n1">人教版义务教育教科书</a> 2026-05-01'
        )
        art = "<html><p>课标</p></html>"
        pep_list = "https://www.pep.com.cn/rjdt/rjdt/"
        pep_p2 = "https://www.pep.com.cn/rjdt/rjdt/index_1.shtml"
        article = "https://www.pep.com.cn/n1"
        robots = "https://www.pep.com.cn/robots.txt"
        robots_allow = "User-agent: *\nDisallow:\n"
        robots_block = (
            "User-agent: *\nDisallow: /rjdt/\nUser-agent: Googlebot\nDisallow: /\n"
        )
        mapping = _base_policy_mapping(
            **{
                pep_list: FakeResp(200, list_html),
                pep_p2: FakeResp(200, "<html></html>"),
                article: FakeResp(200, art),
                robots: FakeResp(200, robots_allow),
            }
        )
        c = FakeClient(mapping)
        first = refresh_edu_policy(http=c, today=date(2026, 12, 3))
        assert first["pep-news"] == "ok"
        with sync_session() as s:
            rows = s.scalars(select(EduPolicyItem)).all()
            assert any(r.canonical_url == article for r in rows)

        mapping[robots] = FakeResp(200, robots_block)
        mapping[pep_list] = FakeResp(500, "blocked")
        statuses = refresh_edu_policy(http=c, today=date(2026, 12, 3))
        assert statuses["pep-news"] == "skipped_robots"
        with sync_session() as s:
            rows = s.scalars(select(EduPolicyItem)).all()
            assert any(r.canonical_url == article for r in rows)


def test_listing_rows_all_filtered_returns_ok_and_prunes():
    bj_list = "https://jw.beijing.gov.cn/xxgk/2024zcwj/"
    stale_url = "https://jw.beijing.gov.cn/xxgk/stale"
    filtered_html = f'<a href="{stale_url}">日常办公通知</a> 2026-05-01'

    with TestClient(app) as client:
        mapping = _base_policy_mapping(**{bj_list: FakeResp(200, filtered_html)})
        c = FakeClient(mapping)
        with sync_session() as s:
            s.add(
                EduPolicyItem(
                    source_id="bjedu-policy",
                    title="旧政策",
                    published_at=datetime(2025, 1, 1),
                    canonical_url=stale_url,
                    title_hash="old",
                    hints_status="ok",
                    fetched_at=datetime(2025, 6, 1),
                )
            )
            s.commit()

        items, status = _collect_filtered_items(
            c, "bjedu-policy", (bj_list,), date(2026, 12, 3)
        )
        assert status == "ok"
        assert items == []

        refresh_edu_policy(http=c, today=date(2026, 12, 3))
        with sync_session() as s:
            rows = s.scalars(
                select(EduPolicyItem).where(EduPolicyItem.source_id == "bjedu-policy")
            ).all()
            assert rows == []


class RaisingArticleClient(FakeClient):
    def __init__(self, mapping, article_url: str):
        super().__init__(mapping)
        self.article_url = article_url

    def get(self, url, **kwargs):
        if url == self.article_url:
            raise OSError("article fetch failed")
        return super().get(url, **kwargs)


def test_article_fetch_error_sets_unread_keeps_source_ok():
    article = "https://www.pep.com.cn/unread-article"
    list_html = (
        f'<a href="{article}">人教版义务教育教科书</a> 2026-05-01'
    )
    pep_list = "https://www.pep.com.cn/rjdt/rjdt/"
    pep_p2 = "https://www.pep.com.cn/rjdt/rjdt/index_1.shtml"

    with TestClient(app) as client:
        mapping = _base_policy_mapping(
            **{
                pep_list: FakeResp(200, list_html),
                pep_p2: FakeResp(200, "<html></html>"),
            }
        )
        http = RaisingArticleClient(mapping, article)
        statuses = refresh_edu_policy(http=http, today=date(2026, 12, 3))
        assert statuses["pep-news"] == "ok"
        with sync_session() as s:
            row = s.scalars(
                select(EduPolicyItem).where(EduPolicyItem.canonical_url == article)
            ).one()
            assert row.hints_status == "unread"
            assert row.exam_shift is None


def test_extra_listing_non_200_skipped_when_primary_has_rows():
    article = "https://www.pep.com.cn/extra-page-item"
    list_html = (
        f'<a href="{article}">人教版义务教育教科书</a> 2026-05-01'
    )
    pep_list = "https://www.pep.com.cn/rjdt/rjdt/"
    pep_p2 = "https://www.pep.com.cn/rjdt/rjdt/index_1.shtml"

    with TestClient(app) as client:
        mapping = _base_policy_mapping(
            **{
                pep_list: FakeResp(200, list_html),
                pep_p2: FakeResp(500, "gone"),
                article: FakeResp(200, "<html><p>课标</p></html>"),
            }
        )
        c = FakeClient(mapping)
        items, status = _collect_filtered_items(
            c, "pep-news", (pep_list, pep_p2), date(2026, 12, 3)
        )
        assert status == "ok"
        assert len(items) == 1


def test_article_off_allowlist_redirect_unread_no_hints(monkeypatch):
    article = "https://www.pep.com.cn/redirect-off"
    list_html = (
        f'<a href="{article}">人教版义务教育教科书</a> 2026-05-01'
    )
    pep_list = "https://www.pep.com.cn/rjdt/rjdt/"
    pep_p2 = "https://www.pep.com.cn/rjdt/rjdt/index_1.shtml"

    with TestClient(app) as client:
        calls = {"n": 0}

        def fake_hints(text):
            calls["n"] += 1
            from app.services.edu_policy_hints import PolicyHints

            return PolicyHints("a", "b", "c", "ok")

        monkeypatch.setattr(
            "app.services.edu_policy_refresh.generate_policy_hints", fake_hints
        )
        mapping = _base_policy_mapping(
            **{
                pep_list: FakeResp(200, list_html),
                pep_p2: FakeResp(200, "<html></html>"),
                article: FakeResp(
                    200,
                    "evil",
                    headers={"content-type": "text/html"},
                    url="https://example.com/stolen",
                ),
            }
        )
        refresh_edu_policy(http=FakeClient(mapping), today=date(2026, 12, 3))
        assert calls["n"] == 0
        with sync_session() as s:
            row = s.scalars(
                select(EduPolicyItem).where(EduPolicyItem.canonical_url == article)
            ).one()
            assert row.hints_status == "unread"


def test_article_non_html_content_type_unread(monkeypatch):
    article = "https://www.pep.com.cn/pdf-only"
    list_html = (
        f'<a href="{article}">人教版义务教育教科书</a> 2026-05-01'
    )
    pep_list = "https://www.pep.com.cn/rjdt/rjdt/"
    pep_p2 = "https://www.pep.com.cn/rjdt/rjdt/index_1.shtml"

    with TestClient(app) as client:
        calls = {"n": 0}

        def fake_hints(text):
            calls["n"] += 1
            from app.services.edu_policy_hints import PolicyHints

            return PolicyHints("a", "b", "c", "ok")

        monkeypatch.setattr(
            "app.services.edu_policy_refresh.generate_policy_hints", fake_hints
        )
        mapping = _base_policy_mapping(
            **{
                pep_list: FakeResp(200, list_html),
                pep_p2: FakeResp(200, "<html></html>"),
                article: FakeResp(
                    200,
                    "%PDF",
                    headers={"content-type": "application/pdf"},
                    url=article,
                ),
            }
        )
        refresh_edu_policy(http=FakeClient(mapping), today=date(2026, 12, 3))
        assert calls["n"] == 0
        with sync_session() as s:
            row = s.scalars(
                select(EduPolicyItem).where(EduPolicyItem.canonical_url == article)
            ).one()
            assert row.hints_status == "unread"


def test_dedup_listing_by_title_and_published_at():
    pep_list = "https://www.pep.com.cn/rjdt/rjdt/"
    u1 = "https://www.pep.com.cn/dup-a"
    u2 = "https://www.pep.com.cn/dup-b"
    list_html = (
        f'<a href="{u1}">人教版义务教育教科书</a> 2026-05-01'
        f'<a href="{u2}">人教版义务教育教科书</a> 2026-05-01'
    )
    mapping = _base_policy_mapping(**{pep_list: FakeResp(200, list_html)})
    c = FakeClient(mapping)
    items, status = _collect_filtered_items(
        c, "pep-news", (pep_list,), date(2026, 12, 3)
    )
    assert status == "ok"
    assert len(items) == 1