from app.services.resource_directory import load_catalog

EXPECTED_IDS = [
    "shijuan-junior-math",
    "shijuan-junior-physics",
    "shijuan-junior-chemistry",
    "shijuan-junior-biology",
    "shijuan-senior-math",
    "shijuan-senior-physics",
    "shijuan-senior-chemistry",
    "shijuan-senior-biology",
    "wanfang-exam-2025",
    "smartedu-basic",
    "neea-gaokao",
    "bjeea-zkzz",
    "bjeea-gkgz",
    "bjeea-hk",
    "eol-gaokao-shiti",
    "wanfang-gaokao-zhenti",
    "kaosj-papers",
]


def test_catalog_ids_and_https():
    items = load_catalog()
    assert [row["id"] for row in items] == EXPECTED_IDS
    assert len(items) == 17
    kinds = {row["kind"] for row in items}
    assert kinds == {"zujuan", "zhenti"}
    for row in items:
        assert row["landing_url"].startswith("https://")
        assert set(row["stages"]) <= {"junior", "senior"}
        assert set(row["subjects"]) <= {"math", "physics", "chemistry", "biology"}
        assert isinstance(row["needs_login"], bool)
        assert "note" in row


def test_catalog_excludes_failed_urls():
    urls = {row["landing_url"] for row in load_catalog()}
    assert "https://sx.zxxk.com/m/js" not in urls
    assert "https://www.jyeoo.com/report" not in urls
    assert "https://zujuan.xkw.com/gzsx/" not in urls
    assert "https://zujuan.21cnjy.com/question" not in urls
    assert "https://tiku.zujuan.com/map/chuzhong" not in urls