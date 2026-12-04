from app.services.resource_directory import load_catalog

EXPECTED_IDS = [
    "jyeoo-junior-math",
    "jyeoo-junior-physics",
    "jyeoo-junior-chemistry",
    "jyeoo-junior-biology",
    "jyeoo-senior-math",
    "jyeoo-senior-physics",
    "jyeoo-senior-chemistry",
    "jyeoo-senior-biology",
    "zxxk-junior-math",
    "xkw-senior-math",
    "xkw-senior-physics",
    "21cnjy-junior-math",
    "tiku-zujuan-junior",
    "tiku-zujuan-senior",
    "neea-gaokao",
    "bjeea-zkzz",
    "bjeea-gkgz",
    "bjeea-hk",
]


def test_catalog_ids_and_https():
    items = load_catalog()
    assert [row["id"] for row in items] == EXPECTED_IDS
    assert len(items) == 18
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
    assert "https://zujuan.xkw.com/czsx/" not in urls
    assert "https://www.jyeoo.com/biology/report" not in urls
    assert "https://wl.zxxk.com/m/kpoints" not in urls