from app.services.resource_directory import filter_items, load_catalog


def _ids(**kwargs):
    return [row["id"] for row in filter_items(load_catalog(), **kwargs)]


def test_kind_zhenti_four_rows():
    ids = _ids(kind="zhenti")
    assert ids == ["neea-gaokao", "bjeea-zkzz", "bjeea-gkgz", "bjeea-hk"]


def test_junior_math_includes_jyeoo_and_zxxk_excludes_senior():
    ids = set(_ids(stage="junior", subject="math"))
    assert "jyeoo-junior-math" in ids
    assert "zxxk-junior-math" in ids
    assert "jyeoo-senior-math" not in ids


def test_unknown_kind_empty():
    assert _ids(kind="policy") == []


def test_filters_case_insensitive():
    assert _ids(kind="ZHENTI", stage="Junior", subject="MATH")
    assert "bjeea-zkzz" in _ids(kind="ZHENTI", stage="Junior", subject="MATH")


def test_blank_filters_return_all():
    assert len(_ids(kind="", stage=None, subject="  ")) == 18