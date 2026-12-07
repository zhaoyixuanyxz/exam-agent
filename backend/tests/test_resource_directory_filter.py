from app.services.resource_directory import filter_items, load_catalog


def _ids(**kwargs):
    return [row["id"] for row in filter_items(load_catalog(), **kwargs)]


def test_kind_zhenti_seven_rows():
    ids = _ids(kind="zhenti")
    assert ids == [
        "neea-gaokao",
        "bjeea-zkzz",
        "bjeea-gkgz",
        "bjeea-hk",
        "eol-gaokao-shiti",
        "wanfang-gaokao-zhenti",
        "kaosj-papers",
    ]


def test_junior_math_includes_shijuan_excludes_senior():
    ids = set(_ids(stage="junior", subject="math"))
    assert "shijuan-junior-math" in ids
    assert "wanfang-exam-2025" in ids
    assert "kaosj-papers" in ids
    assert "shijuan-senior-math" not in ids
    assert "eol-gaokao-shiti" not in ids
    assert "wanfang-gaokao-zhenti" not in ids


def test_unknown_kind_empty():
    assert _ids(kind="policy") == []


def test_filters_case_insensitive():
    assert _ids(kind="ZHENTI", stage="Junior", subject="MATH")
    assert "bjeea-zkzz" in _ids(kind="ZHENTI", stage="Junior", subject="MATH")


def test_blank_filters_return_all():
    assert len(_ids(kind="", stage=None, subject="  ")) == 17