from datetime import date, datetime

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import EduPolicyItem
from app.db.sync_session import sync_session
from app.main import app
from app.services.edu_policy_refresh import _collect_filtered_items, refresh_edu_policy


class FakeResp:
    def __init__(self, status, text, headers=None):
        self.status_code = status
        self.text = text
        self.headers = headers or {"content-type": "text/html"}


class FakeClient:
    def __init__(self, mapping):
        self.mapping = mapping
        self.gets = []

    def get(self, url, **kwargs):
        self.gets.append(url)
        return self.mapping[url]


def test_refresh_reuses_hints_and_keeps_snapshot_on_fail(monkeypatch):
    with TestClient(app):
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
        mapping = {
            pep_list: FakeResp(200, list_html),
            pep_p2: FakeResp(200, "<html></html>"),
            article: FakeResp(200, art),
            "https://www.moe.gov.cn/was5/web/search?channelid=239993": FakeResp(
                200, "<html></html>"
            ),
            "https://jw.beijing.gov.cn/xxgk/2024zcwj/": FakeResp(200, "<html></html>"),
        }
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
    with TestClient(app):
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
        mapping = {
            pep_list: FakeResp(200, list_html),
            pep_p2: FakeResp(200, "<html></html>"),
            article: FakeResp(200, art),
            robots: FakeResp(
                200, "User-agent: *\nDisallow: /rjdt/\nUser-agent: Googlebot\nDisallow: /\n"
            ),
            "https://www.moe.gov.cn/was5/web/search?channelid=239993": FakeResp(
                200, "<html></html>"
            ),
            "https://jw.beijing.gov.cn/xxgk/2024zcwj/": FakeResp(200, "<html></html>"),
        }
        c = FakeClient(mapping)
        refresh_edu_policy(http=c, today=date(2026, 12, 3))
        mapping[pep_list] = FakeResp(500, "blocked")
        statuses = refresh_edu_policy(http=c, today=date(2026, 12, 3))
        assert statuses["pep-news"] == "skipped_robots"
        with sync_session() as s:
            rows = s.scalars(select(EduPolicyItem)).all()
            assert any(r.canonical_url == article for r in rows)


def test_listing_rows_all_filtered_returns_ok_and_prunes():
    bj_list = "https://jw.beijing.gov.cn/xxgk/2024zcwj/"
    stale_url = "https://jw.beijing.gov.cn/xxgk/stale"
    filtered_html = (
        f'<a href="{stale_url}">日常办公通知</a> 2026-05-01'
    )
    mapping = {
        "https://www.moe.gov.cn/was5/web/search?channelid=239993": FakeResp(
            200, "<html></html>"
        ),
        "https://www.pep.com.cn/rjdt/rjdt/": FakeResp(200, "<html></html>"),
        "https://www.pep.com.cn/rjdt/rjdt/index_1.shtml": FakeResp(200, "<html></html>"),
        bj_list: FakeResp(200, filtered_html),
    }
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